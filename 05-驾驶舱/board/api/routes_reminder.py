"""PM 内部提醒推送入口；由独立 CLI 完成分组、发送与去重。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, model_validator

from api.internal_auth import require_internal
from scripts.push_issue_reminder import week_id
from scripts.push_project_inactivity import previous_week, week_bounds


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


class ProjectInactivityPushRequest(BaseModel):
    commit: bool = False
    week: str | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_month(cls, values):
        if isinstance(values, dict) and "month" in values:
            raise ValueError("项目提醒已改为按周检查，请使用 week（YYYY-Www），不再接受 month。")
        return values


@router.post("/internal/project-inactivity-reminders", include_in_schema=False)
def push_project_inactivity(request: Request, response: Response, body: ProjectInactivityPushRequest):
    require_internal(request)
    week = body.week if body.week is not None else previous_week()
    try:
        week_bounds(week)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    command = [sys.executable, "scripts/push_project_inactivity.py", "--week", week]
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



class KmWeeklyUpdatePushRequest(BaseModel):
    model_config = {"extra": "forbid"}
    commit: bool = Field(default=False, strict=True)


@router.post("/internal/km-weekly-update-reminders", include_in_schema=False)
def push_km_weekly_update(request: Request, response: Response, body: KmWeeklyUpdatePushRequest):
    require_internal(request)
    command = [sys.executable, "scripts/push_km_weekly_update.py"]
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
    try:
        payload = json.loads(result.stdout)
        payload = {key: payload[key] for key in ("week", "checked_week", "deadline", "committed", "output")}
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=500, detail="Invalid reminder task result.") from exc
    response.headers["Cache-Control"] = "no-store"
    return payload


class CenterReminderRequest(BaseModel):
    model_config = {"extra": "forbid"}
    commit: bool = Field(default=False, strict=True)


@router.post("/internal/center-weekly-reminders", include_in_schema=False)
def push_center(request: Request, response: Response, body: CenterReminderRequest):
    require_internal(request)
    from datetime import datetime
    from scripts.push_center_weekly import BEIJING, run
    from scripts.push_issue_reminder import PushBusy

    response.headers["Cache-Control"] = "no-store"
    try:
        count = run(datetime.now(BEIJING), body.commit)
    except PushBusy as exc:
        raise HTTPException(409, "统筹提醒正在执行") from exc
    except RuntimeError as exc:
        raise HTTPException(500, "统筹提醒未完成，请核对配置和推送日志") from exc
    return {"committed": body.commit, "recipients": count}
