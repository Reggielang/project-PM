"""Business-flow tests for persistent worker job execution."""
import unittest
from unittest.mock import patch

from api.jobs import execute_job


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

