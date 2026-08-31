"""Tests for materializing editable F7 subtable rows into F8."""
import json
import unittest
from unittest.mock import MagicMock, patch

from gantt.f7_task_sync import (
    F8_FIELDS,
    F8_FORM_UUID,
    F8_INACTIVE_STATUS,
    F8_ACTIVE_STATUS,
    _mysql_sync_lock,
    deactivate_f7_instance,
    sync_all_current_f7_tasks,
    sync_f7_instance,
)
from gantt.f7 import F7_FORM_UUID, _FLAT_F7_FIELDS


def _schema():
    return [
        {"fieldId": "project_type", "componentName": "SelectField", "label": "项目类型"},
        {"fieldId": "project_name", "componentName": "SelectField", "label": "关联项目"},
        {"fieldId": "table_process", "componentName": "TableField", "label": "工艺开发"},
        {
            "fieldId": "process_task", "parentId": "table_process",
            "componentName": "TextField", "label": "工艺开发-研究内容",
        },
        {
            "fieldId": "process_start", "parentId": "table_process",
            "componentName": "DateField", "label": "工艺开发-预计开始时间",
        },
        {
            "fieldId": "process_end", "parentId": "table_process",
            "componentName": "DateField", "label": "工艺开发-原计划完成时间",
        },
        {
            "fieldId": "process_owner", "parentId": "table_process",
            "componentName": "EmployeeField", "label": "工艺开发-负责人",
        },
        {
            "fieldId": "process_note", "parentId": "table_process",
            "componentName": "TextField", "label": "工艺开发-备注",
        },
    ]


class FakeYidaClient:
    def __init__(self):
        self.f8_rows = [
            {
                "inst_id": "F8-001",
                "data": {
                    F8_FIELDS["task_key"]: "F7-001|table_process|1",
                    F8_FIELDS["work_content"]: "旧任务内容",
                    F8_FIELDS["status"]: F8_ACTIVE_STATUS,
                },
            },
            {
                "inst_id": "F8-STALE",
                "data": {
                    F8_FIELDS["task_key"]: "F7-001|table_process|9",
                    F8_FIELDS["status"]: F8_ACTIVE_STATUS,
                },
            },
        ]
        self.created = []
        self.updated = []

    def fetch_definition(self, form_uuid):
        self.assert_form_uuid = form_uuid
        return {"result": _schema()}

    def fetch_inst(self, form_uuid, inst_id):
        self.assert_instance = (form_uuid, inst_id)
        return {
            "formInstId": inst_id,
            "formData": {
                "project_type": "仿制药",
                "project_name": "PM-001",
                "table_process": [
                    {
                        "process_task": "处方工艺确认",
                        "process_start": "2026-08-01",
                        "process_end": "2026-08-15",
                        "process_owner": [],
                        "process_note": "按计划推进",
                    },
                    {
                        "process_task": "工艺参数复核",
                        "process_start": None,
                        "process_end": None,
                        "process_owner": [],
                        "process_note": "",
                    },
                ],
            },
        }

    def fetch_all(self, form_uuid):
        self.assert_f8_uuid = form_uuid
        if form_uuid != F8_FORM_UUID:
            return []
        return list(self.f8_rows)

    def put(self, form_uuid, inst_id, update_data):
        self.updated.append((form_uuid, inst_id, update_data))
        row = next(row for row in self.f8_rows if row["inst_id"] == inst_id)
        row["data"].update(update_data)
        return 200, "{}"

    def create(self, form_uuid, form_data):
        self.created.append((form_uuid, form_data))
        self.f8_rows.append({
            "inst_id": f"F8-CREATED-{len(self.created)}",
            "data": dict(form_data),
        })
        return 200, json.dumps({"result": self.f8_rows[-1]["inst_id"]})


def _flat_schema():
    """Minimal released F7 contract used by the bulk-backfill test."""
    return [
        {"fieldId": field_id, "componentName": "SelectField"}
        for field_id in _FLAT_F7_FIELDS.values()
    ]


