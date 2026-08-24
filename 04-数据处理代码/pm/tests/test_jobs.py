"""Business-flow tests for persistent worker job execution."""
import unittest
from unittest.mock import patch

from api.jobs import execute_job
from api.worker import run_once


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
