# -*- coding: utf-8 -*-
"""驾驶舱页面、bootstrap 与底单接口。"""
from __future__ import annotations

import logging
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse
from fastapi.responses import RedirectResponse

import config
from api import deps
from api.deps import (
    auth_error_status,
    board_identity,
    check_page,
    grant_for_principal,
    principal_from_request,
    require_grant,
)
from api.pages import render_app_page, render_auth_page, render_denied_page, render_whoami_page
from auth.permissions import (
    ALL_PERMISSIONS,
    PERM_EXPORT_MONTHLY,
    SCOPE_ALL,
    SCOPE_DEPT,
    SCOPE_NONE,
    BoardGrant,
)
from auth.page_access import DIRECTIVE_PAGES, PAGE_ORDER, meta_for_pages
from auth.session import Principal, auth_enabled
from api.routes_state import DELETABLE_DATASETS, SHARED_DIRECTIVES
from data import issue_departments
from data.ui_assets import read_ui_asset
from data.datasets import (
    DATASETS_BY_NAME,
    DATASET_NAMES,
    EDITABLE_FIELDS,
    FIELD_RULES,
    ROLE_LOCKED_FIELDS,
    ROLE_LOCKED_REASON,
    creatable_fields_for,
    editable_fields_for,
)
from data import projects as project_rules
from data import staff_efficiency
from data.payload import build_board_payload, build_merged_board_data
from db import engine
from db.engine import DatabaseNotConfigured
from errors import AuthError


router = APIRouter()
LOGGER = logging.getLogger(__name__)


def _page_headers() -> dict[str, str]:
    return {
        "Cache-Control": "no-store",
        "Content-Type": "text/html; charset=utf-8",
        "Referrer-Policy": "same-origin",
        "X-Content-Type-Options": "nosniff",
    }


def build_bootstrap(principal: Principal, grant: BoardGrant) -> dict:
    """前端启动所需的身份与权限信息。"""
    identity = board_identity(principal, grant)
    return {
        "userId": identity.user_id,
        "displayName": identity.display_name,
        "role": identity.board_role,
        "configuredRole": grant.board_role if grant.role == "PMO" else grant.role,
        "scope": identity.scope,
        "issueAllProjects": grant.issue_all_projects,
        "dept": identity.department,
        "person": identity.person,
        "directoryStatus": identity.directory_status,
        "permissions": sorted(grant.permissions),
        "allPermissions": list(ALL_PERMISSIONS),
        "allowedPages": list(grant.effective_pages),
        "allPages": list(PAGE_ORDER),
        "canManagePermissions": grant.role == "Admin",
        "flags": {
            "viewAll": grant.can_view_all,
            "viewDept": grant.can_view_dept,
            "viewOwn": grant.can_view_own,
            # 改底单、新增行、导入、导出，现在都看同一位「编辑/导出」。
            "edit": grant.can_edit,
            "direct": grant.can_direct and bool(DIRECTIVE_PAGES.intersection(grant.effective_pages)),
            "exportMonthly": grant.has(PERM_EXPORT_MONTHLY),
            # 删项目按角色，不按权限位：级联删整条线，不能让 28 个项目负责人都能做。
            "projectAdmin": grant.can_admin_projects,
            # 系统日志页：里面有全所的登录时间、IP 和改动明细，只给管理员。
            "viewLog": "log" in grant.effective_pages,
        },
    }


def _require_page_grant(request: Request) -> tuple[Principal, BoardGrant] | HTMLResponse:
    """页面路由的三态：未登录给登录页、无权限给提示页、其余放行。"""
    principal = principal_from_request(request)
    if principal is None:
        return HTMLResponse(
            content=render_auth_page(config.DINGTALK_SSO_APP_KEY, config.DINGTALK_CORP_ID),
            headers=_page_headers(),
        )
    try:
        grant = grant_for_principal(principal)
    except AuthError as exc:
        raise HTTPException(status_code=auth_error_status(exc.code), detail=str(exc)) from exc
    if grant is None or grant.scope == SCOPE_NONE:
        return HTMLResponse(
            content=render_denied_page(principal.display_name),
            status_code=status.HTTP_403_FORBIDDEN,
            headers=_page_headers(),
        )
    return principal, grant


