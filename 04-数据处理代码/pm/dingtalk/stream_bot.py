"""DingTalk Stream receiver for the one-project F7 export command."""
from __future__ import annotations

import logging

from dingtalk.command_service import (
    F7PermissionUnavailableError,
    F7ProjectRouteUnavailableError,
    GANTT_HELP_TEXT,
    HELP_TEXT,
    PROJECT_ROUTE_UNAVAILABLE_TEXT,
    submit_f7_export_command,
    submit_gantt_export_command,
)
from dingtalk.commands import is_f7_export_attempt, is_gantt_export_attempt

LOGGER = logging.getLogger(__name__)


async def handle_incoming_message(handler, incoming_message):
    """Handle one parsed SDK message; kept separate so command behavior is testable."""
    if getattr(incoming_message, "message_type", None) != "text":
        return "ignored"
    text = str(getattr(getattr(incoming_message, "text", None), "content", "") or "").strip()
    sender = str(
        getattr(incoming_message, "sender_staff_id", None)
        or getattr(incoming_message, "sender_id", None)
        or ""
    ).strip()
    if not sender:
        if is_gantt_export_attempt(text) or is_f7_export_attempt(text):
            handler.reply_text("无法识别发送人，暂时无法受理导出。请从钉钉会话重新发送指令。", incoming_message)
            return "sender_unavailable"
        return "ignored"

    # Gantt export is handled first; its command word never overlaps F7's, so a
    # non-Gantt message falls through untouched to the F7 handler below.
    try:
        command, accepted = submit_gantt_export_command(
            text,
            sender_user_id=sender,
            message_id=getattr(incoming_message, "message_id", None),
        )
    except F7ProjectRouteUnavailableError:
        handler.reply_text(PROJECT_ROUTE_UNAVAILABLE_TEXT, incoming_message)
        return "project_not_configured"
    except PermissionError:
        handler.reply_text("当前账号没有该项目的导出权限，无法导出甘特图。", incoming_message)
        return "forbidden"
    except F7PermissionUnavailableError:
        handler.reply_text("项目权限暂时无法校验，请稍后重试。", incoming_message)
        return "permission_unavailable"
    except ValueError:
        handler.reply_text(GANTT_HELP_TEXT, incoming_message)
        return "invalid"
    if command is not None:
        state = "已受理" if accepted.get("created") else "已存在，继续处理"
        handler.reply_text(
            f"{state}：甘特图 {command.project_code}\n任务编号：{accepted['jobId']}\n完成后将把甘特图 HTML 文件（zip）发送给你。",
            incoming_message,
        )
        return "accepted"
    if is_gantt_export_attempt(text):
        handler.reply_text(GANTT_HELP_TEXT, incoming_message)
        return "invalid"

    try:
        command, accepted = submit_f7_export_command(
            text,
            sender_user_id=sender,
            message_id=getattr(incoming_message, "message_id", None),
        )
    except F7ProjectRouteUnavailableError:
        handler.reply_text(PROJECT_ROUTE_UNAVAILABLE_TEXT, incoming_message)
        return "project_not_configured"
    except PermissionError:
        handler.reply_text("当前账号没有该项目的导出F7权限，无法导出 F7。", incoming_message)
        return "forbidden"
    except F7PermissionUnavailableError:
        handler.reply_text("项目权限暂时无法校验，请稍后重试。", incoming_message)
        return "permission_unavailable"
    except ValueError:
        handler.reply_text(HELP_TEXT, incoming_message)
        return "invalid"
    if command is None:
        if is_f7_export_attempt(text):
            handler.reply_text(HELP_TEXT, incoming_message)
            return "invalid"
        return "ignored"
    state = "已受理" if accepted.get("created") else "已存在，继续处理"
    handler.reply_text(
        f"{state}：F7 项目 {command.project_code}\n任务编号：{accepted['jobId']}\n完成后将把 Excel 文件发送给你。",
        incoming_message,
    )
    return "accepted"


def main():
    """Start the long-lived Stream connection used by the bot service container."""
    try:
        import dingtalk_stream
        from dingtalk_stream import AckMessage
    except ImportError as exc:  # pragma: no cover - exercised only in a misbuilt image
        raise RuntimeError("dingtalk-stream is required to run the bot receiver.") from exc

    from config import APP_KEY, APP_SECRET

    if not APP_KEY or not APP_SECRET:
        raise RuntimeError("DINGTALK_APP_KEY and DINGTALK_APP_SECRET are required for Stream mode.")

    class F7ExportHandler(dingtalk_stream.ChatbotHandler):
        async def process(self, callback: dingtalk_stream.CallbackMessage):
            incoming_message = dingtalk_stream.ChatbotMessage.from_dict(callback.data)
            result = await handle_incoming_message(self, incoming_message)
            LOGGER.info(
                "dingtalk_command_handled result=%s message_id=%s sender_present=%s",
                result, bool(incoming_message.message_id), bool(incoming_message.sender_staff_id),
            )
            return AckMessage.STATUS_OK, "OK"

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    credential = dingtalk_stream.Credential(APP_KEY, APP_SECRET)
    client = dingtalk_stream.DingTalkStreamClient(credential)
    client.register_callback_handler(
        dingtalk_stream.ChatbotMessage.TOPIC,
        F7ExportHandler(),
    )
    client.start_forever()


if __name__ == "__main__":
    main()
