"""Small, transport-independent command parser for the DingTalk robot."""
from __future__ import annotations

import re
from dataclasses import dataclass

from gantt.f7_export import _validate_project_code


@dataclass(frozen=True)
class F7ExportCommand:
    """A request to export exactly one F7 project."""

    project_code: str


@dataclass(frozen=True)
class GanttExportCommand:
    """A request to export exactly one project's interactive Gantt chart."""

    project_code: str


_COMMAND_PATTERN = re.compile(r"^(?:导出F7|F7导出)(?:\s+(.+))?$", re.IGNORECASE)
_GANTT_COMMAND_PATTERN = re.compile(r"^(?:导出甘特图|甘特图导出)(?:\s+(.+))?$")


def _single_project_argument(argument: str) -> str:
    """Validate one project-code argument shared by both export commands."""
    argument = str(argument or "").strip()
    if not argument:
        raise ValueError("Exactly one project code is required; one project only.")
    if any(separator in argument for separator in (",", "，", "、", "\n", "\r", "\t", " ")):
        raise ValueError("Exactly one project code is required; one project only.")
    if argument.lower() in {"all", "*"} or argument in {"全部", "所有"}:
        raise ValueError("Exporting all projects is not supported; specify one project code.")
    try:
        return _validate_project_code(argument)
    except ValueError as exc:
        raise ValueError("Exactly one project code is required; one project only.") from exc


def is_f7_export_attempt(text: str) -> bool:
    """Identify likely F7 export input so malformed commands receive help."""
    value = str(text or "").strip().upper()
    return "F7" in value and "导出" in value


def parse_f7_export_command(text: str) -> F7ExportCommand | None:
    """Parse ``导出F7 PROJECT`` and reject all-project or multi-project input."""
    match = _COMMAND_PATTERN.fullmatch(str(text or "").strip())
    if not match:
        return None
    return F7ExportCommand(_single_project_argument(match.group(1)))


def is_gantt_export_attempt(text: str) -> bool:
    """Identify likely Gantt export input so malformed commands receive help."""
    value = str(text or "").strip()
    return "甘特" in value and "导出" in value


def parse_gantt_export_command(text: str) -> GanttExportCommand | None:
    """Parse ``导出甘特图 PROJECT`` and reject all-project or multi-project input."""
    match = _GANTT_COMMAND_PATTERN.fullmatch(str(text or "").strip())
    if not match:
        return None
    return GanttExportCommand(_single_project_argument(match.group(1)))
