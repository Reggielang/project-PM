"""PM 内部提醒推送入口；由独立 CLI 完成分组、发送与去重。"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from api.internal_auth import require_internal
from scripts.push_issue_reminder import week_id
from scripts.push_project_inactivity import previous_month


router = APIRouter()
BOARD_ROOT = Path(__file__).resolve().parents[1]


class PushRequest(BaseModel):
    commit: bool = False
    week: str | None = Field(default=None, pattern=r"^\d{4}-W(?:0[1-9]|[1-4]\d|5[0-3])$")


@router.post("/internal/issue-reminders", include_in_schema=False)
def push_reminders(request: Request, response: Response, body: PushRequest):
    require_internal(request)
    week = body.week or week_id()
    command = [sys.executable, "scripts/push_issue_reminder.py", "--week", week]
    if body.commit:
        command.append("--commit")
    try:
        result = subprocess.run(command, cwd=BOARD_ROOT, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=900, check=False)
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail="Reminder task timed out.") from exc
    if result.returncode == 75:
        raise HTTPException(status_code=409, detail="Reminder task is already running.")
    if result.returncode != 0:
        raise HTTPException(status_code=500, detail={"output": result.stdout, "error": result.stderr})
    response.headers["Cache-Control"] = "no-store"
    return {"week": week, "committed": body.commit, "output": result.stdout}


class MonthlyPushRequest(BaseModel):
    commit: bool = False
    month: str | None = Field(default=None, pattern=r"^\d{4}-(?:0[1-9]|1[0-2])$")


@router.post("/internal/project-inactivity-reminders", include_in_schema=False)
def push_project_inactivity(request: Request, response: Response, body: MonthlyPushRequest):
    require_internal(request)
    month = body.month or previous_month()
    command = [sys.executable, "scripts/push_project_inactivity.py", "--month", month]
    if body.commit:
        command.append("--commit")
    try:
        result = subprocess.run(command, cwd=BOARD_ROOT, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=900, check=False)
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail="Reminder task timed out.") from exc
    if result.returncode == 75:
        raise HTTPException(status_code=409, detail="Reminder task is already running.")
    if result.returncode != 0:
        raise HTTPException(status_code=500, detail={"output": result.stdout, "error": result.stderr})
    response.headers["Cache-Control"] = "no-store"
    return {"month": month, "committed": body.commit, "output": result.stdout}
