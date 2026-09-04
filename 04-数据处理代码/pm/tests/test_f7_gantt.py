"""Tests for normalizing the current F7 task-progress form into Gantt tasks."""
import json
import unittest
from unittest.mock import patch

from gantt.f7 import _schema_contract, fetch_f7_gantt_tasks, normalize_f7_form_data, normalize_f7_instance
from yida.client import YidaClient


def _field(field_id, component, value):
    return {
        "fieldId": field_id,
        "componentName": component,
        "fieldData": {"value": value},
    }


def _schema():
    return [
        {"fieldId": "form", "componentName": "FormContainer"},
        {"fieldId": "project_type", "parentId": "form", "componentName": "SelectField", "label": "项目类型"},
        {"fieldId": "project_name", "parentId": "form", "componentName": "SelectField", "label": "关联项目"},
        {"fieldId": "table_stability", "parentId": "form", "componentName": "TableField", "label": "稳定性研究"},
        {"fieldId": "stability_task", "parentId": "table_stability", "componentName": "TextField", "label": "稳定性研究-研究内容"},
        {"fieldId": "stability_start", "parentId": "table_stability", "componentName": "DateField", "label": "稳定性研究-预计开始时间"},
        {"fieldId": "stability_end", "parentId": "table_stability", "componentName": "DateField", "label": "稳定性研究-原计划完成时间"},
        {"fieldId": "stability_owner", "parentId": "table_stability", "componentName": "EmployeeField", "label": "稳定性研究-负责人"},
        {"fieldId": "stability_note", "parentId": "table_stability", "componentName": "TextField", "label": "稳定性研究-备注"},
        {"fieldId": "table_process", "parentId": "form", "componentName": "TableField", "label": "工艺开发"},
        {"fieldId": "process_task", "parentId": "table_process", "componentName": "TextField", "label": "工艺开发-研究内容"},
        {"fieldId": "process_start", "parentId": "table_process", "componentName": "DateField", "label": "工艺开发-预计开始时间"},
        {"fieldId": "process_end", "parentId": "table_process", "componentName": "DateField", "label": "工艺开发-原计划完成时间"},
        {"fieldId": "process_owner", "parentId": "table_process", "componentName": "EmployeeField", "label": "工艺开发-负责人"},
        {"fieldId": "process_note", "parentId": "table_process", "componentName": "TextField", "label": "工艺开发-备注"},
    ]


def _instance():
    return {
        "formInstanceId": "F7-001",
        "version": 3,
        "createdTimeGMT": "2026-08-21T00:00Z",
        "modifiedTimeGMT": "2026-08-21T01:00Z",
        "instanceValue": json.dumps([
            _field("project_type", "SelectField", "仿制药"),
            _field("project_name", "SelectField", "PM-001"),
            _field("table_process", "TableField", [[
                _field("process_task", "TextField", "处方工艺确认"),
                _field("process_start", "DateField", "2026-08-01"),
                _field("process_end", "DateField", "2026-08-15"),
                _field("process_owner", "EmployeeField", [{"name": "张三"}]),
                _field("process_note", "TextField", "按计划推进"),
            ]]),
            _field("table_stability", "TableField", [[
                _field("stability_task", "TextField", "加速稳定性考察"),
                _field("stability_start", "DateField", "2026-08-05"),
                _field("stability_end", "DateField", "2026-09-05"),
                _field("stability_owner", "EmployeeField", [{"name": "李四"}]),
                _field("stability_note", "TextField", ""),
            ]]),
        ], ensure_ascii=False),
    }


