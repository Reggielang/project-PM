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
MILESTONE_LABELS = {
    "formulation": "处方工艺",
    "nonclinical": "非临床研究",
    "clinical": "临床研究",
    "validation": "工艺验证",
    "registration": "注册申报",
    "supplement": "发补回复",
    "approval": "产品获批",
}
HEALTH_ORDER = ("GREEN", "YELLOW", "RED", "UNKNOWN")


def _json_value(value):
    """Convert database values to browser-safe JSON primitives."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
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


def _text(value):
    """Normalize values that are displayed as labels or grouping keys."""
    if value is None:
        return ""
    return str(value).strip()


def _number(value):
    """Keep missing financial fields out of totals rather than coercing them into data."""
    if value is None or value == "":
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _is_complete(project):
    """A project is complete only when all seven persisted F1 milestones are complete."""
    milestones = project["milestones"]
    return len(milestones) == len(MILESTONE_ORDER) and all(
        int(item.get("is_completed") or 0) == 1 for item in milestones
    )


def _planning_stage(project):
    """Return the F1 planning stage used by the light rail and stage board."""
    milestones = project["milestones"]
    current = next((item for item in milestones if int(item.get("is_current") or 0) == 1), None)
    completed_count = sum(int(item.get("is_completed") or 0) == 1 for item in milestones)
    if current:
        code = current.get("milestone_code")
        return {
            "code": code,
            "name": current.get("milestone_name") or MILESTONE_LABELS.get(code, "计划里程碑"),
            "completedCount": completed_count,
            "totalCount": len(milestones),
            "progressPercent": round(completed_count / len(milestones) * 100) if milestones else 0,
            "isCompleted": False,
        }
    if _is_complete(project):
        approval = next((item for item in milestones if item.get("milestone_code") == "approval"), {})
        return {
            "code": "approval",
            "name": approval.get("milestone_name") or MILESTONE_LABELS["approval"],
            "completedCount": completed_count,
            "totalCount": len(milestones),
            "progressPercent": 100,
            "isCompleted": True,
        }
    return {
        "code": None,
        "name": "计划里程碑未识别",
        "completedCount": completed_count,
        "totalCount": len(milestones),
        "progressPercent": round(completed_count / len(milestones) * 100) if milestones else 0,
        "isCompleted": False,
    }


def _stage_orbit(projects):
    """Summarize the seven F1 plan milestones without remapping project statuses."""
    names = dict(MILESTONE_LABELS)
    counts = {code: 0 for code in MILESTONE_ORDER}
    unclassified = 0
    for project in projects:
        for milestone in project["milestones"]:
            code = milestone.get("milestone_code")
            if code in names and _text(milestone.get("milestone_name")):
                names[code] = milestone["milestone_name"]
        code = project["planningStage"]["code"]
        if code in counts:
            counts[code] += 1
        else:
            unclassified += 1
    return [
        {"code": code, "name": names[code], "projectCount": counts[code]}
        for code in MILESTONE_ORDER
    ], unclassified


def _cost_summary(projects):
    """Aggregate only F1-approved budgets and exact-project-code F3 actual usage."""
    budget = sum(_number(project.get("approved_budget_yuan")) for project in projects)
    actual = sum(_number(project.get("actual_usage_yuan")) for project in projects)
    overspend = sum(_number(project.get("overspend_yuan")) for project in projects)
    groups = {}
    for project in projects:
        project_type = _text(project.get("project_type")) or "项目类型未配置"
        item = groups.setdefault(project_type, {
            "projectType": project_type,
            "projectCount": 0,
            "budgetYuan": 0.0,
            "actualYuan": 0.0,
            "overspendYuan": 0.0,
        })
        item["projectCount"] += 1
        item["budgetYuan"] += _number(project.get("approved_budget_yuan"))
        item["actualYuan"] += _number(project.get("actual_usage_yuan"))
        item["overspendYuan"] += _number(project.get("overspend_yuan"))
    by_type = []
    for item in groups.values():
        item["usageRate"] = round(item["actualYuan"] / item["budgetYuan"], 4) if item["budgetYuan"] else None
        by_type.append(item)
    by_type.sort(key=lambda item: (-item["actualYuan"], item["projectType"]))
    top_overspend = sorted(
        ({
            "project_code": project.get("project_code"),
            "project_name": project.get("project_name"),
            "project_type": project.get("project_type"),
            "project_status": project.get("project_status"),
            "owner_name": project.get("owner_name"),
            "health": project.get("health"),
            "budget_usage_rate": project.get("budget_usage_rate"),
            "overspend_yuan": _number(project.get("overspend_yuan")),
        } for project in projects if _number(project.get("overspend_yuan")) > 0),
        key=lambda item: (-item["overspend_yuan"], _text(item["project_code"])),
    )[:10]
    return {
        "budgetYuan": budget,
        "actualYuan": actual,
        "overspendYuan": overspend,
        "usageRate": round(actual / budget, 4) if budget else None,
        "riskProjectCount": sum(project.get("health") in {"YELLOW", "RED"} for project in projects),
        "byType": by_type,
        "topOverspend": top_overspend,
    }


def _people_summary(projects):
    """按 F1 三类专业人员统计项目覆盖，不虚构人员产能或工时。"""
    members = {}
    departments = {}
    missing_owner_count = 0
    missing_personnel_count = 0
    missing_department_count = 0
    for project in projects:
        owner_name = _text(project.get("owner_name"))
        department_name = _text(project.get("department_name"))
        if not owner_name:
            missing_owner_count += 1
        if not department_name:
            missing_department_count += 1
            department_name = "负责科室未配置"
        member_names = {
            name.strip() for name in (_text(project.get("team_member_names")) or "").split("、")
            if name.strip()
        }
        if not member_names:
            missing_personnel_count += 1
        for member_name in member_names:
            member = members.setdefault(member_name, {
                "memberName": member_name,
                "departments": set(),
                "projectCount": 0,
                "activeProjectCount": 0,
                "riskProjectCount": 0,
            })
            member["departments"].add(department_name)
            member["projectCount"] += 1
            member["activeProjectCount"] += int(not project["planningStage"]["isCompleted"])
            member["riskProjectCount"] += int(project.get("health") in {"YELLOW", "RED"})
        department = departments.setdefault(department_name, {
            "departmentName": department_name,
            "members": set(),
            "projectCount": 0,
            "activeProjectCount": 0,
            "riskProjectCount": 0,
        })
        department["members"].update(member_names)
        department["projectCount"] += 1
        department["activeProjectCount"] += int(not project["planningStage"]["isCompleted"])
        department["riskProjectCount"] += int(project.get("health") in {"YELLOW", "RED"})
    member_rows = [{
        "memberName": row["memberName"],
        "departmentName": "、".join(sorted(row["departments"])),
        "projectCount": row["projectCount"],
        "activeProjectCount": row["activeProjectCount"],
        "riskProjectCount": row["riskProjectCount"],
    } for row in members.values()]
    member_rows.sort(key=lambda row: (-row["projectCount"], -row["riskProjectCount"], row["memberName"]))
    department_rows = [{
        "departmentName": row["departmentName"],
        "memberCount": len(row["members"]),
        "projectCount": row["projectCount"],
        "activeProjectCount": row["activeProjectCount"],
        "riskProjectCount": row["riskProjectCount"],
    } for row in departments.values()]
    department_rows.sort(key=lambda row: (-row["projectCount"], row["departmentName"]))
    return {
        "memberRows": member_rows,
        "departmentRows": department_rows,
        "missingOwnerProjectCount": missing_owner_count,
        "missingPersonnelProjectCount": missing_personnel_count,
        "missingDepartmentProjectCount": missing_department_count,
    }


def _empty_payload(served_at):
    """Keep the server-rendered template safe when no published snapshot exists."""
    return {
        "available": False,
        "servedAt": served_at,
        "projectCount": 0,
        "sync": {},
        "projects": [],
        "overview": {
            "stageOrbit": [{"code": code, "name": MILESTONE_LABELS[code], "projectCount": 0} for code in MILESTONE_ORDER],
            "stageUnclassifiedProjectCount": 0,
            "stageCompletion": {"completedProjectCount": 0, "activeProjectCount": 0, "rate": None},
            "health": {"costCounts": {key: 0 for key in HEALTH_ORDER}, "progressRagAvailable": False},
        },
        "cost": _cost_summary([]),
        "people": _people_summary([]),
    }


def build_pipeline_payload(snapshot, served_at):
    """Build one display-only, source-traceable payload from an immutable MySQL snapshot."""
    if not snapshot:
        return _empty_payload(served_at)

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
        row["planningStage"] = _planning_stage(row)
        projects.append(row)

    stage_orbit, unclassified = _stage_orbit(projects)
    completed_project_count = sum(project["planningStage"]["isCompleted"] for project in projects)
    health_counts = {key: 0 for key in HEALTH_ORDER}
    for project in projects:
        health = project.get("health")
        health_counts[health if health in health_counts else "UNKNOWN"] += 1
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
        "overview": {
            "stageOrbit": stage_orbit,
            "stageUnclassifiedProjectCount": unclassified,
            "stageCompletion": {
                "completedProjectCount": completed_project_count,
                "activeProjectCount": len(projects) - completed_project_count,
                "rate": round(completed_project_count / len(projects), 4) if projects else None,
            },
            "health": {
                "costCounts": health_counts,
                "progressRagAvailable": False,
            },
        },
        "cost": _cost_summary(projects),
        "people": _people_summary(projects),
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
