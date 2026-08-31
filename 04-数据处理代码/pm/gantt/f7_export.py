"""Export one current F7 project into the business Excel layout."""
from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from copy import copy
import re
from typing import Any, Mapping

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.worksheet.cell_range import CellRange
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from gantt.f7 import (
    F7_FORM_UUID,
    _FLAT_F7_FIELDS,
    _flat_scalar,
    _is_flat_f7_schema,
    _milestone_key,
    _sequence_key,
    normalize_f7_instance,
)


_PROJECT_CODE_PATTERN = re.compile(r"^[^\\/:*?\"<>|\r\n]{1,100}$")
F1_FORM_UUID = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
_F1_FIELDS = {
    "project_code": "textfield_zKZ8Xu3y",
    "product_name": "textfield_82iteo3G",
    "project_type": "radioField_mss9ega9",
    "owner": "employeeField_msypobk8",
    "process": "employeeField_mss9egan",
    "quality": "employeeField_mtbeup5e",
    "pharmacology": "employeeField_mtbeup5f",
}
_TEMPLATE_SHEETS = {"formulation": "制剂项目", "api": "原料药"}
_SINGLE_PROJECT_ERROR = "A single valid F7 project code is required; exporting all or multiple projects is not supported."
_HEADER_ROW = 1
_LAST_COLUMN = 14
_THIN_SIDE = Side(style="thin", color="9EADBA")
_BORDER = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE)
_HEADER_FONT = Font(name="Arial", size=10, bold=True, color="FFFFFF")
_SECTION_FONT = Font(name="Arial", size=10, bold=True, color="1F1F1F")
_TASK_FONT = Font(name="Arial", size=10, color="1F1F1F")
_HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
_SECTION_FILL = PatternFill("solid", fgColor="D9EAF7")
_TASK_FILL = PatternFill("solid", fgColor="FFFFFF")
_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
_COLUMN_WIDTHS = {
    "A": 8,
    "B": 14,
    "C": 14,
    "D": 14,
    "E": 10,
    "F": 10,
    "G": 10,
    "H": 10,
    "I": 10,
    "J": 10,
    "K": 12,
    "L": 14,
    "M": 14,
    "N": 14,
}
_HEADER_VALUES = {
    1: "序号",
    2: "任务内容",
    5: "计划开始时间",
    8: "计划完成时间",
    11: "负责人",
    12: "备注",
}
_HEADER_MERGES = ((2, 4), (5, 7), (8, 10), (12, 14))


def _validate_project_code(project_code: str) -> str:
    """Require one exact project code; all-project export is intentionally unsupported."""
    value = str(project_code or "").strip()
    if (
        not value
        or value.lower() in {"all", "*", "全部", "所有"}
        or any(separator in value for separator in (",", "，", "、", "\n", "\r", "\t", " "))
        or not _PROJECT_CODE_PATTERN.fullmatch(value)
    ):
        raise ValueError(_SINGLE_PROJECT_ERROR)
    return value


def _instance_payload(record: Mapping[str, Any]) -> dict[str, Any]:
    """Adapt the Yida client record to the F7 normalizer contract."""
    return {
        "formInstanceId": record.get("inst_id"),
        "instanceValue": record.get("instance_value"),
        "version": record.get("version"),
        "createdTimeGMT": record.get("create_time"),
        "modifiedTimeGMT": record.get("modified_time"),
    }


def _record_value(record: Mapping[str, Any], field_id: str) -> Any:
    """Read one F1 field from the flat formData returned by YiDa."""
    data = record.get("data") or record.get("formData") or {}
    if not isinstance(data, Mapping):
        return None
    return _flat_scalar(data.get(field_id))


def _names(value: Any) -> list[str]:
    """Extract display names from an EmployeeField while preserving order."""
    if isinstance(value, str) and "、" in value:
        raw = value.split("、")
    else:
        raw = value if isinstance(value, list) else [value]
    output: list[str] = []
    for item in raw:
        if isinstance(item, Mapping):
            item = item.get("name") or item.get("label") or item.get("value") or item.get("userName")
        text = str(item or "").strip()
        if text and text not in output:
            output.append(text)
    return output


