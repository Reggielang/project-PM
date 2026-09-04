"""Tests for generating stored F7 Gantt chart image artifacts."""
import unittest
from unittest.mock import patch

from gantt.service import generate_f7_gantt_charts


class F7GanttServiceTests(unittest.TestCase):
    """Keep per-job image artifacts isolated beneath the configured work folder."""

    @patch("gantt.service.engine.save_gantt_chart_artifact")
    @patch("gantt.service.fetch_f7_gantt_tasks")
    def test_persists_one_png_blob_per_project(self, fetch_tasks, save_artifact):
        fetch_tasks.return_value = {
            "source_form_uuid": "F7",
            "skipped_rows": [{"reason": "missing_schedule"}],
            "tasks": [
                {
                    "project_name": "PM-002",
                    "task_group": "工艺开发",
                    "task_name": "中试放大",
                    "planned_start": "2026-09-01",
                    "planned_end": "2026-09-12",
                    "owner": "李四",
                },
                {
                    "project_name": "PM-001",
                    "task_group": "项目启动准备",
                    "task_name": "立项资料准备",
                    "planned_start": "2026-08-01",
                    "planned_end": "2026-08-08",
                    "owner": "张三",
                },
            ],
        }
        result = generate_f7_gantt_charts("job-001", client=object())

        self.assertEqual(result["sourceFormUuid"], "F7")
        self.assertEqual(result["chartCount"], 2)
        self.assertEqual(result["skippedRowCount"], 1)
        self.assertEqual(
            [chart["projectName"] for chart in result["charts"]], ["PM-001", "PM-002"]
        )
        self.assertFalse(any("fileName" in chart for chart in result["charts"]))
        self.assertEqual(save_artifact.call_count, 2)
        for call in save_artifact.call_args_list:
            self.assertEqual(call.kwargs["job_id"], "job-001")
            self.assertEqual(call.kwargs["source_form_uuid"], "F7")
            self.assertEqual(call.kwargs["image_png"][:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(call.kwargs["html_blob"][:15], b"<!doctype html>")
        self.assertEqual(
            [chart["chartId"] for chart in result["charts"]],
            [call.kwargs["chart_id"] for call in save_artifact.call_args_list],
        )

    @patch("gantt.service.engine.save_gantt_chart_artifact")
    @patch("gantt.service.fetch_f7_gantt_tasks")
    def test_persists_only_the_requested_project(self, fetch_tasks, save_artifact):
        fetch_tasks.return_value = {
            "source_form_uuid": "F7",
            "skipped_rows": [
                {"project_name": "AC051", "reason": "missing_schedule"},
                {"project_name": "PM-001", "reason": "end_before_start"},
            ],
            "tasks": [
                {
                    "project_name": "AC051",
                    "task_group": "工艺开发",
                    "task_name": "中试放大",
                    "planned_start": "2026-09-01",
                    "planned_end": "2026-09-12",
                },
                {
                    "project_name": "PM-001",
                    "task_group": "项目启动准备",
                    "task_name": "立项资料准备",
                    "planned_start": "2026-08-01",
                    "planned_end": "2026-08-08",
                },
            ],
        }

        result = generate_f7_gantt_charts(
            "job-001", project_code="AC051", client=object()
        )

        self.assertEqual(result["projectCode"], "AC051")
        self.assertEqual(result["chartCount"], 1)
        self.assertEqual(result["skippedRowCount"], 1)
        self.assertEqual(result["charts"][0]["projectName"], "AC051")
        self.assertEqual(save_artifact.call_count, 1)

    @patch("gantt.service.engine.save_gantt_chart_artifact")
    @patch("gantt.service.fetch_f7_gantt_tasks")
    def test_missing_requested_project_fails_loudly(self, fetch_tasks, save_artifact):
        # A wrong project code (here PA028-A vs the real PA280-A) must not report
        # an empty success that hides the fact nothing was charted or delivered.
        fetch_tasks.return_value = {
            "source_form_uuid": "F7",
            "skipped_rows": [],
            "tasks": [
                {
                    "project_name": "PA280-A",
                    "task_group": "工艺开发",
                    "task_name": "中试放大",
                    "planned_start": "2026-09-01",
                    "planned_end": "2026-09-12",
                },
            ],
        }

        with self.assertRaises(ValueError):
            generate_f7_gantt_charts("job-001", project_code="PA028-A", client=object())
        save_artifact.assert_not_called()


if __name__ == "__main__":
    unittest.main()
