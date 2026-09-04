"""Normalize current F7 task-progress form instances into Gantt task rows."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping, Sequence


_SHANGHAI = timezone(timedelta(hours=8))
_TASK_FIELD_SUFFIXES = {
    "研究内容": "task_name",
    "预计开始时间": "planned_start",
    "原计划完成时间": "planned_end",
    "负责人": "owner",
    "备注": "note",
}
# The released F7 form is now a flat, one-instance-per-task form.  The
# legacy parser below remains available for old synthetic tests and historical
# payloads, but all live reads use this UUID.
F7_FORM_UUID = "FORM-7B5478F211FA4EE69A4B29F5EA71B2BAM89E"
LEGACY_F7_FORM_UUID = "FORM-06E99D8B4BC8495FA528F5001DCEC856SWP5"
_FLAT_F7_FIELDS = {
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
_OTHER_WORK = "其他"
_VISUAL_FIRST_TABLE_LABEL = "项目调研"
_VISUAL_LAST_TABLE_LABEL = "申报资料撰写"


def _is_flat_f7_schema(schema_items: Sequence[Mapping[str, Any]]) -> bool:
    """Identify the released one-instance-per-task F7 schema by stable IDs."""
    ids = {str(item.get("fieldId") or "") for item in schema_items}
    return _FLAT_F7_FIELDS["project_code"] in ids and not any(
        item.get("componentName") == "TableField" for item in schema_items
    )


def _flat_scalar(value: Any) -> Any:
    """Collapse YiDa select/employee values to a display scalar."""
    if value in (None, "", [], {}):
        return None
    if isinstance(value, Mapping):
        return (
            value.get("name")
            or value.get("label")
            or value.get("text")
            or value.get("value")
        )
    if isinstance(value, list):
        values = [_flat_scalar(item) for item in value]
        return "、".join(str(item) for item in values if item not in (None, "")) or None
    return value


def _flat_instance_values(instance: Mapping[str, Any]) -> dict[str, Any]:
    """Read flat fields from either list-style instanceValue or formData."""
    raw = instance.get("instanceValue")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raw = None
    if isinstance(raw, list):
        values: dict[str, Any] = {}
        for field in raw:
            if not isinstance(field, Mapping):
                continue
            field_id = str(field.get("fieldId") or "")
            if not field_id:
                continue
            data = field.get("fieldData") or {}
            values[field_id] = _flat_scalar(data.get("value") if isinstance(data, Mapping) else data)
        return values
    form_data = instance.get("formData")
    if isinstance(form_data, Mapping):
        return {str(key): _flat_scalar(value) for key, value in form_data.items()}
    return {}


def _flat_date(value: Any) -> str | None:
    """Normalize flat-form dates, including YiDa millisecond timestamps."""
    return _date(_flat_scalar(value))


def _sequence_key(value: Any) -> tuple[int, tuple[int, ...], str]:
    """Return a deterministic natural-order key for dotted task sequences."""
    text = str(value or "").strip()
    numbers = tuple(int(item) for item in re.findall(r"\d+", text))
    return (0 if numbers else 1, numbers, text)


def _milestone_key(value: Any) -> tuple[int, str]:
    """Sort M1..M6 first; option values may append a title after the code."""
    text = str(value or "").strip()
    match = re.match(r"^[Mm](\d+)", text)
    return (int(match.group(1)), text) if match else (10**9, text)


# Canonical milestone node titles. YiDa option values now carry the title
# (e.g. "M1 - 工艺路线"), but instances saved before that edit still hold the
# bare code, so both spellings are merged onto one canonical group label.
MILESTONE_TITLES = {
    "M1": "M1 - 工艺路线",
    "M2": "M2 - 非临床研究",
    "M3": "M3 - BE/临床研究",
    "M4": "M4 - 技术转移",
    "M5": "M5 - 递交申报",
    "M6": "M6 - 获得批件",
}


def _milestone_display(value: Any) -> str:
    """Map any spelling of one milestone node onto its canonical full title."""
    text = str(value or "").strip()
    match = re.match(r"^[Mm](\d+)", text)
    if match:
        return MILESTONE_TITLES.get(f"M{match.group(1)}", text)
    return text


def _is_other_work(value: Any) -> bool:
    """Accept the YiDa label and historical mojibake variants for 'other'."""
    text = str(_flat_scalar(value) or "").strip()
    return text in {"其他", "鍏朵粬", "����"}


def _normalize_flat_f7_instance(instance: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize one released F7 row; no subtable expansion is involved."""
    values = _flat_instance_values(instance)
    field = _FLAT_F7_FIELDS
    project_code = str(values.get(field["project_code"]) or "").strip()
    milestone = str(values.get(field["milestone"]) or "").strip()
    formulation_sequence = next(
        (str(values.get(field[key])).strip() for key in ("formulation_third", "formulation_second", "formulation_first")
         if values.get(field[key]) not in (None, "")),
        "",
    )
    api_sequence = next(
        (str(values.get(field[key])).strip() for key in ("api_third", "api_second", "api_first")
         if values.get(field[key]) not in (None, "")),
        "",
    )
    sequence = formulation_sequence or api_sequence
    work = values.get(field["formulation_work"]) or values.get(field["api_work"])
    custom_work = str(values.get(field["extra_work"]) or "").strip()
    task_name = custom_work if _is_other_work(work) or not work else str(work).strip()
    planned_start = _flat_date(values.get(field["start"]))
    original_end = _flat_date(values.get(field["original_end"]))
    actual_end = _flat_date(values.get(field["actual_end"]))
    planned_end = actual_end or original_end
    instance_id = str(instance.get("formInstanceId") or instance.get("inst_id") or "")

    if not project_code:
        reason = "missing_project_code"
    elif not milestone:
        reason = "missing_milestone"
    elif not sequence:
        reason = "missing_sequence"
    elif not task_name:
        reason = "missing_task_name"
    elif not planned_start or not planned_end:
        reason = "missing_schedule"
    elif planned_end < planned_start:
        reason = "end_before_start"
    else:
        reason = None

    task = {
        "project_type": None,
        "project_name": project_code,
        "project_code": project_code,
        "milestone": milestone,
        "task_group": _milestone_display(milestone),
        "task_name": task_name,
        "sequence": sequence,
        "deliverable": str(values.get(field["deliverable"]) or "").strip(),
        "anchor": str(values.get(field["anchor"]) or "").strip(),
        "planned_start": planned_start,
        "original_planned_end": original_end,
        "actual_end": actual_end,
        "planned_end": planned_end,
        "owner": str(values.get(field["owner"]) or "").strip(),
        "completion": str(values.get(field["completion"]) or "").strip(),
        "delay_reason": str(values.get(field["delay_reason"]) or "").strip(),
        "note": str(values.get(field["note"]) or "").strip(),
        "source_instance_id": instance_id,
        "source_table_id": milestone,
        "source_table_number": _milestone_key(milestone)[0],
        "source_row_number": 1,
        "validation_reason": reason,
    }
    skipped = []
    if reason:
        skipped.append({
            "source_instance_id": instance_id,
            "project_name": project_code,
            "task_group": milestone or None,
            "source_row_number": 1,
            "reason": reason,
        })
    return {
        "source_instance_id": instance_id,
        "project_type": None,
        "project_name": project_code,
        "project_code": project_code,
        "tasks": [] if reason else [task],
        "all_tasks": [task],
        "skipped_rows": skipped,
    }


