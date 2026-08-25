"""Tests for durable command-to-job handoff."""
import unittest
from unittest.mock import patch

from dingtalk.command_service import submit_f7_export_command


class DingTalkCommandServiceTests(unittest.TestCase):
    @patch("dingtalk.command_service.engine.create_api_job")
    def test_enqueues_one_project_for_the_sender(self, create_job):
        create_job.return_value = ({"job_id": "job-001", "status": "QUEUED"}, True)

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
