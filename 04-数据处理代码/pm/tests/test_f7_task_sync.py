"""Tests for materializing editable F7 subtable rows into F8."""
import json
import unittest

from gantt.f7_task_sync import (
    F8_FIELDS,
    F8_FORM_UUID,
    F8_INACTIVE_STATUS,
    F8_ACTIVE_STATUS,
    deactivate_f7_instance,
    sync_f7_instance,
)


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
                    F8_FIELDS["task_progress"]: "旧节点",
                    F8_FIELDS["research_content"]: "旧内容",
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


class F7TaskSyncTests(unittest.TestCase):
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
        self.assertEqual(client.f8_rows[0]["data"][F8_FIELDS["task_progress"]], "工艺开发")
        self.assertEqual(client.f8_rows[0]["data"][F8_FIELDS["research_content"]], "处方工艺确认")
        self.assertEqual(
            client.f8_rows[1]["data"][F8_FIELDS["status"]], F8_INACTIVE_STATUS
        )
        self.assertEqual(client.created[0][1][F8_FIELDS["research_content"]], "工艺参数复核")

    def test_deleted_f7_instance_only_invalidates_its_materialized_rows(self):
        client = FakeYidaClient()

        result = deactivate_f7_instance(client, "F7-001", now_ms=1770000000000)

        self.assertEqual(result, {"sourceInstanceId": "F7-001", "invalidated": 2})
        self.assertTrue(all(
            row["data"][F8_FIELDS["status"]] == F8_INACTIVE_STATUS
            for row in client.f8_rows
        ))


if __name__ == "__main__":
    unittest.main()
