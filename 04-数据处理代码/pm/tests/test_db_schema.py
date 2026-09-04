"""Regression coverage for MySQL schema statement parsing."""
import unittest
from pathlib import Path

from db.engine.core import _schema_statements


class SchemaStatementTests(unittest.TestCase):
    def test_full_line_comment_with_semicolon_does_not_become_a_sql_statement(self):
        schema = """
        -- A descriptive note; this text is not SQL.
        CREATE TABLE `first_table` (`id` INT);
        -- Another note.
        CREATE TABLE `second_table` (`id` INT);
        """

        statements = _schema_statements(schema)

        self.assertEqual(
            statements,
            [
                "CREATE TABLE `first_table` (`id` INT)",
                "CREATE TABLE `second_table` (`id` INT)",
            ],
        )

    def test_issue_snapshot_declares_the_f8_priority_column(self):
        schema_path = Path(__file__).resolve().parents[1] / "db" / "schema.sql"
        schema = schema_path.read_text(encoding="utf-8")

        self.assertIn("`priority_order` DECIMAL(12,4) NULL", schema)

    def test_ai_chat_audit_keeps_snapshot_identity_and_not_full_fact_package(self):
        schema_path = Path(__file__).resolve().parents[1] / "db" / "schema.sql"
        schema = schema_path.read_text(encoding="utf-8")

        start = schema.index("CREATE TABLE IF NOT EXISTS `ai_chat_runs`")
        definition = schema[start:schema.index(") ENGINE=InnoDB", start)]
        for column in ("`chat_id`", "`sync_id`", "`question`", "`scope_json`", "`status`", "`answer_markdown`"):
            self.assertIn(column, definition)
        self.assertNotIn("fact_package", definition)


if __name__ == "__main__":
    unittest.main()
