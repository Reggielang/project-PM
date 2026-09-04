"""Shared authentication, rate-limiting, and serialization helpers for routes."""
from __future__ import annotations

import json
from datetime import datetime
from threading import Lock
from typing import Any

from fastapi import HTTPException, Request, status

from dashboard.auth import (
    DashboardAuthError,
    DashboardPermissionChecker,
    DingTalkSSOClient,
    dashboard_auth_enabled,
    session_from_request,
    DashboardPrincipal,
)
from db import engine
import config


DASHBOARD_PERMISSION_CHECKER = DashboardPermissionChecker()


class AiChatLimiter:
    """Small in-process guard for expensive concurrent streams from one signed user."""

    def __init__(self, maximum_per_user: int):
        self.maximum_per_user = maximum_per_user
        self._active: dict[str, int] = {}
        self._lock = Lock()

    def acquire(self, user_id: str) -> bool:
        with self._lock:
            active = self._active.get(user_id, 0)
            if active >= self.maximum_per_user:
                return False
            self._active[user_id] = active + 1
            return True

    def release(self, user_id: str) -> None:
        with self._lock:
            active = self._active.get(user_id, 0)
            if active <= 1:
                self._active.pop(user_id, None)
            else:
                self._active[user_id] = active - 1


AI_CHAT_LIMITER = AiChatLimiter(config.AI_CHAT_MAX_CONCURRENT_PER_USER)


def _validate_idempotency_key(idempotency_key: str | None):
    """Keep database keys bounded and ignore whitespace-only retry identifiers."""
    if idempotency_key is None:
        return None
    key = idempotency_key.strip()
    if not key:
        return None
    if len(key) > 100:
        raise HTTPException(status_code=422, detail="Idempotency-Key is too long.")
    return key


def _normalize_project_code(project_code: str | None):
    """Require a nonblank F7 linked-project code when the caller supplies a filter."""
    if project_code is None:
        return None
    code = project_code.strip()
    if not code:
        raise HTTPException(status_code=422, detail="projectCode must not be blank.")
    return code


def _to_iso(value):
    """Convert database timestamps while preserving null values in HTTP responses."""
    return value.isoformat() if isinstance(value, datetime) else value


def _gantt_job(job_id: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Return one Gantt job and its worker result only after successful rendering."""
    job = engine.get_api_job(job_id)
    if job is None or job["job_type"] not in {"GANTT", "GANTT_PUSH"}:
        raise HTTPException(status_code=404, detail="Gantt chart job not found.")
    if job["status"] != "SUCCEEDED":
        return job, None
    try:
        result = json.loads(job["result_json"]) ["gantt"]
    except (KeyError, TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=500, detail="Gantt chart job result is invalid.")
    if not isinstance(result, dict):
        raise HTTPException(status_code=500, detail="Gantt chart job result is invalid.")
    return job, result


def _delivery_summary(job_id: str) -> dict[str, int | str]:
    """Return a safe aggregate without exposing recipient IDs or provider correlation keys."""
    records = engine.fetch_dingtalk_delivery_logs(job_id)
    counts = {name: sum(row["status"] == name for row in records) for name in ("SENT", "FAILED", "SENDING")}
    total = len(records)
    if total == 0:
        delivery_status = "EMPTY"
    elif counts["SENT"] == total:
        delivery_status = "SENT"
    elif counts["SENT"]:
        delivery_status = "PARTIAL"
    elif counts["SENDING"]:
        delivery_status = "UNKNOWN"
    else:
        delivery_status = "FAILED"
    return {
        "status": delivery_status,
        "total": total,
        "sent": counts["SENT"],
        "failed": counts["FAILED"],
        "unknown": counts["SENDING"],
    }


def _local_development_principal() -> DashboardPrincipal:
    """Explicit auth-disabled mode is only for local development/test runs."""
    return DashboardPrincipal("local-development", "本地开发")


def _dashboard_principal(request: Request) -> DashboardPrincipal | None:
    if not dashboard_auth_enabled():
        return _local_development_principal()
    return session_from_request(request)


def _require_dashboard_api_principal(request: Request) -> DashboardPrincipal:
    """Apply the same server-side ``dashboard`` authorization to non-page routes."""
    principal = _dashboard_principal(request)
    if principal is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="DingTalk authentication is required.")
    if dashboard_auth_enabled():
        try:
            allowed = DASHBOARD_PERMISSION_CHECKER.has_permission(principal)
        except DashboardAuthError as exc:
            raise HTTPException(status_code=_auth_error_status(exc.code), detail=str(exc)) from exc
        if not allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="当前人员没有 dashboard 访问权限。")
    return principal


def _sse_event(event: str, payload: dict[str, Any]) -> str:
    """Serialize server-owned event data without treating it as HTML or browser code."""
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}\n\n"


def _auth_error_status(code: str) -> int:
    if code in {"DINGTALK_SSO_NOT_CONFIGURED", "DASHBOARD_SESSION_NOT_CONFIGURED", "DINGTALK_SSO_UPSTREAM"}:
        return status.HTTP_503_SERVICE_UNAVAILABLE
    if code == "DASHBOARD_PERMISSION_UNAVAILABLE":
        return status.HTTP_503_SERVICE_UNAVAILABLE
    return status.HTTP_401_UNAUTHORIZED


def _authenticate_dashboard_code(auth_code: str) -> DashboardPrincipal:
    client = DingTalkSSOClient(
        config.DINGTALK_SSO_APP_KEY,
        config.DINGTALK_SSO_APP_SECRET,
        config.DINGTALK_CORP_ID,
    )
    principal = client.exchange_auth_code(auth_code)
    if not DASHBOARD_PERMISSION_CHECKER.has_permission(principal):
        raise DashboardAuthError("PERMISSION_DENIED", "当前人员没有 dashboard 访问权限。")
    return principal