class F7GanttTests(unittest.TestCase):
    def test_f7_visual_order_anchors_handle_both_definition_directions(self):
        visual_order = [
            {"fieldId": "table_research", "componentName": "TableField", "label": "项目调研"},
            {"fieldId": "table_submission", "componentName": "TableField", "label": "申报资料撰写"},
        ]

        visual_contract = _schema_contract(visual_order)
        reversed_contract = _schema_contract(list(reversed(visual_order)))

        self.assertEqual(visual_contract[3], {"table_research": 1, "table_submission": 2})
        self.assertEqual(reversed_contract[3], {"table_research": 1, "table_submission": 2})

    def test_preserves_yida_subtable_row_id_when_present(self):
        instance = _instance()
        fields = json.loads(instance["instanceValue"])
        fields[2]["fieldData"]["value"][0][0]["rowId"] = "ROW-PROCESS-1"
        instance["instanceValue"] = json.dumps(fields, ensure_ascii=False)

        result = normalize_f7_instance(_schema(), instance)

        self.assertEqual(result["tasks"][0]["source_row_id"], "ROW-PROCESS-1")

    def test_normalizes_current_form_data_response_with_multiple_subtables(self):
        form_data = {
            "project_type": "仿制药",
            "project_name": "PM-001",
            "table_process": [{
                "process_task": "处方工艺确认",
                "process_start": "2026-08-01",
                "process_end": "2026-08-15",
                "process_owner": [{"name": "张三"}],
                "process_note": "按计划推进",
            }],
            "table_stability": [{
                "stability_task": "加速稳定性考察",
                "stability_start": "2026-08-05",
                "stability_end": "2026-09-05",
                "stability_owner": [{"name": "李四"}],
                "stability_note": "",
            }],
        }

        result = normalize_f7_form_data(_schema(), form_data, "F7-001")

        self.assertEqual(result["project_name"], "PM-001")
        self.assertEqual(len(result["tasks"]), 2)
        self.assertEqual(result["tasks"][0]["source_table_id"], "table_process")
        self.assertEqual(result["tasks"][1]["task_name"], "加速稳定性考察")

    def test_normalizes_different_subtables_with_the_same_field_contract(self):
        result = normalize_f7_instance(_schema(), _instance())

        self.assertEqual(result["project_type"], "仿制药")
        self.assertEqual(result["project_name"], "PM-001")
        self.assertEqual(result["source_instance_id"], "F7-001")
        self.assertEqual(result["skipped_rows"], [])
        self.assertEqual(result["tasks"], [
            {
                "project_type": "仿制药",
                "project_name": "PM-001",
                "task_group": "工艺开发",
                "task_name": "处方工艺确认",
                "planned_start": "2026-08-01",
                "planned_end": "2026-08-15",
                "owner": "张三",
                "note": "按计划推进",
                "source_instance_id": "F7-001",
                "source_table_id": "table_process",
                "source_table_number": 1,
                "source_row_number": 1,
            },
            {
                "project_type": "仿制药",
                "project_name": "PM-001",
                "task_group": "稳定性研究",
                "task_name": "加速稳定性考察",
                "planned_start": "2026-08-05",
                "planned_end": "2026-09-05",
                "owner": "李四",
                "note": None,
                "source_instance_id": "F7-001",
                "source_table_id": "table_stability",
                "source_table_number": 2,
                "source_row_number": 1,
            },
        ])

    def test_orders_tasks_by_f7_subtable_definition_not_dates_or_response_order(self):
        instance = _instance()
        fields = json.loads(instance["instanceValue"])
        fields[2]["fieldData"]["value"][0][1]["fieldData"]["value"] = "2026-08-10"
        fields[2]["fieldData"]["value"][0][2]["fieldData"]["value"] = "2026-08-20"
        fields[3]["fieldData"]["value"][0][1]["fieldData"]["value"] = "2026-08-01"
        fields[3]["fieldData"]["value"][0][2]["fieldData"]["value"] = "2026-08-05"
        instance["instanceValue"] = json.dumps(
            [fields[0], fields[1], fields[3], fields[2]], ensure_ascii=False
        )

        result = normalize_f7_instance(_schema(), instance)

        self.assertEqual(
            [task["source_table_id"] for task in result["tasks"]],
            ["table_process", "table_stability"],
        )
        self.assertEqual(
            [task["source_table_number"] for task in result["tasks"]], [1, 2]
        )

    def test_keeps_invalid_rows_in_diagnostics_instead_of_silently_dropping_them(self):
        instance = _instance()
        fields = json.loads(instance["instanceValue"])
        fields[2]["fieldData"]["value"].append([
            _field("process_task", "TextField", "缺少计划完成日期"),
            _field("process_start", "DateField", "2026-08-20"),
            _field("process_end", "DateField", None),
        ])
        fields[3]["fieldData"]["value"].append([
            _field("stability_task", "TextField", "日期倒置"),
            _field("stability_start", "DateField", "2026-09-10"),
            _field("stability_end", "DateField", "2026-09-01"),
        ])
        instance["instanceValue"] = json.dumps(fields, ensure_ascii=False)

        result = normalize_f7_instance(_schema(), instance)

        self.assertEqual(len(result["tasks"]), 2)
        self.assertEqual(result["skipped_rows"], [
            {"task_group": "工艺开发", "source_row_number": 2, "reason": "missing_schedule"},
            {"task_group": "稳定性研究", "source_row_number": 2, "reason": "end_before_start"},
        ])

    @patch.object(YidaClient, "search_page")
    def test_yida_fetch_all_preserves_raw_instance_value_for_f7_processing(self, search_page):
        search_page.side_effect = [{
            "data": [{
                "formInstanceId": "F7-001",
                "formData": {},
                "instanceValue": "[]",
                "version": 3,
                "createTimeGMT": "2026-08-21T00:00Z",
                "modifiedTimeGMT": "2026-08-21T01:00Z",
            }],
        }]
        client = YidaClient("key", "secret", "app", "system", "user")

        records = client.fetch_all("F7", page_size=100)

        self.assertEqual(records, [{
            "inst_id": "F7-001",
            "data": {},
            "instance_value": "[]",
            "version": 3,
            "create_time": "2026-08-21T00:00Z",
            "modified_time": "2026-08-21T01:00Z",
        }])

    def test_fetches_all_f7_instances_as_one_gantt_dataset(self):
        class FakeClient:
            def fetch_definition(self, form_uuid):
                self.form_uuid = form_uuid
                return {"result": _schema()}

            def fetch_all(self, form_uuid):
                self.form_uuid = form_uuid
                instance = _instance()
                return [{
                    "inst_id": instance["formInstanceId"],
                    "instance_value": instance["instanceValue"],
                    "version": instance["version"],
                    "create_time": instance["createdTimeGMT"],
                    "modified_time": instance["modifiedTimeGMT"],
                    "data": {},
                }]

        result = fetch_f7_gantt_tasks(FakeClient())

        self.assertEqual(len(result["tasks"]), 2)
        self.assertEqual(result["skipped_rows"], [])
        self.assertEqual(result["tasks"][0]["project_name"], "PM-001")

    def test_orders_flat_milestones_with_appended_titles_by_code(self):
        """Milestone options may append a node title after the code; keep numeric order."""
        class FakeClient:
            def fetch_definition(self, form_uuid):
                return {"result": [
                    {"fieldId": "selectField_mt2lm5uo", "componentName": "SelectField"},
                ]}

            def fetch_all(self, form_uuid):
                def row(milestone, start):
                    return {
                        "inst_id": f"F7-{milestone}",
                        "instance_value": [
                            {"fieldId": "selectField_mt2lm5uo", "fieldData": {"value": "PA280-A"}},
                            {"fieldId": "selectField_mtcrac0h", "fieldData": {"value": milestone}},
                            {"fieldId": "textField_mtcrac0j", "fieldData": {"value": "1.1"}},
                            {"fieldId": "selectField_mtcrac0m", "fieldData": {"value": "处方筛选"}},
                            {"fieldId": "dateField_mtgjy18x", "fieldData": {"value": start}},
                            {"fieldId": "dateField_mtgjy18y", "fieldData": {"value": "2026-03-01"}},
                        ],
                    }
                return [
                    row("M10-临床研究", "2026-02-01"),
                    row("M2-制剂工艺开发", "2026-01-05"),
                    row("M1-原料药药学研究", "2025-11-03"),
                ]

        result = fetch_f7_gantt_tasks(FakeClient())

        self.assertEqual(
            [task["task_group"] for task in result["tasks"]],
            ["M1 - 工艺路线", "M2 - 非临床研究", "M10-临床研究"],
        )

    def test_fetch_keeps_f7_subtable_order_when_dates_are_out_of_order(self):
        class FakeClient:
            def fetch_definition(self, form_uuid):
                return {"result": _schema()}

            def fetch_all(self, form_uuid):
                instance = _instance()
                fields = json.loads(instance["instanceValue"])
                fields[2]["fieldData"]["value"][0][1]["fieldData"]["value"] = "2026-08-10"
                fields[2]["fieldData"]["value"][0][2]["fieldData"]["value"] = "2026-08-20"
                fields[3]["fieldData"]["value"][0][1]["fieldData"]["value"] = "2026-08-01"
                fields[3]["fieldData"]["value"][0][2]["fieldData"]["value"] = "2026-08-05"
                return [{
                    "inst_id": instance["formInstanceId"],
                    "instance_value": json.dumps(fields, ensure_ascii=False),
                    "version": instance["version"],
                    "create_time": instance["createdTimeGMT"],
                    "modified_time": instance["modifiedTimeGMT"],
                    "data": {},
                }]

        result = fetch_f7_gantt_tasks(FakeClient())

        self.assertEqual(
            [task["source_table_id"] for task in result["tasks"]],
            ["table_process", "table_stability"],
        )

    def test_keeps_instances_without_raw_payload_in_diagnostics(self):
        class FakeClient:
            def fetch_definition(self, form_uuid):
                return {"result": _schema()}

            def fetch_all(self, form_uuid):
                return [{
                    "inst_id": "F7-EMPTY",
                    "instance_value": None,
                    "version": 3,
                    "create_time": "2026-08-21T00:00Z",
                    "modified_time": "2026-08-21T01:00Z",
                    "data": {},
                }]

        result = fetch_f7_gantt_tasks(FakeClient())

        self.assertEqual(result["tasks"], [])
        self.assertEqual(result["skipped_rows"], [{
            "source_instance_id": "F7-EMPTY",
            "task_group": None,
            "source_row_number": None,
            "reason": "missing_instance_value",
        }])


if __name__ == "__main__":
    unittest.main()