def _template_path(template_path: str | Path | None = None) -> Path:
    """Resolve the read-only workbook master from env, source tree, or image."""
    if template_path:
        return Path(template_path)
    import os

    configured = os.environ.get("F7_TEMPLATE_PATH", "").strip()
    candidates = [Path(configured)] if configured else []
    root = Path(__file__).resolve().parents[3]
    candidates.extend((root / "assets" / "新版F7模板.xlsx", Path("/app/assets/新版F7模板.xlsx")))
    for candidate in candidates:
        if candidate and candidate.is_file():
            return candidate
    raise FileNotFoundError("F7 template workbook not found; set F7_TEMPLATE_PATH")


def _fetch_flat_project_for_export(client: Any, selected: str, schema_items: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Collect every flat F7 row for one project and enrich it from F1."""
    all_tasks: list[dict[str, Any]] = []
    skipped_rows: list[dict[str, Any]] = []
    source_ids: list[str] = []
    for record in client.fetch_all(F7_FORM_UUID):
        raw = record.get("instance_value") or record.get("data")
        if not raw:
            continue
        normalized = normalize_f7_instance(schema_items, {
            "formInstanceId": record.get("inst_id"),
            "instanceValue": record.get("instance_value"),
            "formData": record.get("data"),
        })
        if str(normalized.get("project_code") or "").strip() != selected:
            continue
        source_id = str(normalized.get("source_instance_id") or "").strip()
        if source_id:
            source_ids.append(source_id)
        all_tasks.extend(normalized.get("all_tasks") or [])
        skipped_rows.extend(normalized.get("skipped_rows") or [])
    if not all_tasks:
        raise ValueError(f"F7 project not found: {selected}")

    f1_matches = [
        record for record in client.fetch_all(F1_FORM_UUID)
        if str(_record_value(record, _F1_FIELDS["project_code"]) or "").strip() == selected
    ]
    if not f1_matches:
        raise ValueError(f"F1 project not found: {selected}")
    if len(f1_matches) > 1:
        raise ValueError(f"F1 project code is not unique: {selected}")
    f1 = f1_matches[0]
    project_type = str(_record_value(f1, _F1_FIELDS["project_type"]) or "").strip()
    is_api = project_type.upper() in {"API", "原料药", "辅料"}
    team: list[str] = []
    for role in ("owner", "process", "quality", "pharmacology"):
        for name in _names(_record_value(f1, _F1_FIELDS[role])):
            if name not in team:
                team.append(name)
    all_tasks.sort(key=lambda task: (_milestone_key(task.get("milestone")), _sequence_key(task.get("sequence"))))
    return {
        "source_instance_id": source_ids[0] if source_ids else "",
        "source_instance_ids": source_ids,
        "project_type": project_type,
        "project_name": selected,
        "project_code": selected,
        "display_name": str(_record_value(f1, _F1_FIELDS["product_name"]) or selected).strip(),
        "template_sheet": _TEMPLATE_SHEETS["api" if is_api else "formulation"],
        "team": team,
        "all_tasks": all_tasks,
        "skipped_rows": skipped_rows,
    }


def fetch_f7_project_for_export(client: Any, project_code: str) -> dict[str, Any]:
    """Read exactly one F7 instance by linked project code for export."""
    selected = _validate_project_code(project_code)
    schema_items = client.fetch_definition(F7_FORM_UUID).get("result") or []
    if _is_flat_f7_schema(schema_items):
        return _fetch_flat_project_for_export(client, selected, schema_items)
    matches: list[dict[str, Any]] = []
    for record in client.fetch_all(F7_FORM_UUID):
        if not record.get("instance_value"):
            continue
        normalized = normalize_f7_instance(schema_items, _instance_payload(record))
        if str(normalized.get("project_name") or "").strip() == selected:
            matches.append(normalized)
    if not matches:
        raise ValueError(f"F7 project not found: {selected}")
    if len(matches) > 1:
        raise ValueError(f"F7 project code is not unique: {selected}")
    return matches[0]


def _style_row(sheet, row_number: int, *, font: Font, fill: PatternFill, height: float) -> None:
    """Apply the fixed F7 table style to one row before its cells are merged."""
    sheet.row_dimensions[row_number].height = height
    for column in range(1, _LAST_COLUMN + 1):
        cell = sheet.cell(row_number, column)
        cell.font = font
        cell.fill = fill
        cell.border = _BORDER
        cell.alignment = _CENTER


def _new_f7_workbook() -> tuple[Workbook, Any]:
    """Create the fixed F7 export layout without reading a local Excel template."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "A2"
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    for column, width in _COLUMN_WIDTHS.items():
        sheet.column_dimensions[column].width = width

    _style_row(sheet, _HEADER_ROW, font=_HEADER_FONT, fill=_HEADER_FILL, height=26)
    for column, value in _HEADER_VALUES.items():
        sheet.cell(_HEADER_ROW, column).value = value
    for start_column, end_column in _HEADER_MERGES:
        sheet.merge_cells(
            start_row=_HEADER_ROW,
            start_column=start_column,
            end_row=_HEADER_ROW,
            end_column=end_column,
        )
    return workbook, sheet


def _month_number(value: Any) -> float | None:
    """Render an ISO date as the template's YYYY.MM numeric month value."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.year + value.month / 100
    text = str(value).strip()
    match = re.match(r"^(\d{4})-(\d{1,2})", text)
    if not match:
        return None
    return int(match.group(1)) + int(match.group(2)) / 100


def _write_task_row(sheet, row_number: int, task: Mapping[str, Any]) -> None:
    """Write one F7 task into the fixed merged-column export layout."""
    sheet.cell(row_number, 2).value = task.get("task_name") or ""
    for column in (5, 8):
        cell = sheet.cell(row_number, column)
        cell.value = _month_number(task.get("planned_start" if column == 5 else "planned_end"))
        cell.number_format = "0.00"
    sheet.cell(row_number, 11).value = task.get("owner") or ""
    sheet.cell(row_number, 12).value = task.get("note") or ""


def _source_position(value: Any) -> int:
    """Sort F7 source metadata numerically while keeping legacy input stable."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 10 ** 9


def _task_source_order(task: Mapping[str, Any]) -> tuple[int, int]:
    """Keep exported sections in F7 definition order, then in their row order."""
    return (
        _source_position(task.get("source_table_number")),
        _source_position(task.get("source_row_number")),
    )


def _sequence_text(value: Any) -> str:
    """Compare Excel numeric sequence cells and YiDa text values consistently."""
    if value in (None, ""):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _date_text(value: Any) -> str:
    """Render normalized ISO dates for Excel text cells."""
    return str(value or "").strip()


def _copy_row_style(sheet: Any, source_row: int, target_row: int, max_column: int = 12) -> None:
    """Copy the template task-row styles to an inserted row."""
    sheet.row_dimensions[target_row].height = sheet.row_dimensions[source_row].height
    for column in range(1, max_column + 1):
        source = sheet.cell(source_row, column)
        target = sheet.cell(target_row, column)
        if isinstance(target, MergedCell):
            continue
        target._style = copy(source._style)
        target.number_format = source.number_format
        target.alignment = copy(source.alignment)
        target.protection = copy(source.protection)


def _insert_row_preserving_merges(sheet: Any, row_number: int, source_row: int) -> None:
    """Insert a row while moving the template's merged milestone headers."""
    merged = [str(item) for item in sheet.merged_cells.ranges]
    for item in merged:
        sheet.unmerge_cells(item)
    sheet.insert_rows(row_number, 1)
    for item in merged:
        cell_range = CellRange(item)
        if cell_range.min_row >= row_number:
            cell_range.shift(row_shift=1)
        sheet.merge_cells(str(cell_range))
    _copy_row_style(sheet, source_row if source_row < row_number else source_row + 1, row_number)


def _template_task_rows(sheet: Any) -> tuple[dict[tuple[str, str], int], dict[int, str]]:
    """Return task key-to-row and merged milestone header rows."""
    header_rows: dict[int, str] = {}
    for item in sheet.merged_cells.ranges:
        if item.min_col == 1 and item.max_col >= 12 and item.min_row >= 9:
            title = _sequence_text(sheet.cell(item.min_row, 1).value)
            # Milestone headers contain prose around the stable ``M1`` token;
            # word boundaries are unreliable when the workbook has mixed
            # Chinese/legacy-encoded text, so match the token directly.
            match = re.search(r"M(\d+)", title, flags=re.IGNORECASE)
            header_rows[item.min_row] = f"M{match.group(1)}" if match else title
    rows: dict[tuple[str, str], int] = {}
    for row in range(9, sheet.max_row + 1):
        if row in header_rows:
            continue
        milestone = _sequence_text(sheet.cell(row, 1).value)
        sequence = _sequence_text(sheet.cell(row, 2).value)
        if milestone and sequence:
            key = (milestone, sequence)
            if key in rows:
                raise ValueError(f"F7 template contains duplicate task sequence: {milestone} {sequence}")
            rows[key] = row
    return rows, header_rows


def _write_template_task(sheet: Any, row: int, task: Mapping[str, Any]) -> None:
    """Write normalized F7 data into the 12 business columns."""
    values = {
        1: task.get("milestone") or task.get("task_group") or "",
        2: task.get("sequence") or "",
        3: task.get("task_name") or "",
        4: task.get("deliverable") or "",
        5: task.get("anchor") or "",
        6: _date_text(task.get("planned_start")),
        7: _date_text(task.get("original_planned_end")),
        8: _date_text(task.get("actual_end")),
        9: task.get("owner") or "",
        10: task.get("completion") or "",
        11: task.get("delay_reason") or "",
        12: task.get("note") or "",
    }
    for column, value in values.items():
        cell = sheet.cell(row, column)
        if isinstance(cell, MergedCell):
            continue
        cell.value = value
        if column in (6, 7, 8):
            cell.number_format = "yyyy-mm-dd"


def _top_date(tasks: list[Mapping[str, Any]], sequence: str, field: str, label: str) -> str:
    """Get one required milestone date or fail with a user-actionable message."""
    matches = [task for task in tasks if _sequence_text(task.get("sequence")) == sequence]
    if not matches:
        raise ValueError(f"F7 export missing anchor task {sequence} ({label})")
    value = str(matches[0].get(field) or "").strip()
    if not value:
        raise ValueError(f"F7 export anchor task {sequence} has no {field} ({label})")
    return value + " 00:00:00"


def _build_template_f7_workbook(project: Mapping[str, Any], template_path: str | Path | None = None) -> bytes:
    """Fill the released F7 workbook master, retaining layout and custom rows."""
    project_code = _validate_project_code(str(project.get("project_code") or project.get("project_name") or ""))
    workbook = load_workbook(_template_path(template_path))
    sheet_name = str(project.get("template_sheet") or "").strip()
    if sheet_name not in workbook.sheetnames:
        raise ValueError(f"F7 template sheet not found: {sheet_name}")
    sheet = workbook[sheet_name]
    for other in list(workbook.worksheets):
        if other.title != sheet_name:
            del workbook[other.title]

    display_name = str(project.get("display_name") or project_code).strip()
    title = str(sheet.cell(1, 1).value or "").replace("XXX", display_name, 1)
    sheet.cell(1, 1).value = title
    team = project.get("team") or []
    sheet.cell(2, 2).value = "、".join(str(name).strip() for name in team if str(name).strip())
    all_tasks = list(project.get("all_tasks") or [])
    if not all_tasks:
        raise ValueError(f"F7 project has no task rows: {project_code}")
    all_tasks.sort(key=lambda task: (_milestone_key(task.get("milestone")), _sequence_key(task.get("sequence"))))
    task_by_key: dict[tuple[str, str], Mapping[str, Any]] = {}
    for task in all_tasks:
        key = (_sequence_text(task.get("milestone")), _sequence_text(task.get("sequence")))
        if not key[0] or not key[1]:
            continue
        if key in task_by_key:
            raise ValueError(f"F7 export has duplicate task sequence: {key[0]} {key[1]}")
        task_by_key[key] = task

    # Header values are derived from the same F7 rows as the detail table.
    is_api = sheet_name == _TEMPLATE_SHEETS["api"]
    top_specs = [
        (3, "1.4.2" if is_api else "1.3.2", "actual_end", "开题/启动"),
        (4, "14" if is_api else "11", "planned_start", "技术转移"),
        (5, "18" if is_api else "12", "planned_start", "预试"),
        (7, "28" if is_api else "31", "planned_start", "递交申报"),
    ]
    for row, sequence, field, label in top_specs:
        sheet.cell(row, 2).value = _top_date(all_tasks, sequence, field, label)
    pv_sequence = "24"
    pv_task = next((task for task in all_tasks if _sequence_text(task.get("sequence")) == pv_sequence), None)
    if not pv_task or not pv_task.get("planned_start"):
        raise ValueError(f"F7 export missing anchor task {pv_sequence} (PV)")
    if is_api:
        sheet.cell(6, 2).value = str(pv_task.get("planned_start")) + " 00:00:00"
    else:
        original_end = str(pv_task.get("original_planned_end") or "").strip()
        if not original_end:
            raise ValueError("F7 export anchor task 24 has no original planned end (PV)")
        sheet.cell(6, 2).value = f"{pv_task['planned_start']} 00:00:00 - {original_end} 00:00:00"

    template_rows, header_rows = _template_task_rows(sheet)
    for key, row in template_rows.items():
        task = task_by_key.get(key)
        if task:
            _write_template_task(sheet, row, task)

    custom = [task for key, task in task_by_key.items() if key not in template_rows]
    # Insert in reverse order so previously calculated rows remain stable.
    for task in sorted(custom, key=lambda item: (_milestone_key(item.get("milestone")), _sequence_key(item.get("sequence"))), reverse=True):
        milestone = _sequence_text(task.get("milestone"))
        sequence = _sequence_text(task.get("sequence"))
        target_row = None
        same_milestone_rows = []
        for row in range(9, sheet.max_row + 1):
            if row in header_rows:
                continue
            if _sequence_text(sheet.cell(row, 1).value) == milestone:
                same_milestone_rows.append(row)
                if _sequence_key(_sequence_text(sheet.cell(row, 2).value)) > _sequence_key(sequence):
                    target_row = row
                    break
        if target_row is None:
            later_headers = [row for row, value in header_rows.items() if _milestone_key(value) > _milestone_key(milestone)]
            target_row = min(later_headers) if later_headers else sheet.max_row + 1
        source_row = same_milestone_rows[0] if same_milestone_rows else max(9, target_row - 1)
        _insert_row_preserving_merges(sheet, target_row, source_row)
        _write_template_task(sheet, target_row, task)
        # Recalculate merged header positions after each insertion.
        template_rows, header_rows = _template_task_rows(sheet)

    sheet.title = project_code[:31]
    workbook.properties.title = f"F7项目任务进度表-{project_code}"
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_f7_workbook(project: Mapping[str, Any], template_path: str | Path | None = None) -> bytes:
    """Build one F7 workbook in the fixed business layout.

    ``template_path`` remains accepted for legacy callers but is intentionally ignored.
    """
    if project.get("template_sheet") or project.get("project_code"):
        return _build_template_f7_workbook(project, template_path)
    del template_path
    project_name = _validate_project_code(str(project.get("project_name") or ""))
    workbook, sheet = _new_f7_workbook()

    sections: dict[str, dict[str, Any]] = {}
    for task in sorted(project.get("all_tasks") or [], key=_task_source_order):
        group = str(task.get("task_group") or "未分组").strip() or "未分组"
        section_key = str(task.get("source_table_id") or group)
        section = sections.setdefault(section_key, {"group": group, "tasks": []})
        section["tasks"].append(task)
    if not sections:
        raise ValueError(f"F7 project has no task rows: {project_name}")

    row_number = _HEADER_ROW + 1
    for serial_number, section in enumerate(sections.values(), start=1):
        group = section["group"]
        tasks = section["tasks"]
        _style_row(sheet, row_number, font=_SECTION_FONT, fill=_SECTION_FILL, height=22)
        sheet.cell(row_number, 1).value = serial_number
        sheet.merge_cells(start_row=row_number, start_column=2, end_row=row_number, end_column=14)
        sheet.cell(row_number, 2).value = group
        sheet.cell(row_number, 2).alignment = _LEFT
        row_number += 1
        for task in tasks:
            _style_row(sheet, row_number, font=_TASK_FONT, fill=_TASK_FILL, height=36)
            for start_column, end_column in ((2, 4), (5, 7), (8, 10), (12, 14)):
                sheet.merge_cells(
                    start_row=row_number,
                    start_column=start_column,
                    end_row=row_number,
                    end_column=end_column,
                )
            _write_task_row(sheet, row_number, task)
            sheet.cell(row_number, 2).alignment = _LEFT
            sheet.cell(row_number, 12).alignment = _LEFT
            row_number += 1

    sheet.title = project_name[:31]
    workbook.properties.title = f"F7项目任务进度表-{project_name}"
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def export_f7_project_xlsx(
    client: Any, project_code: str, template_path: str | Path | None = None
) -> dict[str, Any]:
    """Return one auditable project export; legacy template paths are ignored."""
    project = fetch_f7_project_for_export(client, project_code)
    data = build_f7_workbook(project, template_path)
    return {
        "projectCode": str(project["project_name"]),
        "sourceInstanceId": str(project.get("source_instance_id") or ""),
        "taskCount": len(project.get("all_tasks") or []),
        "skippedRowCount": len(project.get("skipped_rows") or []),
        "fileName": f"F7-{project['project_name']}.xlsx",
        "xlsx": data,
    }
