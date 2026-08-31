"""Tests for the released flat F7 form contract."""
from __future__ import annotations

import json
import unittest

from gantt.f7 import F7_FORM_UUID, normalize_f7_instance, fetch_f7_gantt_tasks


FIELDS = {
    "project_code": "selectField_mt2lm5uo",
    "milestone": "selectField_mtcrac0h",
    "formulation_first": "selectField_mtcrac0i",
    "formulation_second": "textField_mtcrac0j",
    "formulation_third": "textField_mtcrac0k",
    "formulation_work": "selectField_mtcrac0m",
    "api_first": "selectField_mtcs3gpr",
    "api_second": "textField_mtcs3gps",
    "api_third": "textField_mtcs3gpt",
    "api_work": "selectField_mtcrac0o",
    "extra_work": "textField_mtcrac0n",
    "anchor": "textField_mtgjy18w",
    "start": "dateField_mtgjy18x",
    "original_end": "dateField_mtgjy18y",
    "actual_end": "dateField_mtgjy18z",
    "owner": "employeeField_mtgjy190",
    "completion": "textareaField_mtgjy192",
    "delay_reason": "textareaField_mtgjy195",
    "note": "textField_mtgjy196",
    "deliverable": "textareaField_mtgjy18u",
}


def _schema():
    return [
        {"fieldId": field_id, "componentName": "TextField", "label": key}
        for key, field_id in FIELDS.items()
    ]


def _flat(project="WT2206", milestone="M1", sequence="7.12", **extra):
    data = {
        FIELDS["project_code"]: project,
        FIELDS["milestone"]: milestone,
        FIELDS["formulation_first"]: sequence.split(".")[0],
        FIELDS["formulation_second"]: sequence.rsplit(".", 1)[0],
        FIELDS["formulation_third"]: sequence,
        FIELDS["formulation_work"]: "其他",
        FIELDS["extra_work"]: "自定义工作内容",
        FIELDS["anchor"]: "锚点",
        FIELDS["start"]: "2026-08-01T09:00:00+08:00",
        FIELDS["original_end"]: "2026-08-05T09:00:00+08:00",
        FIELDS["actual_end"]: "2026-08-06T09:00:00+08:00",
        FIELDS["owner"]: "张三",
        FIELDS["completion"]: "已完成",
        FIELDS["deliverable"]: "交付物",
    }
    data.update(extra)
    return data


class FlatF7Tests(unittest.TestCase):
    def test_custom_other_task_uses_actual_end_and_keeps_all_tasks(self):
        normalized = normalize_f7_instance(
            _schema(),
            {"formInstanceId": "flat-1", "instanceValue": json.dumps([
                {"fieldId": field_id, "fieldData": {"value": value}}
                for field_id, value in _flat().items()
            ])},
        )

        self.assertEqual(len(normalized["tasks"]), 1)
        task = normalized["tasks"][0]
        self.assertEqual(task["project_code"], "WT2206")
        self.assertEqual(task["milestone"], "M1")
        self.assertEqual(task["sequence"], "7.12")
        self.assertEqual(task["task_name"], "自定义工作内容")
        self.assertEqual(task["actual_end"], "2026-08-06")
        self.assertEqual(normalized["all_tasks"], normalized["tasks"])

    def test_fetch_sorts_milestone_then_natural_sequence(self):
        rows = []
        for inst_id, milestone, sequence in (("3", "M2", "2.10"), ("2", "M1", "7.12"), ("1", "M1", "7.2")):
            rows.append({
                "inst_id": inst_id,
                "instance_value": [
                    {"fieldId": field_id, "fieldData": {"value": value}}
                    for field_id, value in _flat(milestone=milestone, sequence=sequence).items()
                ],
            })

        class Client:
            def fetch_definition(self, form_uuid):
                self.form_uuid = form_uuid
                return {"result": _schema()}

            def fetch_all(self, form_uuid):
                self.form_uuid = form_uuid
                return rows

        result = fetch_f7_gantt_tasks(Client())
        self.assertEqual(result["source_form_uuid"], F7_FORM_UUID)
        self.assertEqual(
            [(task["milestone"], task["sequence"]) for task in result["tasks"]],
            [("M1", "7.2"), ("M1", "7.12"), ("M2", "2.10")],
        )

    def test_unscheduled_row_is_kept_in_all_tasks_and_reported(self):
        data = _flat()
        data[FIELDS["start"]] = None
        normalized = normalize_f7_instance(
            _schema(),
            {"formInstanceId": "flat-2", "instanceValue": [
                {"fieldId": field_id, "fieldData": {"value": value}}
                for field_id, value in data.items()
            ]},
        )
        self.assertEqual(normalized["tasks"], [])
        self.assertEqual(len(normalized["all_tasks"]), 1)
        self.assertEqual(normalized["all_tasks"][0]["validation_reason"], "missing_schedule")
        self.assertEqual(normalized["skipped_rows"][0]["reason"], "missing_schedule")


if __name__ == "__main__":
    unittest.main()
