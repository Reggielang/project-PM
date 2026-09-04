"""Tests for the interactive self-contained HTML Gantt renderer."""
import json
import re
import unittest

from gantt.render_html import _build_payload, render_gantt_html, render_gantt_html_bytes


def _task(group, name, start, end, **extra):
    row = {
        "task_group": group,
        "task_name": name,
        "planned_start": start,
        "planned_end": end,
    }
    row.update(extra)
    return row


class GanttRenderHtmlPayloadTests(unittest.TestCase):
    """The embedded data island must mirror the PNG renderer's task contract."""

    def test_groups_tasks_preserving_order_and_computes_the_plan_range(self):
        payload = _build_payload("PA280-A", [
            _task("工艺开发", "小试", "2026-01-05", "2026-03-20", owner="王五", completion="80%"),
            _task("项目启动", "立项", "2025-11-03", "2025-11-28"),
            _task("工艺开发", "中试", "2026-02-02", "2026-06-30", delay_reason="设备排队"),
        ], "F7-项目任务进度表")

        self.assertEqual(payload["projectName"], "PA280-A")
        self.assertEqual(payload["planStart"], "2025-11-03")
        self.assertEqual(payload["planEnd"], "2026-06-30")
        self.assertEqual(payload["source"], "F7-项目任务进度表")
        self.assertEqual(payload["taskCount"], 3)
        self.assertEqual([group["name"] for group in payload["groups"]], ["工艺开发", "项目启动"])
        startup = payload["groups"][1]["tasks"][0]
        self.assertEqual(startup["name"], "立项")
        self.assertEqual(startup["owner"], "")
        pilot = payload["groups"][0]["tasks"][1]
        self.assertEqual(pilot["note"], "设备排队")

    def test_falls_back_for_missing_group_and_name(self):
        payload = _build_payload("PM-001", [_task("", "", "2026-01-01", "2026-01-02")], "F7")

        self.assertEqual(payload["groups"][0]["name"], "未分组")
        self.assertEqual(payload["groups"][0]["tasks"][0]["name"], "未命名任务")

    def test_rejects_empty_or_invalid_task_rows(self):
        with self.assertRaisesRegex(ValueError, "without tasks"):
            _build_payload("PM-001", [], "F7")
        with self.assertRaisesRegex(ValueError, "planned_start must be YYYY-MM-DD"):
            _build_payload("PM-001", [_task("组", "任务", "2026/01/01", "2026-01-02")], "F7")
        with self.assertRaisesRegex(ValueError, "must not precede"):
            _build_payload("PM-001", [_task("组", "任务", "2026-01-02", "2026-01-01")], "F7")


class GanttRenderHtmlDocumentTests(unittest.TestCase):
    """The page must stay self-contained and interactive after embedding data."""

    def test_renders_one_document_with_zoom_and_collapse_controls(self):
        html = render_gantt_html("PA280-A", [_task("工艺开发", "小试", "2026-01-05", "2026-03-20")])

        self.assertTrue(html.startswith("<!doctype html>"))
        self.assertIn("<title>PA280-A 甘特图</title>", html)
        for needle in ('data-z="month"', 'data-z="quarter"', 'data-z="year"', "toggleAll", "PXD"):
            self.assertIn(needle, html)
        self.assertNotIn("__PAYLOAD__", html)
        self.assertNotIn("__TITLE__", html)

    def test_escapes_the_payload_island_against_markup_injection(self):
        html = render_gantt_html("<script&", [_task("组</script>", "<b>任务</b>", "2026-01-01", "2026-01-02")])

        island = re.search(r"var DATA = (.*?);\nvar PXD", html, re.S).group(1)
        self.assertNotIn("<", island)
        payload = json.loads(island)
        self.assertEqual(payload["projectName"], "<script&")
        self.assertEqual(payload["groups"][0]["name"], "组</script>")
        self.assertEqual(payload["groups"][0]["tasks"][0]["name"], "<b>任务</b>")

    def test_bytes_helper_returns_the_same_page_as_utf8(self):
        tasks = [_task("工艺开发", "小试", "2026-01-05", "2026-03-20", owner="王五")]

        page = render_gantt_html("PA280-A", tasks)
        self.assertEqual(render_gantt_html_bytes("PA280-A", tasks), page.encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