def _label(item: Mapping[str, Any]) -> str:
    """Read a plain or YiDa i18n JSON label as Chinese text."""
    value = item.get("label") or ""
    if not isinstance(value, str):
        return str(value)
    try:
        decoded = json.loads(value)
    except json.JSONDecodeError:
        return value.strip()
    return str(decoded.get("zh_CN") or value).strip() if isinstance(decoded, dict) else value.strip()


def _field_value(field: Mapping[str, Any]) -> Any:
    """Extract a display value from one field entry in instanceValue."""
    data = field.get("fieldData") or {}
    value = data.get("value")
    if value in (None, "", [], {}):
        return None
    if isinstance(value, dict):
        return value.get("name") or value.get("value") or value.get("text")
    if isinstance(value, list):
        names = [
            item if isinstance(item, str) else item.get("name") or item.get("value")
            for item in value
            if item
        ]
        return "、".join(str(item) for item in names if item)
    return value


def _date(value: Any) -> str | None:
    """Normalize YiDa date values to YYYY-MM-DD in Asia/Shanghai time."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, _SHANGHAI).date().isoformat()
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return text[:10] if len(text) >= 10 else None


def _schema_contract(
    schema_items: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, str], dict[str, dict[str, str]], dict[str, str], dict[str, int]]:
    """Build table names, their definition order, child-column roles, and main-field labels."""
    table_names: dict[str, str] = {}
    main_fields: dict[str, str] = {}
    all_table_ids = {
        str(item.get("fieldId") or "")
        for item in schema_items
        if item.get("componentName") == "TableField" and item.get("fieldId")
    }
    table_fields = [
        item
        for item in schema_items
        if (
            item.get("componentName") == "TableField"
            and item.get("fieldId")
            and str(item.get("parentId") or "") not in all_table_ids
        )
    ]
    for item in schema_items:
        field_id = str(item.get("fieldId") or "")
        label = _label(item)
        if item.get("componentName") == "TableField" and field_id:
            table_names[field_id] = label
        if label in {"项目类型", "关联项目"} and field_id:
            main_fields[label] = field_id

    table_labels = [_label(item) for item in table_fields]
    first_visual_index = table_labels.index(_VISUAL_FIRST_TABLE_LABEL) if _VISUAL_FIRST_TABLE_LABEL in table_labels else None
    last_visual_index = table_labels.index(_VISUAL_LAST_TABLE_LABEL) if _VISUAL_LAST_TABLE_LABEL in table_labels else None
    if (first_visual_index is None) != (last_visual_index is None):
        raise ValueError("F7 definition is missing one of the visual-order anchor subtables")
    if first_visual_index is not None and last_visual_index is not None:
        ordered_table_fields = (
            table_fields
            if first_visual_index < last_visual_index
            else list(reversed(table_fields))
        )
    else:
        # Legacy/synthetic definitions without the live F7 anchors retain the
        # historical YiDa response convention: top-level tables are reversed.
        ordered_table_fields = list(reversed(table_fields))
    table_order = {
        str(item["fieldId"]): order
        for order, item in enumerate(ordered_table_fields, start=1)
    }

    table_columns: dict[str, dict[str, str]] = {field_id: {} for field_id in table_names}
    for item in schema_items:
        parent_id = str(item.get("parentId") or "")
        field_id = str(item.get("fieldId") or "")
        if parent_id not in table_columns or not field_id:
            continue
        label = _label(item)
        for suffix, role in _TASK_FIELD_SUFFIXES.items():
            if label.endswith(suffix):
                table_columns[parent_id][role] = field_id
                break
    return table_names, table_columns, main_fields, table_order


def _instance_fields(instance: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Decode the raw YiDa instanceValue payload without relying on empty formData."""
    raw = instance.get("instanceValue")
    if isinstance(raw, str):
        raw = json.loads(raw)
    if not isinstance(raw, list):
        raise ValueError("F7 instanceValue must be a JSON field list")
    return [field for field in raw if isinstance(field, Mapping)]


