"""Normalize current F7 task-progress form instances into Gantt task rows."""
from __future__ import annotations

import json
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
F7_FORM_UUID = "FORM-06E99D8B4BC8495FA528F5001DCEC856SWP5"
_VISUAL_FIRST_TABLE_LABEL = "项目调研"
_VISUAL_LAST_TABLE_LABEL = "申报资料撰写"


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
        if not record.get("instance_value"):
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

    # ``normalize_f7_instance`` has already restored the F7 schema's subtable
    # order and each subtable's row order. Keep that business order for the
    # Gantt rows instead of reordering them by planned start date.
    return {
        "source_form_uuid": F7_FORM_UUID,
        "tasks": tasks,
        "skipped_rows": skipped_rows,
    }


def normalize_f7_instance(
    schema_items: Sequence[Mapping[str, Any]], instance: Mapping[str, Any]
) -> dict[str, Any]:
    """Convert one current-version F7 instance into Gantt rows and explicit diagnostics."""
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
