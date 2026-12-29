# -*- coding: utf-8 -*-
"""路由共用的身份与授权依赖。"""
from __future__ import annotations

import logging

from fastapi import HTTPException, Request, status

import config
from auth.dingtalk_sso import DingTalkSSOClient
from auth.identity import BoardIdentity, DepartmentResolver, resolve_board_identity
from auth.permissions import (
    ALL_PERMISSIONS,
    SCOPE_NONE,
    BoardGrant,
    PermissionDirectory,
    PermissionSourceError,
)
from auth.session import Principal, auth_enabled, session_from_request
from auth.page_access import PAGE_ORDER
from errors import AuthError


PERMISSIONS = PermissionDirectory()
DEPARTMENTS = DepartmentResolver()
LOGGER = logging.getLogger(__name__)


def client_ip(request: Request) -> str:
    """请求来自哪个 IP，写进登录留痕。

    默认只认 TCP 对端地址。``X-Forwarded-For`` 是客户端能随便写的请求头——前面没有
    反向代理时认它，等于让人自己往审计日志里填一个假 IP。确实挂了会覆写该头的
    nginx/SLB，再把 ``BOARD_TRUST_PROXY_IP`` 打开，那时取链上最左边那个（原始客户端）。
    """
    if config.BOARD_TRUST_PROXY_IP:
        chain = request.headers.get("x-forwarded-for") or ""
        first = chain.split(",")[0].strip()
        if first:
            return first[:45]
    peer = request.client.host if request.client else ""
    return str(peer or "")[:45]


def auth_error_status(code: str) -> int:
    """配置缺失与上游不可用是服务端问题，不能报成「未登录」。"""
    if code in {
        "DINGTALK_SSO_NOT_CONFIGURED",
        "SESSION_NOT_CONFIGURED",
        "DINGTALK_SSO_UPSTREAM",
        "PERMISSION_SOURCE_UNAVAILABLE",
    }:
        return status.HTTP_503_SERVICE_UNAVAILABLE
    return status.HTTP_401_UNAUTHORIZED


def _local_development_grant() -> BoardGrant:
    """仅本地开发：BOARD_AUTH_ENABLED=false 时给一个全权限身份。"""
    return BoardGrant(
        user_id="local-development",
        display_name="本地开发",
        role="Admin",
        board_role="Admin",
        permissions=frozenset(ALL_PERMISSIONS),
    )


def principal_from_request(request: Request) -> Principal | None:
    if not auth_enabled():
        return Principal("local-development", "本地开发")
    return session_from_request(request)


def authenticate_auth_code(auth_code: str, *, portal: bool = False) -> Principal:
    """换取身份并当场校验权限，未授权的人不签发会话。"""
    client = DingTalkSSOClient(
        config.DINGTALK_SSO_APP_KEY,
        config.DINGTALK_SSO_APP_SECRET,
        config.DINGTALK_CORP_ID,
    )
    principal = client.exchange_auth_code(auth_code)
    grant = grant_for_principal(principal)
    if grant is None or grant.scope == SCOPE_NONE:
        from data.coordination import pages, rights, space_admin
        from db.engine import mysql_configured
        if portal and mysql_configured() and (pages(rights(principal.user_id)) or space_admin(principal.user_id)):
            return principal
        raise AuthError("PERMISSION_DENIED", "当前人员没有驾驶舱访问权限。")
    return principal


def grant_for_principal(principal: Principal) -> BoardGrant | None:
    if not auth_enabled():
        return _local_development_grant()
    try:
        return PERMISSIONS.grant_for(principal.user_id)
    except PermissionSourceError as exc:
        raise AuthError("PERMISSION_SOURCE_UNAVAILABLE", str(exc)) from exc


def require_grant(request: Request) -> tuple[Principal, BoardGrant]:
    """所有受保护路由的统一入口：未登录 401、无权限 403、权限源故障 503。"""
    principal = principal_from_request(request)
    if principal is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="需要先用钉钉登录。")
    try:
        grant = grant_for_principal(principal)
    except AuthError as exc:
        raise HTTPException(status_code=auth_error_status(exc.code), detail=str(exc)) from exc
    if grant is None or grant.scope == SCOPE_NONE:
        LOGGER.warning("board_access_denied user_fingerprint=%s", _fingerprint(principal))
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="当前人员没有驾驶舱访问权限。")
    return principal, grant


def require_permission(request: Request, permission: str) -> tuple[Principal, BoardGrant]:
    """写操作必须独立校验权限位，不依赖前端按钮是否可见。"""
    principal, grant = require_grant(request)
    if not grant.has(permission):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"缺少权限：{permission}")
    return principal, grant


def check_page(grant: BoardGrant, page: str | None) -> None:
    if page is None and grant.effective_pages:
        return
    if page not in PAGE_ORDER or page not in grant.effective_pages:
        raise HTTPException(status_code=403, detail="当前人员不能访问该页面。")


def check_dataset_page(grant: BoardGrant, dataset: str) -> None:
    if dataset not in grant.allowed_datasets:
        raise HTTPException(status_code=403, detail="当前人员不能访问该底单。")


def check_dataset_write(grant: BoardGrant, dataset: str) -> None:
    check_dataset_page(grant, dataset)
    if grant.role == "科室副主任" and dataset in {"staff_efficiency_projects","staff_efficiency_depts","projects"}:
        raise HTTPException(status_code=403,detail="副主任仅可维护年度人效和审定本科室预算。")
    if grant.role == "工程部" and dataset != "engineering_worklist":
        raise HTTPException(status_code=403, detail="工程部仅可维护工程部工作清单。")
    if grant.role == "IT部" and dataset not in {"issues", "it_projects"}:
        raise HTTPException(status_code=403, detail="IT部仅可维护问题闭环与IT工程底单。")


def board_identity(principal: Principal, grant: BoardGrant) -> BoardIdentity:
    return resolve_board_identity(principal, grant, DEPARTMENTS)


def _fingerprint(principal: Principal) -> str:
    from auth.session import identity_fingerprint

    return ",".join(sorted(identity_fingerprint(value) for value in principal.identifiers)) or "-"
