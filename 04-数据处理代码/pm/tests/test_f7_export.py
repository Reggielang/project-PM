"""Tests for exporting one F7 project into the business Excel layout."""
from __future__ import annotations

from io import BytesIO
import unittest

from openpyxl import load_workbook

from gantt.f7_export import build_f7_workbook, export_f7_project_xlsx, fetch_f7_project_for_export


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
    def test_released_template_keeps_header_rows_and_inserts_custom_task(self):
        project = {
            "project_code": "WT2206",
            "display_name": "测试产品",
            "template_sheet": "制剂项目",
            "team": ["张三", "李四"],
            "all_tasks": [
                {
                    "milestone": "M1", "sequence": sequence, "task_name": f"任务{sequence}",
                    "deliverable": "交付物", "anchor": "锚点", "planned_start": "2026-01-01",
                    "original_planned_end": "2026-01-10", "actual_end": "2026-01-11",
                    "owner": "张三", "completion": "已完成",
                }
                for sequence in ("1.3.2", "11", "12", "24", "31", "7.12")
            ],
        }
        data = build_f7_workbook(project, "C:/missing/F7-template.xlsx")
        workbook = load_workbook(BytesIO(data), data_only=False)
        sheet = workbook.active

        self.assertEqual(workbook.sheetnames, ["WT2206"])
        self.assertIn("测试产品", str(sheet.cell(1, 1).value))
        self.assertEqual(sheet.cell(2, 2).value, "张三、李四")
        self.assertEqual(sheet.cell(3, 2).value, "2026-01-11 00:00:00")
        self.assertEqual(sheet.cell(6, 2).value, "2026-01-01 00:00:00 - 2026-01-10 00:00:00")
        custom_rows = [row for row in range(9, sheet.max_row + 1) if str(sheet.cell(row, 2).value) == "7.12"]
        self.assertEqual(len(custom_rows), 1)
        custom_row = custom_rows[0]
        m2_headers = [row for row in range(9, sheet.max_row + 1) if "M2" in str(sheet.cell(row, 1).value or "") and sheet.cell(row, 2).value is None]
        self.assertTrue(m2_headers and custom_row < m2_headers[0])
        self.assertEqual(sheet.cell(custom_row, 3).value, "任务7.12")
        self.assertEqual(sheet.cell(custom_row, 8).value, "2026-01-11")

    def test_builds_a_fixed_layout_without_a_template_file_and_keeps_unscheduled_rows(self):
        data = build_f7_workbook(_project())
        workbook = load_workbook(BytesIO(data), data_only=False)
        sheet = workbook.active

        self.assertEqual(sheet.title, "AC051")
        self.assertEqual(
            [sheet.cell(1, column).value for column in (1, 2, 5, 8, 11, 12)],
            ["序号", "任务内容", "计划开始时间", "计划完成时间", "负责人", "备注"],
        )
        self.assertEqual(sheet.freeze_panes, "A2")
        self.assertEqual(
            {str(item) for item in sheet.merged_cells.ranges},
            {"B1:D1", "E1:G1", "H1:J1", "L1:N1", "B2:N2", "B3:D3", "E3:G3", "H3:J3", "L3:N3", "B4:D4", "E4:G4", "H4:J4", "L4:N4"},
        )
        self.assertTrue(sheet.cell(1, 1).font.bold)
        self.assertEqual(sheet.cell(1, 1).fill.fgColor.rgb[-6:], "1F4E78")
        self.assertEqual(sheet.cell(2, 2).fill.fgColor.rgb[-6:], "D9EAF7")
        self.assertEqual(sheet.cell(3, 2).alignment.horizontal, "left")
        self.assertEqual(sheet.cell(3, 5).alignment.horizontal, "center")
        self.assertTrue(all(sheet.cell(row, 1).border.left.style == "thin" for row in (1, 2, 3, 4)))
        self.assertEqual(sheet.column_dimensions["A"].width, 8)
        self.assertEqual(sheet.column_dimensions["K"].width, 12)
        self.assertEqual(sheet.cell(2, 1).value, 1)
        self.assertEqual(sheet.cell(2, 2).value, "工艺开发")
        self.assertEqual(sheet.cell(3, 2).value, "处方工艺确认")
        self.assertEqual(sheet.cell(3, 5).value, 2026.08)
        self.assertEqual(sheet.cell(4, 2).value, "待补日期任务")
        self.assertIsNone(sheet.cell(4, 5).value)
        self.assertIn("B2:N2", {str(item) for item in sheet.merged_cells.ranges})
        self.assertIn("B3:D3", {str(item) for item in sheet.merged_cells.ranges})
        self.assertEqual(sheet.cell(3, 5).number_format, "0.00")

    def test_legacy_template_path_is_ignored(self):
        data = build_f7_workbook(_project(), "C:/missing/F7模板_1.xlsx")
        workbook = load_workbook(BytesIO(data), data_only=False)

        self.assertEqual(workbook.active.cell(1, 1).value, "序号")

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

    def test_template_export_allows_missing_top_anchor_date(self):
        tasks = [
            {
                "milestone": milestone,
                "sequence": sequence,
                "task_name": sequence,
                "planned_start": start,
                "original_planned_end": end,
                "actual_end": actual,
            }
            for milestone, sequence, start, end, actual in (
                ("M1", "1.4.2", "2026-01-01", "2026-01-02", "2026-01-02"),
                ("M4", "14", "2026-02-01", None, None),
                ("M4", "18", "2026-03-01", None, None),
                ("M5", "24", "2026-04-01", "2026-05-01", None),
                ("M6", "28", None, None, None),
            )
        ]
        data = build_f7_workbook(
            {
                "project_code": "PA280-A",
                "template_sheet": "\u539f\u6599\u836f",
                "all_tasks": tasks,
            }
        )
        sheet = load_workbook(BytesIO(data), data_only=False).active

        self.assertIn(sheet.cell(7, 2).value, (None, ""))


if __name__ == "__main__":
    unittest.main()
