"""Tests for the narrow DingTalk command surface."""
import unittest

from dingtalk.commands import (
    F7ExportCommand,
    GanttExportCommand,
    is_f7_export_attempt,
    is_gantt_export_attempt,
    parse_f7_export_command,
    parse_gantt_export_command,
)


class DingTalkCommandTests(unittest.TestCase):
    def test_parses_one_project_code(self):
        self.assertEqual(parse_f7_export_command("导出F7 AC051"), F7ExportCommand("AC051"))
        self.assertEqual(parse_f7_export_command("F7导出 AC051"), F7ExportCommand("AC051"))

    def test_non_command_is_ignored(self):
        self.assertIsNone(parse_f7_export_command("你好"))
        self.assertIsNone(parse_f7_export_command("导出报告"))

    def test_marks_malformed_f7_export_text_as_an_export_attempt(self):
        self.assertTrue(is_f7_export_attempt("导出 F7 AC051"))
        self.assertTrue(is_f7_export_attempt("F7 导出 AC051"))
        self.assertFalse(is_f7_export_attempt("导出报告"))

    def test_missing_or_all_projects_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "one project"):
            parse_f7_export_command("导出F7")
        for text in ("导出F7 全部", "导出F7 所有", "导出F7 *"):
            with self.assertRaisesRegex(ValueError, "all projects"):
                parse_f7_export_command(text)

    def test_multiple_project_codes_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "one project"):
            parse_f7_export_command("导出F7 AC051 FC181")

    def test_parses_one_gantt_project_code(self):
        self.assertEqual(parse_gantt_export_command("导出甘特图 PA280-A"), GanttExportCommand("PA280-A"))
        self.assertEqual(parse_gantt_export_command("甘特图导出 PA280-A"), GanttExportCommand("PA280-A"))

    def test_gantt_and_f7_commands_do_not_intercept_each_other(self):
        self.assertIsNone(parse_gantt_export_command("导出F7 AC051"))
        self.assertIsNone(parse_f7_export_command("导出甘特图 PA280-A"))
        self.assertFalse(is_gantt_export_attempt("导出F7 AC051"))
        self.assertFalse(is_f7_export_attempt("导出甘特图 PA280-A"))

    def test_marks_malformed_gantt_export_text_as_an_export_attempt(self):
        self.assertTrue(is_gantt_export_attempt("导出 甘特图 PA280-A"))
        self.assertFalse(is_gantt_export_attempt("导出报告"))

    def test_gantt_missing_or_all_projects_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "one project"):
            parse_gantt_export_command("导出甘特图")
        for text in ("导出甘特图 全部", "导出甘特图 所有", "导出甘特图 *"):
            with self.assertRaisesRegex(ValueError, "all projects"):
                parse_gantt_export_command(text)

    def test_multiple_gantt_project_codes_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "one project"):
            parse_gantt_export_command("导出甘特图 PA280-A AC051")
