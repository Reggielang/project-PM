# -*- coding: utf-8 -*-
"""钉钉登录与浏览器会话路由。"""
from __future__ import annotations

import hmac
import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse

from api.deps import auth_error_status, authenticate_auth_code, client_ip
from api.schemas import DingTalkAuthCodeRequest
from auth.dingtalk_sso import build_authorization_url, create_sso_state
from auth.session import (
    SSO_STATE_COOKIE_NAME,
    auth_enabled,
    clear_session_cookie,
    clear_sso_state_cookie,
    set_session_cookie,
    set_sso_state_cookie,
)
from db import engine
from errors import AuthError


router = APIRouter()
LOGGER = logging.getLogger(__name__)


def _record_login(principal, request: Request, how: str) -> None:
    """把这次登录写进系统日志：谁、什么时候、从哪个 IP。

    审计要的是「谁进来过」，不只是「谁改过东西」——原来的日志只有后者，
    一个人进来翻了一圈什么都没动，就完全不留痕。

    写失败不能挡住登录：人已经通过钉钉验明身份了，为了一条日志把人挡在门外不合适。
    但要留 LOGGER.error，否则审计日志缺条目都没人知道。
    """
    try:
        engine.append_action_log(principal.user_id, [{
            "who": principal.display_name,
            "t": datetime.now().strftime("%Y/%m/%d %H:%M:%S"),
            "act": "登录",
            "det": how,
            "ip": client_ip(request),
        }])
    except Exception as exc:
        LOGGER.error("board_login_log_failed error_type=%s", type(exc).__name__)


@router.post("/auth/dingtalk/login")
def dingtalk_login(request: Request, payload: DingTalkAuthCodeRequest):
    """Exchange one DingTalk H5 auth code and issue a signed browser session."""
    if not auth_enabled():
        return {"userId": "local-development", "displayName": "本地开发"}
    try:
        principal = (authenticate_auth_code(payload.auth_code, portal=True) if request.query_params.get("portal") == "true"
                     else authenticate_auth_code(payload.auth_code))
        _record_login(principal, request, "钉钉工作台免登")
        response = JSONResponse({
            "userId": principal.user_id,
            "displayName": principal.display_name,
        })
        set_session_cookie(response, principal)
        return response
    except AuthError as exc:
        LOGGER.warning("board_login_failed error_code=%s", exc.code)
        raise HTTPException(status_code=auth_error_status(exc.code), detail=str(exc)) from exc


@router.get("/auth/dingtalk/start")
def dingtalk_sso_start(portal: bool = False):
    """Start browser OAuth for users who did not open the app inside DingTalk."""
    if not auth_enabled():
        return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    try:
        state = create_sso_state()
        response = RedirectResponse(build_authorization_url(state), status_code=status.HTTP_303_SEE_OTHER)
        set_sso_state_cookie(response, state)
        if portal:
            response.set_cookie("pm_portal", state, max_age=600, httponly=True, samesite="lax")
        return response
    except AuthError as exc:
        raise HTTPException(status_code=auth_error_status(exc.code), detail=str(exc)) from exc


@router.get("/auth/dingtalk/callback")
def dingtalk_sso_callback(
    request: Request,
    authCode: str | None = None,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    """Validate OAuth state, exchange the one-use code, then return to the board."""
    expected_state = request.cookies.get(SSO_STATE_COOKIE_NAME)
    if not expected_state or not state or not hmac.compare_digest(expected_state, state):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="钉钉登录状态校验失败。")
    if error:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="钉钉登录未完成。")
    auth_code = (authCode or code or "").strip()
    if not auth_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="缺少钉钉授权码。")
    try:
        portal = request.cookies.get("pm_portal") == state
        principal = authenticate_auth_code(auth_code, portal=True) if portal else authenticate_auth_code(auth_code)
        _record_login(principal, request, "浏览器钉钉扫码")
        target = "/portal" if portal else "/"
        response = RedirectResponse(target, status_code=status.HTTP_303_SEE_OTHER)
        clear_sso_state_cookie(response)
        set_session_cookie(response, principal)
        return response
    except AuthError as exc:
        LOGGER.warning("board_callback_failed error_code=%s", exc.code)
        raise HTTPException(status_code=auth_error_status(exc.code), detail=str(exc)) from exc


@router.post("/auth/logout")
def board_logout():
    """Clear the browser session cookie; no provider token is retained by the app."""
    response = JSONResponse({"status": "logged_out"})
    clear_session_cookie(response)
    return response
