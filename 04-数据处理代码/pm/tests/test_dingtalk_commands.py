"""Tests for the narrow DingTalk command surface."""
import unittest

from dingtalk.commands import F7ExportCommand, parse_f7_export_command


class DingTalkCommandTests(unittest.TestCase):
    def test_parses_one_project_code(self):
        self.assertEqual(parse_f7_export_command("导出F7 AC051"), F7ExportCommand("AC051"))
        self.assertEqual(parse_f7_export_command("F7导出 AC051"), F7ExportCommand("AC051"))

    def test_non_command_is_ignored(self):
        self.assertIsNone(parse_f7_export_command("你好"))
        self.assertIsNone(parse_f7_export_command("导出报告"))

    def test_missing_or_all_projects_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "one project"):
            parse_f7_export_command("导出F7")
        for text in ("导出F7 全部", "导出F7 所有", "导出F7 *"):
            with self.assertRaisesRegex(ValueError, "all projects"):
                parse_f7_export_command(text)

    def test_multiple_project_codes_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "one project"):
            parse_f7_export_command("导出F7 AC051 FC181")