def _board_data(grant: BoardGrant, principal: Principal) -> dict:
    """读底单、按可见范围过滤、**合并编辑覆盖层**；数据库不可用时明确报错，不显示空看板。

    必须合并：调用方不会执行看板的 applyEdits()，只给基线等于把所有人的编辑都丢了——
    页面上改完的值在 /api/datasets 里查不到，和看板、导出的 CSV 三处对不上。
    """
    identity = board_identity(principal, grant)
    try:
        allowed_datasets = grant.allowed_datasets
        if grant.issue_categories is None and not grant.issue_all_projects:
            data = build_merged_board_data(identity.scope, identity.department, identity.person,
                                           allowed_datasets)
        else:
            data = build_merged_board_data(identity.scope, identity.department, identity.person,
                                           allowed_datasets, grant.issue_categories,
                                           grant.issue_all_projects)
        data["meta"] = meta_for_pages(data.get("meta") or {}, grant.effective_pages)
        return data
    except DatabaseNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.error("board_data_unavailable error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="底单数据暂时不可用。") from exc


def _visible_directives(stored, projects: list[dict]) -> list[dict]:
    """批示按当前可见项目范围裁剪。"""
    rows = stored if isinstance(stored, list) else []
    codes = {str(row.get("code")) for row in projects if row.get("code")}
    return [
        row for row in rows
        if isinstance(row, dict) and (not row.get("code") or row.get("code") == "全部" or str(row.get("code")) in codes)
    ]


def _latest_month(data: dict) -> str:
    """使用最新月度支出月份；无记录时沿用元数据中的财务截止月。"""
    months = {
        str(row.get("ym")).strip()
        for row in (data.get("monthly") or [])
        if str(row.get("ym") or "").strip()
    }
    if months:
        return max(months)
    return (data.get("meta") or {}).get("asOf") or ""


def _log_scope(identity, payload: dict) -> dict:
    """操作日志看谁的：口径与项目可见范围一致。

    - 查看全部项目 → 全所；
    - 科室主任     → 本科室的人（从人员名册取姓名，日志里存的就是姓名）；
    - 项目负责人   → 只有自己。
    """
    if identity.scope == SCOPE_ALL:
        return {"everyone": True}
    if identity.scope == SCOPE_DEPT and identity.department:
        people = payload["data"].get("people") or []
        names = [
            str(row.get("name"))
            for row in people
            if row.get("name") and identity.department in str(row.get("dept") or "")
        ]
        return {"actor_names": names}
    return {}


@router.get("/api/action-log")
def search_action_log(
    request: Request,
    response: Response,
    start_date: str | None = Query(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
    end_date: str | None = Query(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
    actor: str = "",
    page: int = Query(default=1, ge=1),
    sort: Literal["id", "t", "who", "ip", "pg", "act", "det"] = "id",
    direction: Literal["asc", "desc"] = "desc",
):
    principal, grant = require_grant(request)
    check_page(grant, "log")
    try:
        start = date.fromisoformat(start_date) if start_date else None
        end = date.fromisoformat(end_date) if end_date else None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="日期无效，请使用 YYYY-MM-DD。") from exc
    if start and end and start > end:
        raise HTTPException(status_code=422, detail="开始日期不能晚于结束日期。")
    identity = board_identity(principal, grant)
    try:
        payload = {"data": {}}
        if identity.scope == SCOPE_DEPT and identity.department:
            payload = build_board_payload(identity.scope, identity.department, identity.person, {"people"})
        result = engine.query_action_log(
            principal.user_id, start_date=start, end_date=end, actor=actor.strip(),
            page=page, sort=sort, direction=direction, **_log_scope(identity, payload),
        )
    except Exception as exc:
        LOGGER.error("board_log_unavailable error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="系统日志暂时不可用，请重试。") from exc
    response.headers["Cache-Control"] = "no-store"
    return result


def _ui_payload(principal: Principal, grant: BoardGrant, **selection) -> tuple[dict, dict]:
    """组装同一授权上下文中的业务数据和编辑元数据。"""
    identity = board_identity(principal, grant)
    try:
        allowed_datasets = grant.allowed_datasets
        needs_log_names = "log" in grant.effective_pages and identity.scope == SCOPE_DEPT
        required_datasets = allowed_datasets | ({"people"} if needs_log_names else set())
        if grant.issue_categories is None and not grant.issue_all_projects:
            payload = build_board_payload(identity.scope, identity.department, identity.person,
                                          required_datasets, **selection)
        else:
            payload = build_board_payload(identity.scope, identity.department, identity.person,
                                          required_datasets, grant.issue_categories,
                                          grant.issue_all_projects, **selection)
        if ("budget" in grant.effective_pages and not payload.get("annual")
                and payload["data"].get("meta",{}).get("rdFirstYear")):
            from data import rd
            year=selection.get("year",rd.now().year)
            payload["annual"]=dict(year=year,years=[year-1,year,year+1],previous=[],neighbours=[],
                                   annualAsOf="",cumulativeAsOf="",poolVersion=0)
        meta = meta_for_pages(payload["data"].get("meta") or {}, grant.effective_pages)
        # 仅有项目总览等页面时也可能通过批示生成问题。
        can_link_issue = grant.can_direct and grant.can_edit and "批示事项" in (meta.get("issueCats") or [])
        with_departments = ("issues" in allowed_datasets and grant.issue_categories != frozenset()
                            and (bool({"issues", "data"}.intersection(grant.effective_pages)) or can_link_issue))
        paths = engine.fetch_shared_state(issue_departments.SNAPSHOT_KEY) if with_departments else None
        user_state = engine.fetch_user_state(principal.user_id) or {}
        # 日志一律服务端收口：看不到这一页的人，连数据都不下发——只藏页签的话，
        # 打开开发者工具查看响应就能读到别人的登录记录和 IP。
        action_log = (engine.fetch_action_log(principal.user_id, **_log_scope(identity, payload))
                      if "log" in grant.effective_pages else [])
        directives = (engine.fetch_shared_state(SHARED_DIRECTIVES)
                      if DIRECTIVE_PAGES.intersection(grant.effective_pages) else [])
    except DatabaseNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.error("board_data_unavailable error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="底单数据暂时不可用。") from exc
    if needs_log_names and "people" not in allowed_datasets:
        payload["data"]["people"] = []
        for key in ("rowKeys", "rowVersions", "datasetTokens", "edits"):
            payload[key].pop("people", None)
    data = payload["data"]
    data["meta"] = meta
    context = {
        "bootstrap": build_bootstrap(principal, grant),
        "rowKeys": payload["rowKeys"],
        "spendSources": payload.get("spendSources", {}),
        "financeAsOf": payload.get("financeAsOf", ""),
        # 行版本号必须跟着 rowKeys 一起下发。漏了它，前端无法提交读取时的版本、
        # 提交编辑时 version 一律是 null，服务端的并发校验就整段跳过——两个人同时开着
        # 同一行的编辑弹窗，后保存的人会拿自己那份过期快照静默抹掉前一个人的全部改动，
        # 而 apply_row_edits 里那段 409 判断永远走不到。
        "rowVersions": payload["rowVersions"],
        # 整表导入的指纹：行版本号只管单行编辑，管不到「后导的整表抹掉先导的」。
        "datasetTokens": payload["datasetTokens"],
        # 每张底单允许写哪些字段。网格页据此决定哪几列可改——列表由服务端给，
        # 前端再抄一份的话，两边迟早对不上：用户改了半天才被 422 顶回来。
        #
        # 按登录人算，不是发一份全局的：项目优先度那几列只有管理员 能改
        # （ROLE_LOCKED_FIELDS）。别人拿到的这份里没有它们，网格照着 col.ro 自己就把
        # 格子涂灰了，前端一行不用改。写侧另有 _check_fields 把同一刀再落一遍——
        # 不能只靠不下发，接口是敞开的。
        "editableFields": {name: ([] if name == staff_efficiency.DEPTS and
                                    not staff_efficiency.can_edit_capacity(grant.role, grant.scope) else
                                    sorted(editable_fields_for(name, with_locked=grant.can_edit_priority)))
                           for name in EDITABLE_FIELDS if name in allowed_datasets
                           and (grant.role != "IT部" or name in {"issues", "it_projects"})
                           and (grant.role != "工程部" or name == "engineering_worklist")},
        "allowedDatasets": sorted(allowed_datasets),
        "writableDatasets": sorted(name for name in EDITABLE_FIELDS if name in allowed_datasets
                                   and grant.can_edit and
                                   (grant.role!="科室副主任" or name not in staff_efficiency.DATASETS | {"projects"}) and
                                    (name != staff_efficiency.DEPTS or staff_efficiency.can_edit_capacity(grant.role, grant.scope)) and
                                   (grant.role != "IT部" or name in {"issues", "it_projects"})
                                   and (grant.role != "工程部" or name == "engineering_worklist")),
        "importableDatasets": sorted(name for name in {"monthly", "issues", "it_projects", "engineering_worklist"}
            if name in allowed_datasets and "data" in grant.effective_pages and grant.can_edit
            and (not DATASETS_BY_NAME[name].scoped or grant.scope == SCOPE_ALL)
            and (name != "issues" or grant.issue_categories is None)
            and (grant.role != "IT部" or name in {"issues", "it_projects"})
            and (grant.role != "工程部" or name == "engineering_worklist")),
        # 被角色锁掉的列，网格页拿它在「灰底列不可改」那句说明里点出原因。
        # 只是话术，规则仍然只有服务端一份（ROLE_LOCKED_FIELDS）——前端再抄一份判断，
        # 改了规则忘了改这边，用户看到的就是一句对不上的解释。能改的人拿到的是空的。
        "roleLockedNote": ({} if grant.can_edit_priority else
                           {name: ROLE_LOCKED_REASON.get(name, "") for name in ROLE_LOCKED_FIELDS
                            if name in allowed_datasets}),
        # 派生列：这些底单里的这些字段跟着项目主数据走，前端载入时归一一次。
        # 规则只有 data/projects.py 一份——前端自己抄一份的话，后端加了字段
        # 前端还是旧的那几个，页面上就又出现「同一个项目两个名字」。
        "derivedFromProject": {name: list(fields)
                               for name, fields in project_rules.DERIVED_FROM_PROJECT.items()
                               if name in allowed_datasets},
        "deletableDatasets": [name for name in DELETABLE_DATASETS if name in allowed_datasets],
        # 新增一行时表单该出哪几个字段。projects 走的是专用接口 /api/projects，
        # 它只认 CREATE_FIELDS 六项（多送一个字段直接 422，不静默丢弃）。
        # 有建行专用列的底单按注册表现算——表单出的格子和服务端建行时收的字段
        # 必须是同一份，两边各持一份就会出现「填得进去、保存说不接受」。
        # 没登记建行专用列的底单不下发，前端照旧用网格那套列。
        "createFields": {
            # 每张底单都算一份：表单出的格子和服务端建行时收的字段必须是同一份。
            # 只给「有建行专用列的底单」下发是不够的——achieve 没有建行专用列，
            # 于是表单把「计划数」也摆了出来，而它是现算列，填了直接 422。
            **{name: sorted(creatable_fields_for(name, with_locked=grant.can_edit_priority))
               for name in DATASET_NAMES if name in allowed_datasets},
            # projects 走的是专用接口 /api/projects，只认它自己那 6 项，放在最后覆盖。
            **({"projects": list(project_rules.CREATE_FIELDS)}
               if "projects" in allowed_datasets else {}),
        },
        # 主键缺一半就会建出一条挂不上任何统计的行（row_key 变成 "P1|"），
        # 页面上还看不出问题出在哪。
        "requiredFields": {
            **({"engineering_worklist": ["workItem"]}
               if "engineering_worklist" in allowed_datasets else {}),
            **({"projects": list(project_rules.REQUIRED_FIELDS)}
               if "projects" in allowed_datasets else {}),
            **({"goals": ["code", "goal"]} if "goals" in allowed_datasets else {}),
            **({"it_projects": ["site", "projectName", "reportYm"]}
               if "it_projects" in allowed_datasets else {}),
        },
        # projects 的删除不在 DELETABLE_DATASETS 里：它是级联软删，走 /api/projects，
        # 按下之前还要先拉一次影响面。前端据此决定删除按钮走哪条路。
        "cascadeDeleteDatasets": ["projects"] if "projects" in allowed_datasets else [],
        # 值的格式约束，和服务端用的是同一份表。前端照着它在格子上当场标错，
        # 不另写一套——两套规则迟早对不上，那时候页面说「可以」、保存说「不行」。
        # 通用字段规则以 prog/fin 等为键；只有「底单.字段」规则按底单前缀裁剪。
        "fieldRules": {name: rules for name, rules in FIELD_RULES.items()
                       if "." not in name or name.split(".", 1)[0] in allowed_datasets},
        "edits": payload["edits"],
        "state": user_state,
        "log": action_log,
        "directives": _visible_directives(directives, data.get("projects", [])),
        "defaultMonth": _latest_month(data),
    }
    if payload.get("annual"):
        context["annual"] = payload["annual"]
        if "data" in grant.effective_pages and grant.scope=="all" and grant.can_edit and "goals" in allowed_datasets:
            context["importableDatasets"].append("goals")
            if grant.role == "Admin" and "projects" in allowed_datasets:
                context["importableDatasets"].append("projects")
        if "goals" in allowed_datasets:
            context["deletableDatasets"].append("goals")
    if with_departments:
        context["issueDepartments"] = issue_departments.directory(
            paths, None if "issues" in context["writableDatasets"] else data.get("issues", []))
    return data, context


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def board_page(request: Request):
    """交付React入口；保留服务端授权及原入口的数据可用性检查。"""
    outcome = _require_page_grant(request)
    if isinstance(outcome, HTMLResponse):
        return outcome
    principal, grant = outcome
    if not grant.effective_pages:
        if grant.role == "Admin":
            return RedirectResponse("/admin/permissions", status_code=303)
        return HTMLResponse(content=render_denied_page(principal.display_name),
                            status_code=403, headers=_page_headers())
    _ui_payload(principal, grant)
    return HTMLResponse(content=render_app_page(), headers=_page_headers())


@router.get("/favicon.ico", include_in_schema=False)
def favicon():
    """看板没有站点图标；显式返回空响应，免得控制台总有一条 404 干扰排查。"""
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/static/ui/{asset_path:path}", include_in_schema=False)
def ui_static(asset_path: str):
    found = read_ui_asset(asset_path)
    if found is None:
        raise HTTPException(status_code=404, detail="Not found.")
    content, media_type, cache = found
    return Response(content=content, media_type=media_type,
                    headers={"Cache-Control": cache, "X-Content-Type-Options": "nosniff"})


@router.get("/whoami", response_class=HTMLResponse, include_in_schema=False)
def whoami_page(request: Request):
    """权限自检页：把服务端的判定结果摊开显示，便于排查权限问题。"""
    outcome = _require_page_grant(request)
    if isinstance(outcome, HTMLResponse):
        return outcome
    principal, grant = outcome
    return HTMLResponse(
        content=render_whoami_page(build_bootstrap(principal, grant)),
        headers=_page_headers(),
    )


@router.get("/api/bootstrap")
def api_bootstrap(request: Request):
    """当前登录人的角色、权限位与可见范围。"""
    principal, grant = require_grant(request)
    return build_bootstrap(principal, grant)


@router.get("/api/ui-context")
def api_ui_context(request: Request, response: Response, year: int | None = None, reportMonth: str | None = None) -> dict:
    """新前端读取同一次装配的数据、行身份及授权元数据。"""
    principal, grant = require_grant(request)
    if not grant.effective_pages:
        raise HTTPException(status_code=403, detail="没有可访问的业务页面。")
    selection = {}
    if reportMonth:
        import re
        if not re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])",reportMonth) or "goals" not in grant.allowed_datasets:
            raise HTTPException(422,"报告月或授权范围无效")
        year = int(reportMonth[:4])
        selection["report_month"] = reportMonth
    if year is not None:
        from data.rd import check_year
        selection["year"] = check_year(year)
    data, context = _ui_payload(principal, grant, **selection)
    response.headers["Cache-Control"] = "no-store"
    return {"data": data, "context": context}


@router.get("/api/datasets")
def api_datasets(request: Request, year: int | None = None):
    """底单数据，已按可见范围过滤；行数随登录人不同而不同。"""
    principal, grant = require_grant(request)
    if not grant.effective_pages:
        raise HTTPException(status_code=403, detail="没有可访问的业务页面。")
    if year is not None:
        from data.rd import check_year
        return _ui_payload(principal,grant,year=check_year(year))[0]
    return _board_data(grant, principal)


@router.get("/api/permissions/summary")
def api_permission_summary(request: Request):
    """当前 MySQL 有效授权总览（按角色汇总人数与权限）。"""
    require_grant(request)
    if not auth_enabled():
        return {"roles": [], "note": "本地开发模式未读取 MySQL 授权表。"}
    try:
        grants = deps.PERMISSIONS.all_grants()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="权限数据暂时不可用。") from exc
    roles: dict[str, dict] = {}
    for grant in grants.values():
        bucket = roles.setdefault(
            grant.role,
            {"role": grant.board_role if grant.role == "PMO" else grant.role, "boardRole": grant.board_role, "userCount": 0,
             "permissionCounts": {}, "pageCounts": {}},
        )
        bucket["userCount"] += 1
        for permission in grant.permissions:
            counts = bucket["permissionCounts"]
            counts[permission] = counts.get(permission, 0) + 1
        for page in grant.effective_pages:
            counts = bucket["pageCounts"]
            counts[page] = counts.get(page, 0) + 1
    return {"totalUsers": len(grants), "roles": sorted(roles.values(), key=lambda item: -item["userCount"])}