def normalize_f7_form_data(
    schema_items: Sequence[Mapping[str, Any]],
    form_data: Mapping[str, Any],
    instance_id: str,
) -> dict[str, Any]:
    """Normalize the current OpenAPI ``formData`` shape into F7 task rows.

    ``GET /yida/forms/instances/{id}`` returns table rows as dictionaries,
    while the list endpoint exposes the older ``instanceValue`` field list.
    Converting the current response to the existing normalizer keeps one
    field-contract implementation for both read paths.
    """
    if not isinstance(form_data, Mapping):
        raise ValueError("F7 formData must be a mapping")
    if _is_flat_f7_schema(schema_items):
        return _normalize_flat_f7_instance({
            "formInstanceId": instance_id,
            "formData": form_data,
        })

    children_by_parent: dict[str, list[Mapping[str, Any]]] = {}
    table_ids = {
        str(item.get("fieldId") or "")
        for item in schema_items
        if item.get("componentName") == "TableField" and item.get("fieldId")
    }
    for item in schema_items:
        parent_id = str(item.get("parentId") or "")
        field_id = str(item.get("fieldId") or "")
        if parent_id and field_id:
            children_by_parent.setdefault(parent_id, []).append(item)

    fields: list[dict[str, Any]] = []
    for item in schema_items:
        field_id = str(item.get("fieldId") or "")
        parent_id = str(item.get("parentId") or "")
        if not field_id or parent_id in table_ids:
            continue
        component = item.get("componentName")
        if component == "TableField":
            rows = form_data.get(field_id) or []
            if not isinstance(rows, list):
                rows = []
            child_items = children_by_parent.get(field_id, [])
            table_rows = []
            for row in rows:
                if not isinstance(row, Mapping):
                    continue
                table_rows.append([
                    {
                        "fieldId": str(child.get("fieldId") or ""),
                        "componentName": child.get("componentName"),
                        "fieldData": {"value": row.get(str(child.get("fieldId") or ""))},
                    }
                    for child in child_items
                    if child.get("fieldId")
                ])
            fields.append({
                "fieldId": field_id,
                "componentName": component,
                "fieldData": {"value": table_rows},
            })
            continue
        fields.append({
            "fieldId": field_id,
            "componentName": component,
            "fieldData": {"value": form_data.get(field_id)},
        })

    return normalize_f7_instance(schema_items, {
        "formInstanceId": instance_id,
        "instanceValue": fields,
    })


