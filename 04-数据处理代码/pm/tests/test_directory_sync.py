"""Tests for the isolated daily DingTalk directory synchronization."""
import unittest
from unittest.mock import patch

import pandas as pd

from dingtalk import directory_sync


class DirectorySyncTests(unittest.TestCase):
    @patch("dingtalk.directory_sync.engine.upsert_person_directory", return_value=2)
    @patch("dingtalk.directory_sync.resolve_person_directory")
    @patch("dingtalk.directory_sync.extract_person_user_ids", return_value={
        "user-1": "member-1",
        "user-2": "member-2",
    })
    @patch("dingtalk.directory_sync.etl.fetch_df", return_value=pd.DataFrame([{"row": 1}]))
    def test_sync_reads_f1_and_persists_directory_rows(
        self, fetch_df, extract_people, resolve_directory, upsert_directory
    ):
        resolve_directory.return_value = [
            {"user_id": "user-1", "lookup_status": "OK"},
            {"user_id": "user-2", "lookup_status": "LOOKUP_FAILED"},
        ]

        result = directory_sync.sync_directory_once(client=object())

        fetch_df.assert_called_once()
        extract_people.assert_called_once()
        resolve_directory.assert_called_once_with({
            "user-1": "member-1",
            "user-2": "member-2",
        })
        upsert_directory.assert_called_once_with(resolve_directory.return_value)
        self.assertEqual(result["sourceRowCount"], 1)
        self.assertEqual(result["personUserIdCount"], 2)
        self.assertEqual(result["resolvedRowCount"], 2)
        self.assertEqual(result["writtenRowCount"], 2)
        self.assertEqual(result["statusCounts"], {"OK": 1, "LOOKUP_FAILED": 1})


if __name__ == "__main__":
    unittest.main()
