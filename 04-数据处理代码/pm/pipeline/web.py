"""Server-rendered interactive R&D pipeline dashboard."""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path


TEMPLATE_PATH = Path(__file__).with_name("templates") / "pipeline.html"
MILESTONE_ORDER = (
    "formulation", "nonclinical", "clinical", "validation", "registration", "supplement", "approval",
)


def _json_value(value):
    """Convert database values to browser-safe JSON primitives."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ")
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def _json_row(row):
    return {key: _json_value(value) for key, value in row.items()}


def _quality(value):
    """Treat malformed historic diagnostics as empty rather than breaking the page."""
    if isinstance(value, dict):
        return value
    if not isinstance(value, str):
        return {}
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def build_pipeline_payload(snapshot, served_at):
    """Build a display-only payload from one immutable MySQL snapshot."""
    if not snapshot:
        return {
            "available": False,
            "servedAt": served_at,
            "projectCount": 0,
            "sync": {},
            "projects": [],
        }

    milestones_by_project = {}
    order = {code: index for index, code in enumerate(MILESTONE_ORDER)}
    for raw in snapshot.get("milestones", []):
        row = _json_row(raw)
        milestones_by_project.setdefault(row.get("project_code"), []).append(row)
    for rows in milestones_by_project.values():
        rows.sort(key=lambda row: order.get(row.get("milestone_code"), len(order)))

    projects = []
    for raw in snapshot.get("projects", []):
        row = _json_row(raw)
        row["milestones"] = milestones_by_project.get(row.get("project_code"), [])
        projects.append(row)

    run = _json_row(snapshot.get("run") or {})
    return {
        "available": True,
        "servedAt": served_at,
        "projectCount": len(projects),
        "sync": {
            "id": run.get("sync_id"),
            "sourceReadAt": run.get("source_read_at"),
            "publishedAt": run.get("published_at"),
            "quality": _quality(run.get("quality_json")),
            "sourceRows": {
                "F1": run.get("f1_row_count", 0),
                "F2": run.get("f2_row_count", 0),
                "F3": run.get("f3_row_count", 0),
                "F5": run.get("f5_row_count", 0),
            },
        },
        "projects": projects,
    }


def render_pipeline_page(snapshot, served_at):
    """Render the dashboard without allowing source text to close its script tag."""
    payload = json.dumps(
        build_pipeline_payload(snapshot, served_at),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e")
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    return template.replace("__PIPELINE_PAYLOAD__", payload)
