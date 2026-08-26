"""Export one current F7 project into the business Excel layout."""
from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from pathlib import Path
import re
from typing import Any, Mapping

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from gantt.f7 import F7_FORM_UUID, normalize_f7_instance


_PROJECT_CODE_PATTERN = re.compile(r"^[^\\/:*?\"<>|\r\n]{1,100}$")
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


def fetch_f7_project_for_export(client: Any, project_code: str) -> dict[str, Any]:
    """Read exactly one F7 instance by linked project code for export."""
    selected = _validate_project_code(project_code)
    schema_items = client.fetch_definition(F7_FORM_UUID).get("result") or []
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


def build_f7_workbook(project: Mapping[str, Any], template_path: str | Path | None = None) -> bytes:
    """Build one F7 workbook in the fixed business layout.

    ``template_path`` remains accepted for legacy callers but is intentionally ignored.
    """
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
