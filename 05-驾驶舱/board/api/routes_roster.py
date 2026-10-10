"""只供 PM 内部周提醒读取已保存的花名册。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response

from api.internal_auth import require_internal
from dingtalk import roster
from dingtalk.directory import DingTalkDirectoryError


router = APIRouter()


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
    try:
        snapshot = roster.build()
        roster.save_snapshot(snapshot)
    except (roster.RosterError, DingTalkDirectoryError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    response.headers["Cache-Control"] = "no-store"
    return {"builtAt": snapshot.built_at, "names": len(snapshot),
            "memberships": len(snapshot.memberships)}
