"""门户超级管理员与内部调度共用钉钉通讯录同步入口。"""
from __future__ import annotations

from threading import Lock

from fastapi import BackgroundTasks, APIRouter, HTTPException, Request, Response

from api.internal_auth import require_internal
from dingtalk import roster
from dingtalk.directory import DingTalkDirectoryError


router = APIRouter()
_refreshing = Lock()
_failed = False


def _refresh():
    global _failed
    _failed = True
    try:
        snapshot = roster.build()
        roster.save_snapshot(snapshot)
        _failed = False
        return snapshot
    finally:
        _refreshing.release()


def _manual_refresh():
    import logging
    try:
        _refresh()
    except Exception as exc:
        logging.getLogger(__name__).error("roster_refresh_failed type=%s", type(exc).__name__)


@router.get("/api/center/roster", include_in_schema=False)
def roster_status(request: Request):
    from api.routes_center import portal_admin
    from db import engine
    portal_admin(request)
    with engine.get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(DISTINCT user_id) AS total, MAX(snapshot_at) AS updated FROM board_roster_members")
        row = cur.fetchone()
    return {"total": row["total"], "updated": row["updated"].isoformat() + "Z" if row["updated"] else None,
            "running": _refreshing.locked(), "failed": _failed and not _refreshing.locked()}


@router.post("/api/center/roster/refresh", status_code=202, include_in_schema=False)
def manual_refresh(request: Request, tasks: BackgroundTasks):
    from api.routes_center import portal_admin
    portal_admin(request)
    if not _refreshing.acquire(blocking=False):
        raise HTTPException(409, "通讯录正在同步")
    tasks.add_task(_manual_refresh)
    return {"running": True}


@router.get("/internal/roster", include_in_schema=False)
def stored_roster(request: Request, response: Response):
    require_internal(request)
    snapshot = roster.load_snapshot(ttl=-1)
    if snapshot is None:
        raise HTTPException(status_code=503, detail="Roster snapshot is unavailable.")
    response.headers["Cache-Control"] = "no-store"
    return {"builtAt": snapshot.built_at, "people": snapshot.people}


@router.post("/internal/roster/refresh", include_in_schema=False)
def refresh_roster(request: Request, response: Response):
    require_internal(request)
    if not _refreshing.acquire(blocking=False):
        raise HTTPException(409, "通讯录正在同步")
    try:
        snapshot = _refresh()
    except (roster.RosterError, DingTalkDirectoryError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    response.headers["Cache-Control"] = "no-store"
    return {"builtAt": snapshot.built_at, "names": len(snapshot),
            "memberships": len(snapshot.memberships)}
