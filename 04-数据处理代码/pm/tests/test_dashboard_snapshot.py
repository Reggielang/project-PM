import unittest
from datetime import datetime
from decimal import Decimal

from dashboard.snapshot import build_snapshot_rows


class DashboardSnapshotTests(unittest.TestCase):
    def test_rows_have_stable_keys_and_json_safe_values(self):
        rows = build_snapshot_rows(
            {
                "v4_cost": [
                    {
                        "project_code": "AC051",
                        "approved_budget": Decimal("100.2500"),
                        "updated_at": datetime(2026, 8, 25, 10, 0),
                    }
                ]
            },
            "2026-08-25T10:01:00+08:00",
        )

        self.assertEqual(
            [row["snapshotKey"] for row in rows],
            [
                'v4_cost:["AC051"]:approved_budget',
                'v4_cost:["AC051"]:updated_at',
            ],
        )
        self.assertEqual(rows[0]["value"], 100.25)
        self.assertEqual(rows[1]["value"], "2026-08-25T10:00:00")
        self.assertEqual(rows[0]["snapshotTime"], "2026-08-25T10:01:00+08:00")

    def test_unknown_table_is_rejected(self):
        with self.assertRaises(ValueError):
            build_snapshot_rows({"raw_projects": [{"id": 1}]}, "now")
