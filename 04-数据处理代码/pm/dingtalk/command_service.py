"""Turn one DingTalk message into one durable, auditable F7 export job."""
from __future__ import annotations

import hashlib
import logging

from config import DINGTALK_F7_COMMAND_USER_IDS
from db import engine
from dingtalk.commands import (
    F7ExportCommand,
    GanttExportCommand,
    parse_f7_export_command,
    parse_gantt_export_command,
)
from dingtalk.recipients import resolve_recipient_routes


HELP_TEXT = (
    "未识别到有效的 F7 导出指令。\n"
    "格式：导出F7 <关联项目>\n"
    "示例：导出F7 AC051\n"
    "“关联项目”须与 F7 表单中已保存的值完全一致；不支持导出全部项目，且一次只能导出一个项目。"
)
GANTT_HELP_TEXT = (
    "未识别到有效的甘特图导出指令。\n"
    "格式：导出甘特图 <关联项目>\n"
    "示例：导出甘特图 PA280-A\n"
    "“关联项目”须与 F7 表单中已保存的值完全一致；不支持导出全部项目，且一次只能导出一个项目。"
)
PROJECT_ROUTE_UNAVAILABLE_TEXT = (
    "未找到该“关联项目”的“导出F7”配置。请确认项目名称或编码与 F7 的“关联项目”完全一致；"
    "如一致，请联系管理员在“后台推送人ID”中补充该项目的“导出F7”配置。"
)
LOGGER = logging.getLogger(__name__)


class F7PermissionUnavailableError(RuntimeError):
    """Raised when the YiDa permission source cannot be read safely."""


class F7ProjectRouteUnavailableError(RuntimeError):
    """Raised when a project has no configured F7 export route."""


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
    try:
        routes = resolve_recipient_routes()
    except Exception as exc:
        # Permission lookup is fail-closed: a transient YiDa failure must not
        # become an authorization bypass for a project export.
        LOGGER.warning("f7_export_permission_lookup_failed error_type=%s", type(exc).__name__)
        raise F7PermissionUnavailableError(
            "F7 project permission lookup is temporarily unavailable."
        ) from exc
    allowed_users = routes.f7_export_recipient_user_ids_by_project.get(command.project_code)
    if allowed_users is None:
        raise F7ProjectRouteUnavailableError(
            "F7 export route is not configured for this project."
        )
    if sender not in allowed_users:
        raise PermissionError("This DingTalk user has no F7 export permission for this project.")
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


def submit_gantt_export_command(
    text: str, *, sender_user_id: str, message_id: str | None = None
) -> tuple[GanttExportCommand | None, dict | None]:
    """Validate sender and enqueue exactly one interactive Gantt export.

    Permission deliberately reuses the '导出F7' project route: a user allowed to
    export a project's F7 workbook may also export its Gantt chart, so no new
    YiDa configuration is required. The result is sent only to the sender.
    """
    sender = str(sender_user_id or "").strip()
    if not sender:
        raise ValueError("DingTalk sender identity is missing.")
    command = parse_gantt_export_command(text)
    if command is None:
        return None, None
    if DINGTALK_F7_COMMAND_USER_IDS and sender not in DINGTALK_F7_COMMAND_USER_IDS:
        raise PermissionError("This DingTalk user is not allowed to request Gantt exports.")
    try:
        routes = resolve_recipient_routes()
    except Exception as exc:
        # Fail-closed: a transient YiDa failure must not bypass authorization.
        LOGGER.warning("gantt_export_permission_lookup_failed error_type=%s", type(exc).__name__)
        raise F7PermissionUnavailableError(
            "F7 project permission lookup is temporarily unavailable."
        ) from exc
    allowed_users = routes.f7_export_recipient_user_ids_by_project.get(command.project_code)
    if allowed_users is None:
        raise F7ProjectRouteUnavailableError(
            "F7 export route is not configured for this project."
        )
    if sender not in allowed_users:
        raise PermissionError("This DingTalk user has no F7 export permission for this project.")
    idempotency_key = None
    if message_id and str(message_id).strip():
        digest = hashlib.sha256(str(message_id).strip().encode("utf-8")).hexdigest()[:64]
        idempotency_key = f"dingtalk-gantt-export-{digest}"
    job, created = engine.create_api_job(
        job_type="GANTT_EXPORT_PUSH",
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
