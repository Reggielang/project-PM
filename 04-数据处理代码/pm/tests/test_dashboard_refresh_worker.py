"""Tests for the isolated hourly dashboard refresh worker."""
import unittest
from unittest.mock import patch

from api import dashboard_refresh_worker


class DashboardRefreshWorkerTests(unittest.TestCase):
    @patch("api.dashboard_refresh_worker.refresh_dashboard")
    def test_run_once_delegates_to_dashboard_refresh(self, refresh_dashboard):
        expected = {
            "sourceRows": {"F1": 1, "F2": 1, "F3": 1, "F5": 1},
            "tableRows": {"kpi_overview": 1},
            "pipeline": {"projectCount": 1, "milestoneCount": 7},
        }
        refresh_dashboard.return_value = expected

        self.assertEqual(dashboard_refresh_worker.run_once(), expected)
        refresh_dashboard.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
