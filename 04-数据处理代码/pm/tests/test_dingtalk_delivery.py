"""Tests for per-recipient DingTalk delivery audit behavior."""
import hashlib
import os
import unittest
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

# Keep API authentication tests deterministic when unittest loads modules in another order.
os.environ.setdefault("PM_API_KEY", "test-api-key")

from dingtalk.service import deliver_gantt, deliver_gantt_export, deliver_report
from dingtalk.recipients import RecipientRoutes
from errors import JobInputError


class DingTalkDeliveryTests(unittest.TestCase):
    """A publication must retain separate outcomes for the report and each image."""

    @patch("dingtalk.service.engine.fetch_dingtalk_delivery_logs")
    @patch("dingtalk.service.engine.mark_dingtalk_delivery_sent")
    @patch("dingtalk.service.engine.begin_dingtalk_delivery")
    @patch("dingtalk.service.engine.fetch_gantt_chart_artifact")
    @patch("dingtalk.service.engine.create_dingtalk_delivery_log")
    @patch("dingtalk.service.resolve_recipient_routes")
    @patch("dingtalk.service.DingTalkRobotClient")
    def test_delivers_report_as_an_individual_audited_row(
        self, client_class, resolve_routes, create_log, fetch_artifact, begin_delivery, mark_sent, fetch_logs
    ):
        resolve_routes.return_value = RecipientRoutes(("user-001",), {})
        client = client_class.return_value
        client.recipients = ("user-001",)
        client.send_markdown.return_value = "report-message"
        client.send_png.return_value = "chart-message"
        create_log.return_value = {
            "delivery_id": "delivery-report", "recipient_user_id": "user-001",
            "delivery_type": "REPORT", "artifact_key": "report-push-job-001", "status": "PENDING",
        }
        fetch_logs.return_value = [{"status": "SENT"}]

        result = deliver_report(
            "report-push-job-001",
            report={"report_id": "report-001", "period": "weekly", "markdown": "# 周报"},
        )

        self.assertEqual(result, {"status": "SENT", "total": 1, "sent": 1, "failed": 0, "unknown": 0})
        client.send_markdown.assert_called_once_with(
            "项目整体周报", "# 周报", recipients=("user-001",)
        )
        client.send_png.assert_not_called()
        self.assertEqual(begin_delivery.call_count, 1)
        self.assertEqual(mark_sent.call_count, 1)
        self.assertEqual(create_log.call_args.kwargs["artifact_key"], "report-push-job-001")

    @patch("dingtalk.service.engine.fetch_dingtalk_delivery_logs")
    @patch("dingtalk.service.engine.begin_dingtalk_delivery")
    @patch("dingtalk.service.engine.create_dingtalk_delivery_log")
    @patch("dingtalk.service.resolve_recipient_routes")
    @patch("dingtalk.service.DingTalkRobotClient")
    def test_worker_recovery_never_resends_a_report_already_marked_sent(
        self, client_class, resolve_routes, create_log, begin_delivery, fetch_logs
    ):
        resolve_routes.return_value = RecipientRoutes(("user-001",), {})
        client = client_class.return_value
        client.recipients = ("user-001",)
        create_log.return_value = {
            "delivery_id": "delivery-report", "recipient_user_id": "user-001",
            "delivery_type": "REPORT", "artifact_key": "report-push-job-001", "status": "SENT",
        }
        fetch_logs.return_value = [{"status": "SENT"}]

        result = deliver_report(
            "report-push-job-001",
            report={"report_id": "report-rebuilt", "period": "weekly", "markdown": "# 周报"},
        )

        self.assertEqual(result["status"], "SENT")
        client.send_markdown.assert_not_called()
        begin_delivery.assert_not_called()

    @patch("dingtalk.service.engine.fetch_dingtalk_delivery_logs")
    @patch("dingtalk.service.engine.mark_dingtalk_delivery_sent")
    @patch("dingtalk.service.engine.begin_dingtalk_delivery")
    @patch("dingtalk.service.engine.create_dingtalk_delivery_log")
    @patch("dingtalk.service.resolve_recipient_routes")
    @patch("dingtalk.service.DingTalkRobotClient")
    def test_delivers_monthly_report_only_to_monthly_recipient_route(
        self, client_class, resolve_routes, create_log, begin_delivery, mark_sent, fetch_logs
    ):
        resolve_routes.return_value = RecipientRoutes(
            report_recipient_user_ids=("weekly-user",),
            gantt_recipient_user_ids_by_project={},
            monthly_report_recipient_user_ids=("monthly-user",),
        )
        client = client_class.return_value
        client.recipients = ("monthly-user",)
        client.send_markdown.return_value = "monthly-message"
        create_log.return_value = {
            "delivery_id": "delivery-monthly", "recipient_user_id": "monthly-user",
            "delivery_type": "REPORT", "artifact_key": "monthly-push-job", "status": "PENDING",
        }
        fetch_logs.return_value = [{"status": "SENT"}]

        result = deliver_report(
            "monthly-push-job",
            report={"report_id": "report-monthly", "period": "monthly", "markdown": "# 月报"},
        )

        self.assertEqual(result["status"], "SENT")
        self.assertEqual(client.recipients, ("monthly-user",))
        self.assertEqual(
            client_class.call_args.args[0]["recipient_user_ids"], ("monthly-user",)
        )
        client.send_markdown.assert_called_once_with(
            "项目整体月报", "# 月报", recipients=("monthly-user",)
        )
        self.assertEqual(create_log.call_args.kwargs["recipient_user_id"], "monthly-user")

    @patch("dingtalk.service.engine.fetch_dingtalk_delivery_logs")
    @patch("dingtalk.service.engine.mark_dingtalk_delivery_sent")
    @patch("dingtalk.service.engine.begin_dingtalk_delivery")
    @patch("dingtalk.service.engine.fetch_gantt_chart_artifact")
    @patch("dingtalk.service.engine.create_dingtalk_delivery_log")
    @patch("dingtalk.service.resolve_recipient_routes")
    @patch("dingtalk.service.DingTalkRobotClient")
    def test_delivers_each_gantt_chart_to_the_separate_gantt_recipient_list(
        self, client_class, resolve_routes, create_log, fetch_artifact, begin_delivery, mark_sent, fetch_logs
    ):
        resolve_routes.return_value = RecipientRoutes(
            report_recipient_user_ids=(),
            gantt_recipient_user_ids_by_project={"AC051": ("user-001", "user-002")},
        )
        client = client_class.return_value
        client.recipients = ("user-001", "user-002")
        client.send_file.side_effect = ["chart-message-1", "chart-message-2"]
        create_log.side_effect = [
            {
                "delivery_id": "delivery-chart-1", "recipient_user_id": "user-001",
                "delivery_type": "GANTT", "artifact_key": "chart-001", "status": "PENDING",
            },
            {
                "delivery_id": "delivery-chart-2", "recipient_user_id": "user-002",
                "delivery_type": "GANTT", "artifact_key": "chart-001", "status": "PENDING",
            },
        ]
        html = b"<!doctype html>interactive-gantt"
        fetch_artifact.return_value = {
            "chart_id": "chart-001", "project_name": "AC051",
            "html_blob": html, "html_sha256": hashlib.sha256(html).hexdigest(),
        }
        fetch_logs.return_value = [{"status": "SENT"}, {"status": "SENT"}]

        result = deliver_gantt("gantt-push-job-001", gantt={"charts": [{"chartId": "chart-001", "projectName": "AC051"}]})

        self.assertEqual(result, {"status": "SENT", "total": 2, "sent": 2, "failed": 0, "unknown": 0})
        client.send_markdown.assert_not_called()
        client.send_png.assert_not_called()
        self.assertEqual(client.send_file.call_count, 2)
        self.assertEqual(client.send_file.call_args_list[0].kwargs["recipients"], ("user-001",))
        self.assertEqual(client.send_file.call_args_list[1].kwargs["recipients"], ("user-002",))
        for call in client.send_file.call_args_list:
            self.assertEqual(call.kwargs["file_type"], "zip")
            self.assertEqual(call.args[0], "AC051-甘特图.zip")
            with ZipFile(BytesIO(call.args[1])) as archive:
                self.assertEqual(archive.namelist(), ["AC051-甘特图.html"])
                self.assertEqual(archive.read("AC051-甘特图.html"), html)
        self.assertEqual(begin_delivery.call_count, 2)
        self.assertEqual(mark_sent.call_count, 2)

    @patch("dingtalk.service.engine.fetch_dingtalk_delivery_logs")
    @patch("dingtalk.service.engine.mark_dingtalk_delivery_sent")
    @patch("dingtalk.service.engine.begin_dingtalk_delivery")
    @patch("dingtalk.service.engine.fetch_gantt_chart_artifact")
    @patch("dingtalk.service.engine.create_dingtalk_delivery_log")
    @patch("dingtalk.service.resolve_recipient_routes")
    @patch("dingtalk.service.DingTalkRobotClient")
    def test_skips_gantt_projects_without_a_yida_recipient_route(
        self, client_class, resolve_routes, create_log, fetch_artifact, begin_delivery, mark_sent, fetch_logs
    ):
        """All-project pushes must not fail merely because one project is not configured."""
        resolve_routes.return_value = RecipientRoutes(
            report_recipient_user_ids=(),
            gantt_recipient_user_ids_by_project={"AC051": ("chart-user-1",)},
        )
        client = client_class.return_value
        client.recipients = ()
        client.send_file.return_value = "chart-message"
        create_log.return_value = {
            "delivery_id": "delivery-chart-1", "recipient_user_id": "chart-user-1",
            "delivery_type": "GANTT", "artifact_key": "chart-001", "status": "PENDING",
        }
        html = b"<!doctype html>interactive-gantt"
        fetch_artifact.return_value = {
            "chart_id": "chart-001", "project_name": "AC051",
            "html_blob": html, "html_sha256": hashlib.sha256(html).hexdigest(),
        }
        fetch_logs.return_value = [{"status": "SENT"}]

        result = deliver_gantt("gantt-push-job-001", gantt={"charts": [
            {"chartId": "chart-001", "projectName": "AC051"},
            {"chartId": "chart-002", "projectName": "UNCONFIGURED"},
        ]})

        self.assertEqual(result, {"status": "SENT", "total": 1, "sent": 1, "failed": 0, "unknown": 0})
        client.send_file.assert_called_once()
        self.assertEqual(create_log.call_count, 1)
        self.assertEqual(begin_delivery.call_count, 1)
        self.assertEqual(mark_sent.call_count, 1)

    @patch("dingtalk.service.engine.fetch_dingtalk_delivery_logs")
    @patch("dingtalk.service.engine.create_dingtalk_delivery_log")
    @patch("dingtalk.service.resolve_recipient_routes")
    @patch("dingtalk.service.DingTalkRobotClient")
    def test_gantt_push_fails_when_no_recipient_route_matches(
        self, client_class, resolve_routes, create_log, fetch_logs
    ):
        """A generated chart that reaches nobody must fail, not report an empty success."""
        resolve_routes.return_value = RecipientRoutes(
            report_recipient_user_ids=(),
            gantt_recipient_user_ids_by_project={"AC051": ("chart-user-1",)},
        )
        client_class.return_value.recipients = ()
        fetch_logs.return_value = []

        with self.assertRaises(JobInputError):
            deliver_gantt("gantt-push-job-001", gantt={"charts": [
                {"chartId": "chart-001", "projectName": "PA280-A"},
            ]})
        create_log.assert_not_called()

    @patch("dingtalk.service.engine.fetch_dingtalk_delivery_logs")
    @patch("dingtalk.service.engine.mark_dingtalk_delivery_sent")
    @patch("dingtalk.service.engine.begin_dingtalk_delivery")
    @patch("dingtalk.service.engine.fetch_gantt_chart_artifact")
    @patch("dingtalk.service.engine.create_dingtalk_delivery_log")
    @patch("dingtalk.service.DingTalkRobotClient")
    def test_gantt_export_sends_one_html_zip_only_to_the_command_sender(
        self, client_class, create_log, fetch_artifact, begin_delivery, mark_sent, fetch_logs
    ):
        """The command variant replies to the sender, not the broadcast audience."""
        client = client_class.return_value
        client.send_file.return_value = "chart-message"
        create_log.return_value = {
            "delivery_id": "delivery-chart-1", "recipient_user_id": "user-001",
            "delivery_type": "GANTT", "artifact_key": "chart-001", "status": "PENDING",
        }
        html = b"<!doctype html>interactive-gantt"
        fetch_artifact.return_value = {
            "chart_id": "chart-001", "project_name": "PA280-A",
            "html_blob": html, "html_sha256": hashlib.sha256(html).hexdigest(),
        }
        fetch_logs.return_value = [{"status": "SENT"}]

        result = deliver_gantt_export(
            "gantt-export-push-001",
            gantt={"charts": [{"chartId": "chart-001", "projectName": "PA280-A"}]},
            recipient_user_id="user-001",
        )

        self.assertEqual(result, {"status": "SENT", "total": 1, "sent": 1, "failed": 0, "unknown": 0})
        client.send_markdown.assert_not_called()
        client.send_png.assert_not_called()
        client.send_file.assert_called_once()
        self.assertEqual(client.send_file.call_args.kwargs["recipients"], ("user-001",))
        self.assertEqual(client.send_file.call_args.kwargs["file_type"], "zip")
        self.assertEqual(create_log.call_args.kwargs["recipient_user_id"], "user-001")
        self.assertEqual(create_log.call_args.kwargs["delivery_type"], "GANTT")
        with ZipFile(BytesIO(client.send_file.call_args.args[1])) as archive:
            self.assertEqual(archive.namelist(), ["PA280-A-甘特图.html"])
            self.assertEqual(archive.read("PA280-A-甘特图.html"), html)

    @patch("dingtalk.service.engine.create_dingtalk_delivery_log")
    @patch("dingtalk.service.DingTalkRobotClient")
    def test_gantt_export_requires_a_recipient(self, client_class, create_log):
        with self.assertRaises(ValueError):
            deliver_gantt_export(
                "gantt-export-push-001",
                gantt={"charts": [{"chartId": "chart-001", "projectName": "PA280-A"}]},
                recipient_user_id="",
            )
        create_log.assert_not_called()