class FlatBackfillClient:
    """In-memory current F7 and historical F8 state; never calls YiDa."""

    def __init__(self, *, fail_create=False):
        self.fail_create = fail_create
        self.created = []
        self.updated = []
        self.f7_rows = [
            {
                "inst_id": "F7-NEW-1",
                "data": {
                    _FLAT_F7_FIELDS["project_code"]: "AC051",
                    _FLAT_F7_FIELDS["milestone"]: "M1",
                    _FLAT_F7_FIELDS["formulation_first"]: "1.1",
                    _FLAT_F7_FIELDS["formulation_work"]: "项目调研",
                    _FLAT_F7_FIELDS["start"]: "2026-08-01",
                    _FLAT_F7_FIELDS["original_end"]: "2026-08-10",
                },
            },
            {
                "inst_id": "F7-NEW-2",
                "data": {
                    _FLAT_F7_FIELDS["project_code"]: "AC051",
                    _FLAT_F7_FIELDS["milestone"]: "M2",
                    _FLAT_F7_FIELDS["formulation_first"]: "2.1",
                    _FLAT_F7_FIELDS["formulation_work"]: "处方工艺开发",
                    _FLAT_F7_FIELDS["start"]: "2026-08-11",
                    _FLAT_F7_FIELDS["actual_end"]: "2026-08-20",
                },
            },
        ]
        self.f8_rows = [
            {
                "inst_id": "F8-CURRENT",
                "data": {
                    F8_FIELDS["task_key"]: "F7-NEW-1|M1|1",
                    F8_FIELDS["work_content"]: "旧任务内容",
                    F8_FIELDS["status"]: F8_ACTIVE_STATUS,
                },
            },
            {
                "inst_id": "F8-LEGACY",
                "data": {
                    F8_FIELDS["task_key"]: "F7-OLD-1|old-table|1",
                    F8_FIELDS["status"]: F8_ACTIVE_STATUS,
                },
            },
        ]

    def fetch_definition(self, form_uuid):
        self.assert_form_uuid = form_uuid
        if form_uuid == F7_FORM_UUID:
            return {"result": _flat_schema()}
        raise AssertionError(f"Unexpected definition read: {form_uuid}")

    def fetch_all(self, form_uuid):
        if form_uuid == F7_FORM_UUID:
            return list(self.f7_rows)
        if form_uuid == F8_FORM_UUID:
            return list(self.f8_rows)
        raise AssertionError(f"Unexpected list read: {form_uuid}")

    def put(self, form_uuid, inst_id, update_data):
        self.updated.append((form_uuid, inst_id, update_data))
        row = next(row for row in self.f8_rows if row["inst_id"] == inst_id)
        row["data"].update(update_data)
        return 200, "{}"

    def create(self, form_uuid, form_data):
        if self.fail_create:
            return 500, "create failed"
        self.created.append((form_uuid, form_data))
        self.f8_rows.append({
            "inst_id": f"F8-CREATED-{len(self.created)}",
            "data": dict(form_data),
        })
        return 200, json.dumps({"result": self.f8_rows[-1]["inst_id"]})


