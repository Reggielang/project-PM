"""Tests for durable command-to-job handoff."""
import unittest
from unittest.mock import patch

from dingtalk.command_service import F7ProjectRouteUnavailableError, submit_f7_export_command
from dingtalk.recipients import RecipientRoutes


class DingTalkCommandServiceTests(unittest.TestCase):
    @patch("dingtalk.command_service.resolve_recipient_routes")
    @patch("dingtalk.command_service.engine.create_api_job")
    def test_enqueues_one_project_for_the_sender(self, create_job, resolve_routes):
        create_job.return_value = ({"job_id": "job-001", "status": "QUEUED"}, True)
        resolve_routes.return_value = RecipientRoutes(
            (), {"AC051": ("chart-user",)}, {"AC051": ("user-001",)}
        )

        command, accepted = submit_f7_export_command(
            "导出F7 AC051", sender_user_id="user-001", message_id="message-001"
        )

        self.assertEqual(command.project_code, "AC051")
        self.assertEqual(accepted["jobId"], "job-001")
        create_job.assert_called_once_with(
            job_type="F7_EXPORT_PUSH",
            project_code="AC051",
            requested_by_user_id="user-001",
            idempotency_key=unittest.mock.ANY,
        )

    @patch("dingtalk.command_service.resolve_recipient_routes")
    @patch("dingtalk.command_service.engine.create_api_job")
    def test_rejects_sender_without_project_f7_export_permission(self, create_job, resolve_routes):
        resolve_routes.return_value = RecipientRoutes(
            (), {"AC051": ("chart-user",)}, {"AC051": ("other-user",)}
        )
        with self.assertRaisesRegex(PermissionError, "no F7 export permission"):
            submit_f7_export_command("导出F7 AC051", sender_user_id="user-001")
        create_job.assert_not_called()

    @patch("dingtalk.command_service.resolve_recipient_routes")
    @patch("dingtalk.command_service.engine.create_api_job")
    def test_explains_when_the_requested_project_has_no_export_configuration(
        self, create_job, resolve_routes
    ):
        resolve_routes.return_value = RecipientRoutes((), {"AC051": ("chart-user",)}, {})

        with self.assertRaises(F7ProjectRouteUnavailableError):
            submit_f7_export_command("导出F7 UNKNOWN", sender_user_id="user-001")

        create_job.assert_not_called()

    @patch("dingtalk.command_service.resolve_recipient_routes", side_effect=RuntimeError("YiDa down"))
    @patch("dingtalk.command_service.engine.create_api_job")
    def test_fails_closed_when_permission_source_is_unavailable(self, create_job, _resolve_routes):
        from dingtalk.command_service import F7PermissionUnavailableError

        with self.assertRaises(F7PermissionUnavailableError):
            submit_f7_export_command("导出F7 AC051", sender_user_id="user-001")
        create_job.assert_not_called()

    @patch("dingtalk.command_service.engine.create_api_job")
    def test_rejects_all_projects_before_writing_a_job(self, create_job):
        with self.assertRaisesRegex(ValueError, "all projects"):
            submit_f7_export_command("导出F7 全部", sender_user_id="user-001")
        create_job.assert_not_called()

    @patch("dingtalk.command_service.engine.create_api_job")
    def test_ignores_ordinary_chat(self, create_job):
        self.assertEqual(
            submit_f7_export_command("你好", sender_user_id="user-001"), (None, None)
        )
        create_job.assert_not_called()
