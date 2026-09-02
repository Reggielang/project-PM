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
ISSUE_CLOSED_STATUSES = {"已闭环", "已解决", "已完成", "已关闭"}
RISK_CLOSED_STATUSES = {"已整改", "已整改完成", "整改完成", "已闭环", "已解决", "已完成", "已关闭"}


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


def _person_directory_map(rows):
    """Index the persisted DingTalk directory snapshot by opaque ``userid``."""
    result = {}
    for row in rows or []:
        user_id = _text(row.get("user_id"))
        if user_id:
            result[user_id] = row
    return result


def _json_list(value):
    """Read a JSON list from a snapshot column while tolerating old rows."""
    if isinstance(value, list):
        return value
    if not isinstance(value, str) or not value.strip():
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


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


def _people_summary(projects, person_rows=None):
    """按 F1 三类专业人员统计项目覆盖，并使用 DingTalk 实际所属科室。"""
    members = {}
    departments = {}
    missing_owner_count = 0
    missing_owner_department_count = 0
    missing_personnel_count = 0
    missing_department_count = 0
    directory = _person_directory_map(person_rows)
    # A missing ``persons`` key means a historical snapshot from before userid
    # persistence.  It may retain the old project-department fallback; new
    # snapshots always pass a list and therefore never mix the two semantics.
    legacy_department_fallback = person_rows is None
    missing_member_department_keys = set()
    missing_member_user_id_keys = set()
    for project in projects:
        owner_name = _text(project.get("owner_name"))
        owner_user_id = _text(project.get("owner_user_id"))
        owner_department_name = _text(project.get("owner_department_name"))
        department_name = _text(project.get("department_name"))
        if not owner_name:
            missing_owner_count += 1
        if not legacy_department_fallback and (not owner_user_id or not owner_department_name):
            missing_owner_department_count += 1
        if not department_name:
            missing_department_count += 1
            department_name = "负责科室未配置"
        # Keep the normalized name order aligned with the persisted userid JSON.
        # Deduplicating names here would shift IDs when two different DingTalk
        # users happen to share the same display name.
        member_names = [
            name.strip() for name in (_text(project.get("team_member_names")) or "").split("、")
            if name.strip()
        ]
        if not member_names:
            missing_personnel_count += 1
        member_user_ids = _json_list(project.get("team_member_user_ids_json"))
        member_pairs = list(zip(member_names, member_user_ids)) if member_user_ids else [
            (name, None) for name in member_names
        ]
        # Preserve the source's names when IDs are aligned; legacy snapshots
        # without IDs intentionally use the explicit "待匹配" label.
        if member_user_ids and len(member_user_ids) != len(member_names):
            member_pairs = [(name, None) for name in member_names]
        project_departments = set()
        project_members_by_department = {}
        for member_name, user_id in member_pairs:
            user_id = _text(user_id) or None
            member_key = f"userid:{user_id}" if user_id else f"name:{member_name}"
            member = members.setdefault(member_key, {
                "memberName": member_name,
                "memberUserId": user_id,
                "departments": set(),
                "projectCount": 0,
                "activeProjectCount": 0,
                "riskProjectCount": 0,
            })
            directory_row = directory.get(_text(user_id)) if user_id else None
            if directory_row and _text(directory_row.get("department_name")):
                member_department = _text(directory_row.get("department_name"))
            elif legacy_department_fallback:
                member_department = department_name
            else:
                member_department = "人员科室待匹配"
                missing_member_department_keys.add(member_key)
            if not user_id and not legacy_department_fallback:
                missing_member_user_id_keys.add(member_key)
            member["departments"].add(member_department)
            project_departments.add(member_department)
            project_members_by_department.setdefault(member_department, set()).add(member_name)
            member["projectCount"] += 1
            member["activeProjectCount"] += int(not project["planningStage"]["isCompleted"])
            member["riskProjectCount"] += int(project.get("health") in {"YELLOW", "RED"})
        for member_department in project_departments:
            department = departments.setdefault(member_department, {
                "departmentName": member_department,
                "members": set(),
                "projectCount": 0,
                "activeProjectCount": 0,
                "riskProjectCount": 0,
            })
            department["members"].update(project_members_by_department.get(member_department, set()))
            department["projectCount"] += 1
            department["activeProjectCount"] += int(not project["planningStage"]["isCompleted"])
            department["riskProjectCount"] += int(project.get("health") in {"YELLOW", "RED"})
    member_rows = [{
        "memberName": row["memberName"],
        "memberUserId": row["memberUserId"],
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
        "missingOwnerDepartmentProjectCount": missing_owner_department_count,
        "missingPersonnelProjectCount": missing_personnel_count,
        "missingDepartmentProjectCount": missing_department_count,
        "missingMemberDepartmentCount": len(missing_member_department_keys),
        "missingMemberUserIdCount": len(missing_member_user_id_keys),
        "directoryUserCount": len(directory),
    }


def _as_date(value):
    """Read the date part of a persisted value without treating bad text as a date."""
    text = _text(value)
    try:
        return date.fromisoformat(text[:10]) if len(text) >= 10 else None
    except ValueError:
        return None


def _followup_payload(rows, served_at, *, kind):
    """Apply the agreed status-and-date closure rule for F8/F9 display rows."""
    as_of = _as_date(served_at) or date.today()
    closed_statuses = ISSUE_CLOSED_STATUSES if kind == "issue" else RISK_CLOSED_STATUSES
    output = []
    for raw in rows or []:
        row = _json_row(raw)
        source_status = _text(row.get("status"))
        planned_close_at = _as_date(row.get("planned_close_at"))
        closed_at = _as_date(row.get("closed_at"))
        status_is_closed = source_status in closed_statuses
        is_closed = status_is_closed and closed_at is not None
        status_date_mismatch = status_is_closed != (closed_at is not None)
        is_overdue = not is_closed and planned_close_at is not None and planned_close_at < as_of
        overdue_days = (as_of - planned_close_at).days if is_overdue else 0
        row.update({
            "sourceStatus": source_status or "待处理",
            "computedStatus": source_status if is_closed else ("已逾期" if is_overdue else (source_status or "待处理")),
            "isClosed": is_closed,
            "isOverdue": is_overdue,
            "overdueDays": overdue_days,
            "statusDateMismatch": status_date_mismatch,
            "onTimeClosed": is_closed and planned_close_at is not None and closed_at <= planned_close_at,
        })
        output.append(row)
    output.sort(key=lambda row: (
        not row["isOverdue"], not row["statusDateMismatch"], not row["isClosed"],
        _number(row.get("priority_order")) if row.get("priority_order") is not None else float("inf"),
        _text(row.get("planned_close_at")), _text(row.get("reported_at")),
    ))
    closed_with_plan = [row for row in output if row["isClosed"] and _as_date(row.get("planned_close_at"))]
    return {
        "rows": output,
        "summary": {
            "total": len(output),
            "closed": sum(row["isClosed"] for row in output),
            "open": sum(not row["isClosed"] for row in output),
            "overdue": sum(row["isOverdue"] for row in output),
            "statusDateMismatch": sum(row["statusDateMismatch"] for row in output),
            "onTimeRate": round(sum(row["onTimeClosed"] for row in closed_with_plan) / len(closed_with_plan), 4) if closed_with_plan else None,
            "highRisk": sum("高" in _text(row.get("risk_level")) or "重大" in _text(row.get("risk_level")) for row in output) if kind == "risk" else 0,
        },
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
        "issues": _followup_payload([], served_at, kind="issue"),
        "risks": _followup_payload([], served_at, kind="risk"),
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
    person_rows = snapshot.get("persons") if "persons" in snapshot else None
    # A snapshot created before userid persistence has an empty person table
    # after migration.  Keep its historical department fallback until the
    # first refresh writes the new quality marker and directory rows.
    if person_rows == [] and "person_user_id_count" not in _quality(run.get("quality_json")):
        person_rows = None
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
                "F8": run.get("f8_row_count", 0),
                "F9": run.get("f9_row_count", 0),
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
        "people": _people_summary(projects, person_rows),
        "issues": _followup_payload(snapshot.get("issues", []), served_at, kind="issue"),
        "risks": _followup_payload(snapshot.get("risks", []), served_at, kind="risk"),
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
