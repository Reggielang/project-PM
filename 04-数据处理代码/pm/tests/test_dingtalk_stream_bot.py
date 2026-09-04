"""Tests for Stream message handling without opening a network connection."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from dingtalk.stream_bot import handle_incoming_message


class _Handler:
    def __init__(self):
        self.replies = []

    def reply_text(self, text, incoming):
        self.replies.append((text, incoming))


class DingTalkStreamBotTests(unittest.TestCase):
    def test_accepts_one_project_and_replies_with_job_id(self):
        handler = _Handler()
        incoming = SimpleNamespace(
            message_type="text", text=SimpleNamespace(content="导出F7 AC051"),
            sender_staff_id="user-001", sender_id=None, message_id="message-001",
        )
        with patch(
            "dingtalk.stream_bot.submit_f7_export_command",
            return_value=(SimpleNamespace(project_code="AC051"), {
                "jobId": "job-001", "created": True,
            }),
        ):
            result = asyncio.run(handle_incoming_message(handler, incoming))
        self.assertEqual(result, "accepted")
        self.assertIn("job-001", handler.replies[0][0])

    def test_replies_with_bounded_help_for_all_projects(self):
        handler = _Handler()
        incoming = SimpleNamespace(
            message_type="text", text=SimpleNamespace(content="导出F7 全部"),
            sender_staff_id="user-001", sender_id=None, message_id="message-001",
        )
        with patch(
            "dingtalk.stream_bot.submit_f7_export_command",
            side_effect=ValueError("all projects"),
        ):
            result = asyncio.run(handle_incoming_message(handler, incoming))
        self.assertEqual(result, "invalid")
        self.assertIn("不支持导出全部项目", handler.replies[0][0])

    def test_replies_when_an_f7_export_command_has_the_wrong_format(self):
        handler = _Handler()
        incoming = SimpleNamespace(
            message_type="text", text=SimpleNamespace(content="导出 F7 AC051"),
            sender_staff_id="user-001", sender_id=None, message_id="message-001",
        )

        result = asyncio.run(handle_incoming_message(handler, incoming))

        self.assertEqual(result, "invalid")
        self.assertIn("关联项目", handler.replies[0][0])

    def test_ignores_ordinary_chat_when_the_sender_identity_is_missing(self):
        handler = _Handler()
        incoming = SimpleNamespace(
            message_type="text", text=SimpleNamespace(content="你好"),
            sender_staff_id=None, sender_id=None, message_id="message-001",
        )

        result = asyncio.run(handle_incoming_message(handler, incoming))

        self.assertEqual(result, "ignored")
        self.assertEqual(handler.replies, [])

    def test_explains_when_an_f7_export_attempt_has_no_sender_identity(self):
        handler = _Handler()
        incoming = SimpleNamespace(
            message_type="text", text=SimpleNamespace(content="导出F7 AC051"),
            sender_staff_id=None, sender_id=None, message_id="message-001",
        )

        result = asyncio.run(handle_incoming_message(handler, incoming))

        self.assertEqual(result, "sender_unavailable")
        self.assertIn("发送人", handler.replies[0][0])

    def test_replies_when_the_project_has_no_export_configuration(self):
        from dingtalk.command_service import F7ProjectRouteUnavailableError

        handler = _Handler()
        incoming = SimpleNamespace(
            message_type="text", text=SimpleNamespace(content="导出F7 UNKNOWN"),
            sender_staff_id="user-001", sender_id=None, message_id="message-001",
        )
        with patch(
            "dingtalk.stream_bot.submit_f7_export_command",
            side_effect=F7ProjectRouteUnavailableError(),
        ):
            result = asyncio.run(handle_incoming_message(handler, incoming))

        self.assertEqual(result, "project_not_configured")
        self.assertIn("导出F7", handler.replies[0][0])

    def test_replies_when_permission_source_is_unavailable(self):
        from dingtalk.command_service import F7PermissionUnavailableError

        handler = _Handler()
        incoming = SimpleNamespace(
            message_type="text", text=SimpleNamespace(content="导出F7 AC051"),
            sender_staff_id="user-001", sender_id=None, message_id="message-001",
        )
        with patch(
            "dingtalk.stream_bot.submit_f7_export_command",
            side_effect=F7PermissionUnavailableError(),
        ):
            result = asyncio.run(handle_incoming_message(handler, incoming))
        self.assertEqual(result, "permission_unavailable")
        self.assertIn("权限暂时无法校验", handler.replies[0][0])

    def test_replies_with_project_permission_forbidden(self):
        handler = _Handler()
        incoming = SimpleNamespace(
            message_type="text", text=SimpleNamespace(content="导出F7 AC051"),
            sender_staff_id="user-001", sender_id=None, message_id="message-001",
        )
        with patch(
            "dingtalk.stream_bot.submit_f7_export_command",
            side_effect=PermissionError("no project permission"),
        ):
            result = asyncio.run(handle_incoming_message(handler, incoming))
        self.assertEqual(result, "forbidden")
        self.assertIn("没有该项目的导出F7权限", handler.replies[0][0])

    def test_accepts_one_gantt_project_and_replies_with_job_id(self):
        handler = _Handler()
        incoming = SimpleNamespace(
            message_type="text", text=SimpleNamespace(content="导出甘特图 PA280-A"),
            sender_staff_id="user-001", sender_id=None, message_id="message-002",
        )
        with patch(
            "dingtalk.stream_bot.submit_gantt_export_command",
            return_value=(SimpleNamespace(project_code="PA280-A"), {
                "jobId": "job-002", "created": True,
            }),
        ):
            result = asyncio.run(handle_incoming_message(handler, incoming))
        self.assertEqual(result, "accepted")
        self.assertIn("job-002", handler.replies[0][0])
        self.assertIn("甘特图", handler.replies[0][0])

    def test_replies_with_gantt_help_for_a_malformed_gantt_command(self):
        handler = _Handler()
        incoming = SimpleNamespace(
            message_type="text", text=SimpleNamespace(content="导出 甘特图 PA280-A"),
            sender_staff_id="user-001", sender_id=None, message_id="message-002",
        )

        result = asyncio.run(handle_incoming_message(handler, incoming))

        self.assertEqual(result, "invalid")
        self.assertIn("导出甘特图", handler.replies[0][0])

    def test_replies_with_gantt_project_permission_forbidden(self):
        handler = _Handler()
        incoming = SimpleNamespace(
            message_type="text", text=SimpleNamespace(content="导出甘特图 PA280-A"),
            sender_staff_id="user-001", sender_id=None, message_id="message-002",
        )
        with patch(
            "dingtalk.stream_bot.submit_gantt_export_command",
            side_effect=PermissionError("no project permission"),
        ):
            result = asyncio.run(handle_incoming_message(handler, incoming))
        self.assertEqual(result, "forbidden")
        self.assertIn("无法导出甘特图", handler.replies[0][0])

    def test_gantt_export_attempt_without_sender_identity_is_explained(self):
        handler = _Handler()
        incoming = SimpleNamespace(
            message_type="text", text=SimpleNamespace(content="导出甘特图 PA280-A"),
            sender_staff_id=None, sender_id=None, message_id="message-002",
        )

        result = asyncio.run(handle_incoming_message(handler, incoming))

        self.assertEqual(result, "sender_unavailable")
        self.assertIn("发送人", handler.replies[0][0])