class F7TaskSyncTests(unittest.TestCase):
    @patch("gantt.f7_task_sync.engine.get_conn")
    def test_mysql_sync_lock_releases_after_success(self, get_conn):
        conn = MagicMock()
        get_conn.return_value = conn
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"acquired": 1}

        with _mysql_sync_lock():
            pass

        statements = [call.args[0] for call in cursor.execute.call_args_list]
        self.assertIn("SELECT GET_LOCK(%s, 0) AS acquired", statements)
        self.assertIn("SELECT RELEASE_LOCK(%s)", statements)
        conn.close.assert_called_once_with()

    @patch("gantt.f7_task_sync.engine.get_conn")
    def test_mysql_sync_lock_fails_fast_when_another_run_holds_it(self, get_conn):
        conn = MagicMock()
        get_conn.return_value = conn
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"acquired": 0}

        with self.assertRaisesRegex(RuntimeError, "already running"):
            with _mysql_sync_lock():
                pass

        statements = [call.args[0] for call in cursor.execute.call_args_list]
        self.assertIn("SELECT GET_LOCK(%s, 0) AS acquired", statements)
        self.assertNotIn("SELECT RELEASE_LOCK(%s)", statements)
        conn.close.assert_called_once_with()

    def test_updates_creates_and_invalidates_rows_from_one_current_f7_instance(self):
        client = FakeYidaClient()

        result = sync_f7_instance(client, "F7-001", now_ms=1770000000000)

        self.assertEqual(result, {
            "sourceInstanceId": "F7-001",
            "taskCount": 2,
            "created": 1,
            "updated": 1,
            "invalidated": 1,
        })
        self.assertEqual(client.assert_form_uuid, "FORM-06E99D8B4BC8495FA528F5001DCEC856SWP5")
        self.assertEqual(client.assert_f8_uuid, F8_FORM_UUID)
        self.assertEqual(
            client.f8_rows[0]["data"][F8_FIELDS["work_content"]],
            "工艺开发｜处方工艺确认",
        )
        self.assertEqual(
            client.f8_rows[1]["data"][F8_FIELDS["status"]], F8_INACTIVE_STATUS
        )
        self.assertEqual(client.f8_rows[1]["data"][F8_FIELDS["project_name"]], "")
        self.assertEqual(client.f8_rows[1]["data"][F8_FIELDS["work_content"]], "")
        self.assertEqual(
            client.created[0][1][F8_FIELDS["work_content"]],
            "工艺开发｜工艺参数复核",
        )

    def test_deleted_f7_instance_only_invalidates_its_materialized_rows(self):
        client = FakeYidaClient()

        result = deactivate_f7_instance(client, "F7-001", now_ms=1770000000000)

        self.assertEqual(result, {"sourceInstanceId": "F7-001", "invalidated": 2})
        self.assertTrue(all(
            row["data"][F8_FIELDS["status"]] == F8_INACTIVE_STATUS
            for row in client.f8_rows
        ))

    def test_bulk_backfill_upserts_new_f7_and_retires_legacy_f8_rows(self):
        client = FlatBackfillClient()

        result = sync_all_current_f7_tasks(client, now_ms=1770000000000)

        self.assertEqual(result, {
            "sourceFormUuid": F7_FORM_UUID,
            "sourceInstanceCount": 2,
            "taskCount": 2,
            "created": 1,
            "updated": 1,
            "unchanged": 0,
            "invalidated": 1,
        })
        current = next(row for row in client.f8_rows if row["inst_id"] == "F8-CURRENT")
        legacy = next(row for row in client.f8_rows if row["inst_id"] == "F8-LEGACY")
        self.assertEqual(current["data"][F8_FIELDS["project_name"]], "AC051")
        self.assertEqual(
            current["data"][F8_FIELDS["work_content"]],
            "M1｜1.1｜项目调研",
        )
        self.assertNotIn("textField_mt6znzzp", current["data"])
        self.assertNotIn(F8_FIELDS["project_type"], current["data"])
        self.assertEqual(legacy["data"][F8_FIELDS["status"]], F8_INACTIVE_STATUS)
        self.assertEqual(legacy["data"][F8_FIELDS["project_name"]], "")
        self.assertEqual(legacy["data"][F8_FIELDS["work_content"]], "")

        second = sync_all_current_f7_tasks(client, now_ms=1770000000000)
        self.assertEqual(second["created"], 0)
        self.assertEqual(second["updated"], 0)
        self.assertEqual(second["unchanged"], 2)
        self.assertEqual(second["invalidated"], 0)

    def test_bulk_backfill_does_not_retire_legacy_rows_when_upsert_fails(self):
        client = FlatBackfillClient(fail_create=True)

        with self.assertRaisesRegex(Exception, "F8 create failed"):
            sync_all_current_f7_tasks(client, now_ms=1770000000000)

        legacy = next(row for row in client.f8_rows if row["inst_id"] == "F8-LEGACY")
        self.assertEqual(legacy["data"][F8_FIELDS["status"]], F8_ACTIVE_STATUS)


if __name__ == "__main__":
    unittest.main()
