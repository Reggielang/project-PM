"""Tests for F7 export delivery audit and file selection."""
import unittest
from unittest.mock import patch

from dingtalk import service


class F7ExportDeliveryTests(unittest.TestCase):
    @patch("dingtalk.service._delivery_summary", return_value={"status": "SENT", "total": 1})
    @patch("dingtalk.service._send_record")
    @patch("dingtalk.service._new_client")
    @patch("dingtalk.service.engine.create_dingtalk_delivery_log")
    def test_delivers_only_to_the_command_sender(
        self, create_log, new_client, send_record, summary
    ):
        create_log.return_value = {
            "delivery_id": "delivery-001", "recipient_user_id": "user-001",
            "delivery_type": "F7_EXPORT", "artifact_key": "export-001", "status": "PENDING",
        }
        new_client.return_value = object()

        result = service.deliver_f7_export(
            "job-001",
            export={"artifactId": "export-001", "projectCode": "AC051"},
            recipient_user_id="user-001",
        )

        self.assertEqual(result["status"], "SENT")
        create_log.assert_called_once_with(
            job_id="job-001", recipient_user_id="user-001",
            delivery_type="F7_EXPORT", artifact_key="export-001",
        )
        send_record.assert_called_once()

    def test_missing_sender_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "delivery result"):
            service.deliver_f7_export(
                "job-001", export={"artifactId": "export-001", "projectCode": "AC051"},
                recipient_user_id=None,
            )

    @patch("dingtalk.service._delivery_summary", return_value={"status": "SENT", "total": 1})
    @patch("dingtalk.service._send_record")
    @patch("dingtalk.service._new_client")
    @patch("dingtalk.service.engine.create_dingtalk_delivery_log")
    def test_notifies_the_command_sender_when_an_export_cannot_finish(
        self, create_log, new_client, send_record, summary
    ):
        create_log.return_value = {
            "delivery_id": "delivery-001", "recipient_user_id": "user-001",
            "delivery_type": "F7_EXPORT_NOTICE", "artifact_key": "job-001", "status": "PENDING",
        }
        new_client.return_value = object()

        result = service.deliver_f7_export_failure("job-001", recipient_user_id="user-001")

        self.assertEqual(result["status"], "SENT")
        create_log.assert_called_once_with(
            job_id="job-001", recipient_user_id="user-001",
            delivery_type="F7_EXPORT_NOTICE", artifact_key="job-001",
        )
        self.assertEqual(send_record.call_args.kwargs["report_title"], "F7导出未完成")
