"""Coverage for full YiDa source capture before normalization."""
import json
import unittest
from datetime import datetime
from unittest.mock import patch

import etl


class _Table:
    uuid = "FORM-TEST"

    def normalize(self, data, inst_id, create_time, modified_time):
        return {
            "项目代码": data.get("project_code"),
            "inst_id": inst_id,
            "_create_time": create_time,
            "_modified_time": modified_time,
            "_raw": data,
        }


class _Client:
    def fetch_all(self, _form_uuid):
        return [{
            "inst_id": "instance-001",
            "data": {"project_code": "FORM-001", "extra_field": "保留"},
            "instance_value": [{"component": "child"}],
            "version": "7",
            "create_time": "2026-09-02T00:00:00Z",
            "modified_time": "2026-09-02T01:00:00Z",
        }]


class RawCaptureTests(unittest.TestCase):
    @patch("etl.TABLES", {"F1": _Table(), "F2": _Table()})
    def test_capture_keeps_complete_instance_and_shared_fetch_time(self):
        captured_at = datetime(2026, 9, 2, 10, 0, 0)

        frames, raw_rows = etl.fetch_forms_with_raw(
            _Client(), ("F1", "F2"), fetched_at=captured_at
        )

        self.assertEqual(list(frames["F1"]["项目代码"]), ["FORM-001"])
        self.assertEqual(len(raw_rows), 2)
        self.assertTrue(all(row["fetched_at"] == captured_at for row in raw_rows))
        payload = json.loads(raw_rows[0]["raw_json"])
        self.assertEqual(payload["instance_value"][0]["component"], "child")
        self.assertEqual(payload["data"]["extra_field"], "保留")
        self.assertEqual(len(raw_rows[0]["raw_hash"]), 64)


if __name__ == "__main__":
    unittest.main()
