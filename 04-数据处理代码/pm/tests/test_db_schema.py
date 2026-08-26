"""Regression coverage for MySQL schema statement parsing."""
import unittest

from db.engine import _schema_statements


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


if __name__ == "__main__":
    unittest.main()
