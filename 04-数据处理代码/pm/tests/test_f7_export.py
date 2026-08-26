"""Tests for exporting one F7 project into the business Excel layout."""
from __future__ import annotations

from io import BytesIO
import unittest

from openpyxl import load_workbook

from gantt.f7_export import _template_path, build_f7_workbook, export_f7_project_xlsx, fetch_f7_project_for_export


def _project(name="AC051"):
    return {
        "project_name": name,
        "source_instance_id": "FINST-001",
        "all_tasks": [
            {
                "task_group": "工艺开发",
                "task_name": "处方工艺确认",
                "planned_start": "2026-08-01",
                "planned_end": "2026-08-15",
                "owner": "张三",
                "note": "按计划推进",
            },
            {
                "task_group": "工艺开发",
                "task_name": "待补日期任务",
                "planned_start": None,
                "planned_end": None,
                "owner": "李四",
                "note": "NA",
            },
        ],
        "skipped_rows": [{"reason": "missing_schedule"}],
    }


class F7ExportTests(unittest.TestCase):
    def test_builds_a_template_shaped_workbook_and_keeps_unscheduled_rows(self):
        template = _template_path()
        data = build_f7_workbook(_project(), template)
        workbook = load_workbook(BytesIO(data), data_only=False)
        sheet = workbook.active

        self.assertEqual(sheet.title, "AC051")
        self.assertEqual(sheet.cell(2, 1).value, 1)
        self.assertEqual(sheet.cell(2, 2).value, "工艺开发")
        self.assertEqual(sheet.cell(3, 2).value, "处方工艺确认")
        self.assertEqual(sheet.cell(3, 5).value, 2026.08)
        self.assertEqual(sheet.cell(4, 2).value, "待补日期任务")
        self.assertIsNone(sheet.cell(4, 5).value)
        self.assertIn("B2:N2", {str(item) for item in sheet.merged_cells.ranges})
        self.assertIn("B3:D3", {str(item) for item in sheet.merged_cells.ranges})
        self.assertEqual(sheet.cell(3, 5).number_format, "0.00")

    def test_orders_export_sections_by_f7_subtable_order(self):
        project = {
            "project_name": "AC051",
            "source_instance_id": "FINST-001",
            "all_tasks": [
                {
                    "source_table_id": "table_excipient", "source_table_number": 4,
                    "source_row_number": 1, "task_group": "辅料", "task_name": "辅料研究",
                },
                {
                    "source_table_id": "table_research", "source_table_number": 1,
                    "source_row_number": 1, "task_group": "项目调研", "task_name": "调研任务",
                },
                {
                    "source_table_id": "table_start", "source_table_number": 2,
                    "source_row_number": 1, "task_group": "项目启动准备", "task_name": "启动任务",
                },
                {
                    "source_table_id": "table_material", "source_table_number": 3,
                    "source_row_number": 1, "task_group": "原料", "task_name": "原料研究",
                },
            ],
            "skipped_rows": [],
        }

        workbook = load_workbook(BytesIO(build_f7_workbook(project)), data_only=False)
        sheet = workbook.active

        self.assertEqual(
            [sheet.cell(row, 2).value for row in (2, 4, 6, 8)],
            ["项目调研", "项目启动准备", "原料", "辅料"],
        )

    def test_rejects_all_project_export(self):
        with self.assertRaisesRegex(ValueError, "all or multiple projects"):
            build_f7_workbook(_project("全部"))

    def test_rejects_multiple_project_codes(self):
        with self.assertRaisesRegex(ValueError, "all or multiple projects"):
            build_f7_workbook(_project("AC051,FC181"))

    def test_requires_one_exact_project_match(self):
        class FakeClient:
            def fetch_definition(self, _form_uuid):
                return {"result": []}

            def fetch_all(self, _form_uuid):
                return []

        with self.assertRaisesRegex(ValueError, "project not found"):
            fetch_f7_project_for_export(FakeClient(), "AC051")

    def test_export_returns_excel_bytes_for_one_project(self):
        class FakeClient:
            def fetch_definition(self, _form_uuid):
                return {"result": []}

            def fetch_all(self, _form_uuid):
                return []

        with self.assertRaisesRegex(ValueError, "project not found"):
            export_f7_project_xlsx(FakeClient(), "AC051")


if __name__ == "__main__":
    unittest.main()
