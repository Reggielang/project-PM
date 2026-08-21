import unittest

import pandas as pd

from db.columns import DB_COLUMN_MAP, rename_for_db


class DatabaseColumnTests(unittest.TestCase):
    def test_derived_table_columns_are_ascii_english(self):
        frame = pd.DataFrame({"项目阶段": ["研发中"], "项目数": [1]})

        renamed = rename_for_db("v1_stage_dist", frame)

        self.assertEqual(list(renamed.columns), ["project_stage", "project_count"])
        self.assertTrue(all(column.isascii() for column in renamed.columns))

    def test_every_table_has_unique_ascii_database_columns(self):
        for table, mapping in DB_COLUMN_MAP.items():
            with self.subTest(table=table):
                columns = list(mapping.values())
                self.assertEqual(len(columns), len(set(columns)))
                self.assertTrue(all(column.isascii() for column in columns))


if __name__ == "__main__":
    unittest.main()