def fetch_f7_gantt_tasks(client: Any) -> dict[str, Any]:
    """Fetch current F7 data and combine all project instances into Gantt task rows."""
    definition = client.fetch_definition(F7_FORM_UUID)
    schema_items = definition.get("result") or []
    tasks: list[dict[str, Any]] = []
    skipped_rows: list[dict[str, Any]] = []

    for record in client.fetch_all(F7_FORM_UUID):
        raw_instance = record.get("instance_value") or record.get("data")
        if not raw_instance:
            skipped_rows.append({
                "source_instance_id": str(record.get("inst_id") or ""),
                "task_group": None,
                "source_row_number": None,
                "reason": "missing_instance_value",
            })
            continue
        normalized = normalize_f7_instance(schema_items, {
            "formInstanceId": record.get("inst_id"),
            "instanceValue": record.get("instance_value"),
            "formData": record.get("data"),
            "version": record.get("version"),
            "createdTimeGMT": record.get("create_time"),
            "modifiedTimeGMT": record.get("modified_time"),
        })
        tasks.extend(normalized["tasks"])
        skipped_rows.extend({
            "source_instance_id": normalized["source_instance_id"],
            "project_name": normalized["project_name"],
            **row,
        } for row in normalized["skipped_rows"])

    # Flat F7 rows are returned by YiDa in reverse creation order.  Explicitly
    # restore the business order: M1..M6, then the dotted sequence naturally.
    tasks.sort(key=lambda task: (_milestone_key(task.get("milestone")), _sequence_key(task.get("sequence"))))
    return {
        "source_form_uuid": F7_FORM_UUID,
        "tasks": tasks,
        "skipped_rows": skipped_rows,
    }


