"""DingTalk SSO and browser session routes."""
from __future__ import annotations

import hmac
import logging

from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse

from api.deps import (
    DASHBOARD_PERMISSION_CHECKER,
    _authenticate_dashboard_code,
    _auth_error_status,
    _dashboard_principal,
)
from api.schemas import DingTalkAuthCodeRequest
from dashboard.auth import (
    DashboardAuthError,
    SSO_STATE_COOKIE_NAME,
    build_authorization_url,
    clear_session_cookie,
    clear_sso_state_cookie,
    create_sso_state,
    dashboard_auth_enabled,
    set_session_cookie,
    set_sso_state_cookie,
)

from fastapi import APIRouter

router = APIRouter()
LOGGER = logging.getLogger(__name__)


@router.post("/auth/dingtalk/login")
def dingtalk_login(payload: DingTalkAuthCodeRequest):
    """Exchange one DingTalk H5 auth code and issue a signed browser session."""
    if not dashboard_auth_enabled():
        return {"userId": "local-development", "displayName": "本地开发"}
    try:
        principal = _authenticate_dashboard_code(payload.auth_code)
        response = JSONResponse({
            "userId": principal.user_id,
            "displayName": principal.display_name,
        })
        set_session_cookie(response, principal)
        return response
    except DashboardAuthError as exc:
        LOGGER.warning("dashboard_login_failed error_code=%s", exc.code)
        raise HTTPException(status_code=_auth_error_status(exc.code), detail=str(exc)) from exc


@router.get("/auth/dingtalk/start")
def dingtalk_sso_start():
    """Start browser OAuth for users who did not open the H5 app inside DingTalk."""
    if not dashboard_auth_enabled():
        return RedirectResponse("/pipeline", status_code=status.HTTP_303_SEE_OTHER)
    try:
        state = create_sso_state()
        response = RedirectResponse(build_authorization_url(state), status_code=status.HTTP_303_SEE_OTHER)
        set_sso_state_cookie(response, state)
        return response
    except DashboardAuthError as exc:
        raise HTTPException(status_code=_auth_error_status(exc.code), detail=str(exc)) from exc


@router.get("/auth/dingtalk/callback")
def dingtalk_sso_callback(request: Request, authCode: str | None = None, code: str | None = None, state: str | None = None, error: str | None = None):
    """Validate OAuth state, exchange the one-use code, then return to the cockpit."""
    expected_state = request.cookies.get(SSO_STATE_COOKIE_NAME)
    if not expected_state or not state or not hmac.compare_digest(expected_state, state):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="DingTalk SSO state is invalid.")
    if error:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="DingTalk SSO was not completed.")
    auth_code = (authCode or code or "").strip()
    if not auth_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="DingTalk auth code is missing.")
    try:
        principal = _authenticate_dashboard_code(auth_code)
        response = RedirectResponse("/pipeline", status_code=status.HTTP_303_SEE_OTHER)
        clear_sso_state_cookie(response)
        set_session_cookie(response, principal)
        return response
    except DashboardAuthError as exc:
        LOGGER.warning("dashboard_callback_failed error_code=%s", exc.code)
        raise HTTPException(status_code=_auth_error_status(exc.code), detail=str(exc)) from exc


@router.get("/auth/me")
def dashboard_current_user(request: Request):
    """Return the current dashboard identity without exposing auth tokens."""
    principal = _dashboard_principal(request)
    if principal is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Dashboard login is required.")
    try:
        if dashboard_auth_enabled() and not DASHBOARD_PERMISSION_CHECKER.has_permission(principal):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Dashboard access is not permitted.")
    except DashboardAuthError as exc:
        raise HTTPException(status_code=_auth_error_status(exc.code), detail=str(exc)) from exc
    return {"userId": principal.user_id, "displayName": principal.display_name}


@router.post("/auth/logout")
def dashboard_logout():
    """Clear the browser session cookie; no provider token is retained by the app."""
    response = JSONResponse({"status": "logged_out"})
    clear_session_cookie(response)
    return response
