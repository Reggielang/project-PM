"""Turn one DingTalk message into one durable, auditable F7 export job."""
from __future__ import annotations

import hashlib

from config import DINGTALK_F7_COMMAND_USER_IDS
from db import engine
from dingtalk.commands import F7ExportCommand, parse_f7_export_command


HELP_TEXT = "格式：导出F7 项目编码\n不支持导出全部项目，请指定一个项目编码。"


def submit_f7_export_command(
    text: str, *, sender_user_id: str, message_id: str | None = None
) -> tuple[F7ExportCommand | None, dict | None]:
    """Validate sender and enqueue exactly one project export.

    ``None`` is returned for ordinary non-command messages so the bot can stay
    quiet. Invalid export commands raise a bounded ValueError for a helpful
    reply, while database details remain inside the worker/API logs.
    """
    sender = str(sender_user_id or "").strip()
    if not sender:
        raise ValueError("DingTalk sender identity is missing.")
    command = parse_f7_export_command(text)
    if command is None:
        return None, None
    if DINGTALK_F7_COMMAND_USER_IDS and sender not in DINGTALK_F7_COMMAND_USER_IDS:
        raise PermissionError("This DingTalk user is not allowed to request F7 exports.")
    idempotency_key = None
    if message_id and str(message_id).strip():
        digest = hashlib.sha256(str(message_id).strip().encode("utf-8")).hexdigest()[:64]
        idempotency_key = f"dingtalk-f7-{digest}"
    job, created = engine.create_api_job(
        job_type="F7_EXPORT_PUSH",
        project_code=command.project_code,
        requested_by_user_id=sender,
        idempotency_key=idempotency_key,
    )
    return command, {
        "jobId": job["job_id"],
        "status": job["status"],
        "created": created,
        "projectCode": command.project_code,
    }
