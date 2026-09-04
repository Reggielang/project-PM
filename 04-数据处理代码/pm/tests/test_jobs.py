"""Business-flow tests for persistent worker job execution."""
import unittest
from unittest.mock import patch

from api.jobs import execute_job
from api.worker import run_once
from errors import JobInputError


class JobExecutionTests(unittest.TestCase):
    """The report flow must refresh dashboard data before reporting."""

    @patch("api.jobs.report_service.generate_project_report")
    @patch("api.jobs.dashboard_service.refresh_dashboard")
    def test_report_refreshes_before_generating(self, refresh_dashboard, generate_report):
        refresh_dashboard.return_value = {"tableRows": {"kpi_overview": 1}}
        generate_report.return_value = {
            "report_id": "report-001",
            "status": "fallback",
            "period": "weekly",
        }

        result = execute_job({"job_type": "REPORT", "period": "weekly", "dry_run": False})

        self.assertEqual(result["reportId"], "report-001")
        self.assertEqual(result["reportStatus"], "fallback")
        refresh_dashboard.assert_called_once_with()
        generate_report.assert_called_once_with("weekly", dry_run=False)

    @patch("api.jobs.report_service.generate_project_report")
    @patch("api.jobs.dashboard_service.refresh_dashboard")
    def test_report_stops_when_refresh_fails(self, refresh_dashboard, generate_report):
        refresh_dashboard.side_effect = RuntimeError("source unavailable")

        with self.assertRaisesRegex(RuntimeError, "source unavailable"):
            execute_job({"job_type": "REPORT", "period": "weekly", "dry_run": False})

        generate_report.assert_not_called()

    @patch("api.jobs.gantt_service.generate_f7_gantt_charts")
    def test_gantt_passes_the_requested_project_to_the_generator(self, generate_gantt):
        generate_gantt.return_value = {"chartCount": 1, "charts": []}

        result = execute_job({
            "job_id": "gantt-job-001",
            "job_type": "GANTT",
            "project_code": "AC051",
        })

        self.assertEqual(result, {"gantt": {"chartCount": 1, "charts": []}})
        generate_gantt.assert_called_once_with("gantt-job-001", project_code="AC051")

    @patch("api.jobs.f7_export_service.generate_f7_export")
    def test_f7_export_generates_one_requested_project(self, generate_export):
        generate_export.return_value = {
            "artifactId": "export-001", "projectCode": "AC051", "taskCount": 2
        }

        result = execute_job({
            "job_id": "f7-export-job-001", "job_type": "F7_EXPORT", "project_code": "AC051"
        })

        self.assertEqual(result, {"f7Export": generate_export.return_value})
        generate_export.assert_called_once_with("f7-export-job-001", project_code="AC051")

    @patch("api.jobs.f7_export_service.generate_f7_export")
    def test_f7_export_never_allows_a_missing_project(self, generate_export):
        generate_export.side_effect = ValueError("A single valid F7 project code is required")

        with self.assertRaisesRegex(ValueError, "single valid F7 project code"):
            execute_job({"job_id": "f7-export-job-001", "job_type": "F7_EXPORT", "project_code": None})

        generate_export.assert_called_once_with("f7-export-job-001", project_code=None)

    @patch("api.jobs.f7_task_sync.sync_f7_task_job")
    def test_f7_task_sync_job_reads_the_source_instance_and_event(self, sync_task):
        sync_task.return_value = {
            "sourceInstanceId": "F7-001",
            "taskCount": 2,
            "created": 1,
            "updated": 1,
            "invalidated": 0,
        }

        result = execute_job({
            "job_id": "f7-sync-job-001",
            "job_type": "F7_TASK_SYNC",
            "source_instance_id": "F7-001",
            "source_event": "edited",
        })

        self.assertEqual(result, {"f7TaskSync": sync_task.return_value})
        sync_task.assert_called_once_with("F7-001", "edited")

    @patch("api.jobs.f7_task_sync.sync_all_current_f7_tasks")
    def test_f7_task_backfill_job_uses_the_released_f7_source(self, sync_all):
        sync_all.return_value = {"sourceInstanceCount": 373, "created": 373}

        result = execute_job({"job_id": "f7-backfill-job-001", "job_type": "F7_TASK_BACKFILL"})

        self.assertEqual(result, {"f7TaskBackfill": sync_all.return_value})
        sync_all.assert_called_once_with()

    @patch("api.jobs.dingtalk_service.deliver_f7_export")
    @patch("api.jobs.f7_export_service.generate_f7_export")
    def test_f7_export_push_sends_the_workbook_to_the_requesting_user(
        self, generate_export, deliver_export
    ):
        generate_export.return_value = {
            "artifactId": "export-001", "projectCode": "AC051", "taskCount": 2
        }
        deliver_export.return_value = {"status": "SENT", "total": 1}

        result = execute_job({
            "job_id": "f7-export-push-001", "job_type": "F7_EXPORT_PUSH",
            "project_code": "AC051", "requested_by_user_id": "user-001",
        })

        self.assertEqual(result["delivery"]["status"], "SENT")
        generate_export.assert_called_once_with("f7-export-push-001", project_code="AC051")
        deliver_export.assert_called_once_with(
            "f7-export-push-001", export=generate_export.return_value,
            recipient_user_id="user-001",
        )

    @patch("api.jobs.dingtalk_service.deliver_report")
    @patch("api.jobs.report_service.generate_project_report")
    @patch("api.jobs.dashboard_service.refresh_dashboard")
    def test_report_push_refreshes_then_generates_and_delivers_to_report_recipients(
        self, refresh_dashboard, generate_report, deliver_report
    ):
        refresh_dashboard.return_value = {"tableRows": {"kpi_overview": 1}}
        generate_report.return_value = {"report_id": "report-001", "status": "ok", "markdown": "# 周报"}
        deliver_report.return_value = {"status": "SENT", "total": 1, "sent": 1, "failed": 0}

        result = execute_job({
            "job_id": "report-push-job-001",
            "job_type": "REPORT_PUSH",
            "period": "weekly",
            "dry_run": False,
        })

        self.assertEqual(result["reportId"], "report-001")
        self.assertEqual(result["delivery"]["status"], "SENT")
        refresh_dashboard.assert_called_once_with()
        generate_report.assert_called_once_with("weekly", dry_run=False)
        deliver_report.assert_called_once_with("report-push-job-001", report=generate_report.return_value)

    @patch("api.jobs.dingtalk_service.deliver_gantt")
    @patch("api.jobs.gantt_service.generate_f7_gantt_charts")
    def test_gantt_push_generates_and_delivers_only_gantt_to_gantt_recipients(
        self, generate_gantt, deliver_gantt
    ):
        generate_gantt.return_value = {"chartCount": 1, "charts": [{"chartId": "chart-001"}]}
        deliver_gantt.return_value = {"status": "SENT", "total": 1, "sent": 1, "failed": 0}

        result = execute_job({
            "job_id": "gantt-push-job-001", "job_type": "GANTT_PUSH", "project_code": "AC051"
        })

        self.assertEqual(result["gantt"]["chartCount"], 1)
        self.assertEqual(result["delivery"]["status"], "SENT")
        generate_gantt.assert_called_once_with("gantt-push-job-001", project_code="AC051")
        deliver_gantt.assert_called_once_with("gantt-push-job-001", gantt=generate_gantt.return_value)

    @patch("api.jobs.dingtalk_service.deliver_gantt_export")
    @patch("api.jobs.gantt_service.generate_f7_gantt_charts")
    def test_gantt_export_push_generates_and_sends_only_to_the_command_sender(
        self, generate_gantt, deliver_gantt_export
    ):
        generate_gantt.return_value = {
            "chartCount": 1, "charts": [{"chartId": "chart-001", "projectName": "PA280-A"}]
        }
        deliver_gantt_export.return_value = {"status": "SENT", "total": 1, "sent": 1, "failed": 0}

        result = execute_job({
            "job_id": "gantt-export-push-001", "job_type": "GANTT_EXPORT_PUSH",
            "project_code": "PA280-A", "requested_by_user_id": "user-001",
        })

        self.assertEqual(result["gantt"]["chartCount"], 1)
        self.assertEqual(result["delivery"]["status"], "SENT")
        generate_gantt.assert_called_once_with("gantt-export-push-001", project_code="PA280-A")
        deliver_gantt_export.assert_called_once_with(
            "gantt-export-push-001", gantt=generate_gantt.return_value,
            recipient_user_id="user-001",
        )

    @patch("api.jobs.dingtalk_service.retry_delivery")
    def test_delivery_retry_only_retries_prior_delivery(self, retry_delivery):
        retry_delivery.return_value = {
            "sourceJobId": "report-push-job-001", "reportId": "report-001",
            "delivery": {"status": "SENT", "total": 1, "sent": 1, "failed": 0},
        }

        result = execute_job({
            "job_id": "retry-job-001", "job_type": "DINGTALK_RETRY", "source_job_id": "report-push-job-001"
        })

        self.assertEqual(result["reportId"], "report-001")
        retry_delivery.assert_called_once_with("report-push-job-001")

    @patch("api.worker.engine.fail_api_job")
    @patch("api.worker.engine.delete_gantt_chart_artifacts")
    @patch("api.worker.execute_job", side_effect=RuntimeError("draw failed"))
    @patch("api.worker.engine.claim_next_api_job")
    def test_failed_gantt_job_removes_partial_artifacts(
        self, claim_job, execute_job_mock, delete_artifacts, fail_job
    ):
        claim_job.return_value = {"job_id": "gantt-job-001", "job_type": "GANTT"}

        self.assertTrue(run_once())

        delete_artifacts.assert_called_once_with("gantt-job-001")
        fail_job.assert_called_once_with("gantt-job-001", error_message="Job execution failed.")

    @patch("api.worker.engine.fail_api_job")
    @patch("api.worker.engine.delete_gantt_chart_artifacts")
    @patch("api.worker.execute_job", side_effect=JobInputError("F7 中找不到项目「PA028-A」"))
    @patch("api.worker.engine.claim_next_api_job")
    def test_input_error_stores_the_safe_reason_for_polling(
        self, claim_job, execute_job_mock, delete_artifacts, fail_job
    ):
        claim_job.return_value = {"job_id": "gantt-push-001", "job_type": "GANTT_PUSH"}

        self.assertTrue(run_once())

        delete_artifacts.assert_called_once_with("gantt-push-001")
        fail_job.assert_called_once_with(
            "gantt-push-001", error_message="F7 中找不到项目「PA028-A」"
        )

    @patch("api.worker.engine.delete_f7_export_artifacts")
    @patch("api.worker.engine.fail_api_job")
    @patch("api.worker.execute_job", side_effect=RuntimeError("delivery failed"))
    @patch("api.worker.dingtalk_service.deliver_f7_export_failure")
    @patch("api.worker.engine.claim_next_api_job")
    def test_failed_f7_export_push_removes_partial_excel(
        self, claim_job, notify_failure, execute_job_mock, fail_job, delete_artifacts
    ):
        claim_job.return_value = {
            "job_id": "f7-export-push-001", "job_type": "F7_EXPORT_PUSH",
            "requested_by_user_id": "user-001",
        }
        events = []
        delete_artifacts.side_effect = lambda _job_id: events.append("artifact_deleted")
        fail_job.side_effect = lambda _job_id, **_kwargs: events.append("job_failed")
        notify_failure.side_effect = lambda _job_id, **_kwargs: events.append("sender_notified")

        self.assertTrue(run_once())

        delete_artifacts.assert_called_once_with("f7-export-push-001")
        fail_job.assert_called_once_with(
            "f7-export-push-001", error_message="Job execution failed."
        )
        notify_failure.assert_called_once_with(
            "f7-export-push-001", recipient_user_id="user-001"
        )
        self.assertEqual(events, ["artifact_deleted", "job_failed", "sender_notified"])

    @patch("api.worker.engine.delete_gantt_chart_artifacts")
    @patch("api.worker.engine.fail_api_job")
    @patch("api.worker.execute_job", side_effect=RuntimeError("draw failed"))
    @patch("api.worker.dingtalk_service.deliver_gantt_export_failure")
    @patch("api.worker.engine.claim_next_api_job")
    def test_failed_gantt_export_push_removes_charts_and_notifies_the_sender(
        self, claim_job, notify_failure, execute_job_mock, fail_job, delete_artifacts
    ):
        claim_job.return_value = {
            "job_id": "gantt-export-push-001", "job_type": "GANTT_EXPORT_PUSH",
            "requested_by_user_id": "user-001",
        }
        events = []
        delete_artifacts.side_effect = lambda _job_id: events.append("artifact_deleted")
        fail_job.side_effect = lambda _job_id, **_kwargs: events.append("job_failed")
        notify_failure.side_effect = lambda _job_id, **_kwargs: events.append("sender_notified")

        self.assertTrue(run_once())

        delete_artifacts.assert_called_once_with("gantt-export-push-001")
        fail_job.assert_called_once_with(
            "gantt-export-push-001", error_message="Job execution failed."
        )
        notify_failure.assert_called_once_with(
            "gantt-export-push-001", recipient_user_id="user-001"
        )
        self.assertEqual(events, ["artifact_deleted", "job_failed", "sender_notified"])
