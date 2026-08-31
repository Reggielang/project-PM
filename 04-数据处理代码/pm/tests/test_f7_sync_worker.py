"""Tests for the isolated scheduled F7-to-F8 worker entry point."""
import unittest
from unittest.mock import patch

from api import f7_sync_worker


class F7SyncWorkerTests(unittest.TestCase):
    @patch("api.f7_sync_worker.sync_all_current_f7_tasks")
    def test_run_once_delegates_to_reconciliation(self, sync_all):
        expected = {
            "sourceInstanceCount": 2,
            "taskCount": 8,
            "created": 1,
            "updated": 2,
            "unchanged": 5,
            "invalidated": 0,
        }
        sync_all.return_value = expected

        self.assertEqual(f7_sync_worker.run_once(), expected)
        sync_all.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
