"""Server-rendered dashboard page and its whitelisted metric payload."""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from pipeline.payload import build_pipeline_payload


TEMPLATE_PATH = Path(__file__).with_name("templates") / "dashboard.html"


def _json_value(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def _rows(tables, name):
    return [
        {key: _json_value(value) for key, value in row.items()}
        for row in tables.get(name, [])
    ]


def _department_display_name(value):
    """Keep the dashboard label at the expected chemical-drug lab level."""
    text = str(value or "未填写").strip()
    leaf = re.split(r"[-－—/／]", text)[-1].strip() or "未填写"
    match = re.fullmatch(r"化学研究(.+室)", leaf)
    return f"化学药物研究{match.group(1)}" if match else leaf


def _number(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _department_rows(tables):
    """Normalize and de-duplicate the existing v3_dept metric rows."""
    merged = {}
    for row in _rows(tables, "v3_dept"):
        label = _department_display_name(row.get("department"))
        candidate = dict(row)
        candidate["department"] = label
        current = merged.get(label)
        if current is None or _number(candidate.get("project_count")) > _number(current.get("project_count")):
            merged[label] = candidate
            continue
        if _number(candidate.get("project_count")) == _number(current.get("project_count")):
            for key in ("unique_owner_count", "projects_per_owner"):
                if _number(candidate.get(key)) > _number(current.get(key)):
                    current[key] = candidate[key]
            if current.get("saturation") != "饱和" and candidate.get("saturation") == "饱和":
                current["saturation"] = candidate["saturation"]
    return sorted(
        merged.values(),
        key=lambda row: (-_number(row.get("project_count")), str(row.get("department", ""))),
    )


def _stage_cost_rows(tables):
    """Aggregate the existing project-cost metrics by project stage."""
    grouped = {}
    for row in _rows(tables, "v4_cost"):
        stage = str(row.get("project_stage") or "未填写").strip() or "未填写"
        domain = str(row.get("stage_domain") or "").strip()
        display_stage = f"{domain}｜{stage}" if domain else stage
        bucket = grouped.setdefault(
            display_stage,
            {
                "project_stage": display_stage,
                "approved_budget": 0.0,
                "cumulative_actual_usage": 0.0,
                "project_count": 0,
            },
        )
        bucket["approved_budget"] += _number(row.get("approved_budget"))
        bucket["cumulative_actual_usage"] += _number(row.get("cumulative_actual_usage"))
        bucket["project_count"] += 1

    for row in grouped.values():
        budget = row["approved_budget"]
        row["budget_usage_rate"] = round(row["cumulative_actual_usage"] / budget, 4) if budget else None
    return sorted(
        grouped.values(),
        key=lambda row: (-_number(row.get("budget_usage_rate")), row["project_stage"]),
    )


def _pipeline_people_for_dashboard(snapshot, served_at):
    """Adapt the pipeline people read model to the legacy dashboard chart keys."""
    if not snapshot:
        return None
    people = build_pipeline_payload(snapshot, served_at).get("people", {})
    departments = []
    for row in people.get("departmentRows", []):
        project_count = _number(row.get("projectCount"))
        member_count = _number(row.get("memberCount"))
        departments.append({
            "department": row.get("departmentName"),
            "project_count": project_count,
            "unique_owner_count": member_count,
            "projects_per_owner": round(project_count / member_count, 4) if member_count else None,
            "saturation": "饱和" if member_count and project_count / member_count > 3 else "正常",
        })
    members = [{
        "member_name": row.get("memberName"),
        "department": row.get("departmentName"),
        "project_count": row.get("projectCount"),
        "active_project_count": row.get("activeProjectCount"),
        "risk_project_count": row.get("riskProjectCount"),
    } for row in people.get("memberRows", [])]
    return {
        "department": departments,
        "member": members,
        "projectTeam": [],
        "quality": people,
    }


def build_dashboard_payload(tables, served_at, pipeline_snapshot=None):
    """Expose only derived dashboard tables to the page, never source forms."""
    kpi_rows = _rows(tables, "kpi_overview")
    pipeline_people = _pipeline_people_for_dashboard(pipeline_snapshot, served_at)
    people = pipeline_people or {
        "department": _department_rows(tables),
        "projectTeam": _rows(tables, "v3_project_team"),
    }
    return {
        "servedAt": served_at,
        "kpi": kpi_rows[0] if kpi_rows else {},
        "project": {
            "stage": _rows(tables, "v1_stage_dist"),
            "rawStage": _rows(tables, "v1_raw_stage_dist"),
            "type": _rows(tables, "v1_type_dist"),
            "category": _rows(tables, "v1_category_top10"),
        },
        "progress": {
            "yearlyTarget": _rows(tables, "v2_yearly_target"),
            "lagList": _rows(tables, "v2_lag_list"),
            "sCurve": _rows(tables, "v2_s_curve"),
            "heatmap": _rows(tables, "v2_heatmap"),
            "forecast": _rows(tables, "v2_roll_forecast"),
        },
        "people": people,
        "cost": {
            "project": _rows(tables, "v4_cost"),
            "stage": _stage_cost_rows(tables),
            "yearly": _rows(tables, "v4_cost_yearly"),
            "alerts": _rows(tables, "v_alert"),
        },
    }


def render_dashboard_page(tables, served_at, pipeline_snapshot=None):
    payload = json.dumps(
        build_dashboard_payload(tables, served_at, pipeline_snapshot),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    # Prevent a database text value from closing the inline script element.
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e")
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    return template.replace("__DASHBOARD_PAYLOAD__", payload)
