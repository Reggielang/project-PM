"""Persistence invariants for pipeline snapshots."""
import unittest
from unittest.mock import patch

from db import engine


class _Cursor:
    def __init__(self):
        self.calls = []
        self.rowcount = 1
        self.fetchall_value = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, sql, values=None):
        self.calls.append(("execute", sql, values))
        self.rowcount = 1

    def executemany(self, sql, values):
        self.calls.append(("executemany", sql, values))
        self.rowcount = len(values)

    def fetchall(self):
        return self.fetchall_value


class _Connection:
    def __init__(self):
        self.cursor_value = _Cursor()
        self.began = self.committed = self.rolled_back = self.closed = False

    def begin(self):
        self.began = True

    def cursor(self):
        return self.cursor_value

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


class PipelineSnapshotPersistenceTests(unittest.TestCase):
    @patch("db.engine.core.get_conn")
    def test_snapshot_is_published_only_after_project_and_milestone_inserts(self, get_conn):
        conn = _Connection()
        get_conn.return_value = conn
        project = {column: None for column in engine.PIPELINE_PROJECT_COLUMNS}
        project.update({
            "sync_id": "sync-001",
            "project_code": "FORM-001",
            "project_name": "制剂项目",
            "project_type": "普通制剂",
            "project_status": "注册审评",
            "status_source": "F1.项目阶段",
            "health": "GREEN",
            "health_reason": "成本执行正常",
        })
        milestones = []
        for index in range(7):
            row = {column: None for column in engine.PIPELINE_MILESTONE_COLUMNS}
            row.update({
                "sync_id": "sync-001", "project_code": "FORM-001",
                "milestone_code": f"m{index}", "milestone_name": f"节点{index}",
                "is_completed": 0, "is_current": int(index == 0),
            })
            milestones.append(row)

        engine.save_pipeline_snapshot(
            sync_id="sync-001",
            source_rows={"F1": 1, "F2": 0, "F3": 1, "F5": 0},
            projects=[project], milestones=milestones, quality={"api_stage_missing_count": 0},
        )

        self.assertTrue(conn.began)
        self.assertTrue(conn.committed)
        self.assertFalse(conn.rolled_back)
        self.assertTrue(conn.closed)
        statements = [call[1] for call in conn.cursor_value.calls]
        self.assertIn("INSERT INTO `pipeline_sync_runs`", statements[0])
        self.assertIn("INSERT INTO `pipeline_project_snapshots`", statements[1])
        self.assertIn("INSERT INTO `pipeline_milestone_snapshots`", statements[2])
        self.assertIn("SET `status`='PUBLISHED'", statements[3])

    @patch("db.engine.core.get_conn")
    def test_person_rows_are_bound_to_the_snapshot_sync_id(self, get_conn):
        conn = _Connection()
        get_conn.return_value = conn
        project = {column: None for column in engine.PIPELINE_PROJECT_COLUMNS}
        project.update({
            "sync_id": "sync-002",
            "project_code": "FORM-002",
            "project_name": "制剂项目",
            "project_type": "普通制剂",
            "project_status": "注册审评",
            "status_source": "F1.项目阶段",
            "health": "GREEN",
            "health_reason": "成本执行正常",
        })
        milestones = []
        for index in range(7):
            row = {column: None for column in engine.PIPELINE_MILESTONE_COLUMNS}
            row.update({
                "sync_id": "sync-002", "project_code": "FORM-002",
                "milestone_code": f"m{index}", "milestone_name": f"节点{index}",
                "is_completed": 0, "is_current": int(index == 0),
            })
            milestones.append(row)

        engine.save_pipeline_snapshot(
            sync_id="sync-002",
            source_rows={"F1": 1, "F2": 0, "F3": 0, "F5": 0},
            projects=[project],
            milestones=milestones,
            quality={},
            persons=[{
                "user_id": "user-1", "user_name": "成员甲",
                "department_name": "化学研究一室", "lookup_status": "OK",
            }],
        )

        person_insert = conn.cursor_value.calls[3]
        self.assertIn("pipeline_person_snapshots", person_insert[1])
        self.assertEqual(person_insert[2][0][0], "sync-002")

    @patch("db.engine.core.get_conn")
    def test_raw_rows_are_inserted_before_normalized_snapshot_rows(self, get_conn):
        conn = _Connection()
        get_conn.return_value = conn
        project = {column: None for column in engine.PIPELINE_PROJECT_COLUMNS}
        project.update({
            "sync_id": "sync-raw", "project_code": "FORM-RAW",
            "project_name": "项目", "project_type": "制剂",
            "project_status": "研发", "status_source": "F1",
            "health": "GREEN", "health_reason": "正常",
        })
        milestones = []
        for index in range(7):
            row = {column: None for column in engine.PIPELINE_MILESTONE_COLUMNS}
            row.update({
                "sync_id": "sync-raw", "project_code": "FORM-RAW",
                "milestone_code": f"m{index}", "milestone_name": f"节点{index}",
            })
            milestones.append(row)
        raw = {column: None for column in engine.YIDA_RAW_COLUMNS}
        raw.update({
            "form_key": "F1", "form_uuid": "FORM-F1",
            "source_instance_id": "f1-raw", "fetched_at": "2026-09-02 10:00:00",
            "raw_hash": "b" * 64, "raw_json": '{"data":{}}',
        })

        engine.save_pipeline_snapshot(
            sync_id="sync-raw", source_rows={"F1": 1}, projects=[project],
            milestones=milestones, quality={}, raw_rows=[raw],
        )

        statements = [call[1] for call in conn.cursor_value.calls]
        self.assertIn("yida_raw_snapshots", statements[1])
        self.assertIn("pipeline_project_snapshots", statements[2])
        self.assertIn("pipeline_milestone_snapshots", statements[3])

    @patch("db.engine.core.get_conn")
    def test_upsert_person_directory_is_keyed_by_userid(self, get_conn):
        conn = _Connection()
        get_conn.return_value = conn

        count = engine.upsert_person_directory([{
            "user_id": "user-1",
            "user_name": "成员甲",
            "department_name": "化学研究一室",
            "department_path": "药物研究院-化学研究一室",
            "lookup_status": "OK",
        }])

        self.assertEqual(count, 1)
        statement = conn.cursor_value.calls[0]
        self.assertIn("dingtalk_person_directory", statement[1])
        self.assertEqual(statement[2][0][0], "user-1")
        self.assertIn("ON DUPLICATE KEY UPDATE", statement[1])
        self.assertIn("NO_LAB_DEPARTMENT", statement[1])

    @patch("db.engine.core.get_conn")
    def test_empty_project_snapshot_is_rejected_before_opening_a_connection(self, get_conn):
        with self.assertRaisesRegex(ValueError, "at least one project"):
            engine.save_pipeline_snapshot(
                sync_id="sync-001", source_rows={}, projects=[], milestones=[], quality={},
            )
        get_conn.assert_not_called()

    @patch("db.engine.core.get_conn")
    def test_raw_archive_count_mismatch_is_rejected_before_opening_connection(self, get_conn):
        with self.assertRaisesRegex(ValueError, "row count mismatch"):
            engine.save_pipeline_snapshot(
                sync_id="sync-003", source_rows={"F1": 1}, projects=[{"x": 1}],
                milestones=[{}] * 7, quality={}, raw_rows=[],
            )
        get_conn.assert_not_called()

    @patch("db.engine.core.get_conn")
    def test_raw_archive_can_be_read_by_sync_and_form(self, get_conn):
        conn = _Connection()
        conn.cursor_value.fetchall_value = [{"sync_id": "sync-004", "form_key": "F3"}]
        get_conn.return_value = conn

        rows = engine.fetch_yida_raw_snapshots("sync-004", "F3")

        self.assertEqual(rows, [{"sync_id": "sync-004", "form_key": "F3"}])
        self.assertIn("WHERE `sync_id`=%s AND `form_key`=%s", conn.cursor_value.calls[0][1])
        self.assertEqual(conn.cursor_value.calls[0][2], ["sync-004", "F3"])


if __name__ == "__main__":
    unittest.main()