def normalize_f7_instance(
    schema_items: Sequence[Mapping[str, Any]], instance: Mapping[str, Any]
) -> dict[str, Any]:
    """Convert one current-version F7 instance into Gantt rows and explicit diagnostics."""
    if _is_flat_f7_schema(schema_items):
        return _normalize_flat_f7_instance(instance)
    table_names, table_columns, main_fields, table_order = _schema_contract(schema_items)
    fields = _instance_fields(instance)
    values_by_id = {
        str(field.get("fieldId") or ""): _field_value(field)
        for field in fields
        if field.get("componentName") != "TableField"
    }
    project_type = values_by_id.get(main_fields.get("项目类型", ""))
    project_name = values_by_id.get(main_fields.get("关联项目", ""))
    instance_id = str(instance.get("formInstanceId") or "")
    tasks: list[dict[str, Any]] = []
    all_tasks: list[dict[str, Any]] = []
    skipped_rows: list[dict[str, Any]] = []

    for table in fields:
        if table.get("componentName") != "TableField":
            continue
        table_id = str(table.get("fieldId") or "")
        table_name = table_names.get(table_id)
        rows = (table.get("fieldData") or {}).get("value") or []
        if not isinstance(rows, list):
            continue
        for row_number, row in enumerate(rows, start=1):
            if not isinstance(row, list):
                continue
            row_id = next(
                (str(cell.get("rowId") or "").strip() for cell in row
                 if isinstance(cell, Mapping) and cell.get("rowId")),
                "",
            )
            if not table_name:
                skipped_rows.append({
                    "task_group": None,
                    "source_row_number": row_number,
                    "reason": "unknown_table_schema",
                })
                continue
            row_values = {
                str(cell.get("fieldId") or ""): _field_value(cell)
                for cell in row
                if isinstance(cell, Mapping)
            }
            columns = table_columns[table_id]
            task_name = row_values.get(columns.get("task_name", ""))
            planned_start = _date(row_values.get(columns.get("planned_start", "")))
            planned_end = _date(row_values.get(columns.get("planned_end", "")))
            if not task_name:
                reason = "missing_task_name"
            elif not planned_start or not planned_end:
                reason = "missing_schedule"
            elif planned_end < planned_start:
                reason = "end_before_start"
            else:
                reason = None
            row_metadata = {
                "source_instance_id": instance_id,
                "source_table_id": table_id,
                "source_table_number": table_order[table_id],
                "source_row_number": row_number,
            }
            if row_id:
                row_metadata["source_row_id"] = row_id
            export_task = {
                "project_type": project_type,
                "project_name": project_name,
                "task_group": table_name,
                "task_name": str(task_name or ""),
                "planned_start": planned_start,
                "planned_end": planned_end,
                "owner": row_values.get(columns.get("owner", "")),
                "note": row_values.get(columns.get("note", "")),
                **row_metadata,
                "validation_reason": reason,
            }
            all_tasks.append(export_task)
            if reason:
                skipped_rows.append({
                    "task_group": table_name,
                    "source_row_number": row_number,
                    "reason": reason,
                })
                continue
            tasks.append({
                "project_type": project_type,
                "project_name": project_name,
                "task_group": table_name,
                "task_name": str(task_name),
                "planned_start": planned_start,
                "planned_end": planned_end,
                "owner": row_values.get(columns.get("owner", "")),
                "note": row_values.get(columns.get("note", "")),
                **row_metadata,
            })

    tasks.sort(key=lambda task: (task["source_table_number"], task["source_row_number"]))
    all_tasks.sort(key=lambda task: (task["source_table_number"], task["source_row_number"]))
    return {
        "source_instance_id": instance_id,
        "project_type": project_type,
        "project_name": project_name,
        "tasks": tasks,
        "all_tasks": all_tasks,
        "skipped_rows": skipped_rows,
    }
