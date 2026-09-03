"""Server-rendered interactive R&D pipeline dashboard."""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from html import escape
from pathlib import Path

from stage_resolution import is_raw_material_project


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


def _is_active_by_status(project):
    """Use the dedicated F1 business status for active-project counts."""
    return _text(project.get("project_status")) not in {"已获批", "已备案", "已完成"}


def _status_completion(projects):
    """Calculate completion for one independent F1 status domain."""
    completed_statuses = {"已获批", "已备案", "已完成"}
    total = len(projects)
    completed = sum(_text(project.get("project_status")) in completed_statuses for project in projects)
    return {
        "projectCount": total,
        "completedProjectCount": completed,
        "activeProjectCount": total - completed,
        "rate": round(completed / total, 4) if total else None,
    }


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


def _stage_bars(projects):
    """Group current F1 business stages by the two independent domains."""
    groups = {"制剂": {}, "原料药/辅料": {}}
    for project in projects:
        domain = "原料药/辅料" if is_raw_material_project(project.get("project_type")) else "制剂"
        stage = _text(project.get("project_status")) or "阶段未填写"
        groups.setdefault(domain, {})[stage] = groups.setdefault(domain, {}).get(stage, 0) + 1
    return {
        domain: [
            {"stageName": stage, "projectCount": count}
            for stage, count in sorted(values.items(), key=lambda item: (-item[1], item[0]))
        ]
        for domain, values in groups.items()
    }


def _cost_summary(projects, annual_costs=None):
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
    annual = []
    for raw in annual_costs or []:
        budget_yuan = _number(raw.get("annual_budget_yuan", raw.get("annual_budget")))
        actual_yuan = _number(raw.get("actual_usage_yuan", raw.get("cumulative_actual_usage")))
        usage_rate = raw.get("usage_rate")
        if usage_rate is None:
            usage_rate = round(actual_yuan / budget_yuan, 4) if budget_yuan else None
        else:
            # MySQL DECIMAL values arrive as Decimal; keep the display payload
            # JSON-native even when the rate was persisted by the DB driver.
            usage_rate = _number(usage_rate)
        annual.append({
            "year": int(raw.get("year")),
            "budgetYuan": budget_yuan,
            "actualYuan": actual_yuan,
            "usageRate": usage_rate,
            "varianceYuan": _number(raw.get("variance_yuan", actual_yuan - budget_yuan)),
        })
    annual.sort(key=lambda item: item["year"])
    return {
        "budgetYuan": budget,
        "actualYuan": actual,
        "overspendYuan": overspend,
        "usageRate": round(actual / budget, 4) if budget else None,
        "riskProjectCount": sum(project.get("health") in {"YELLOW", "RED"} for project in projects),
        "byType": by_type,
        "topOverspend": top_overspend,
        "annual": annual,
    }


def projectMembersForSummary(project):
    """Return the persisted F1 member pairs for stage-level load summaries."""
    names = [name.strip() for name in (_text(project.get("team_member_names")) or "").split("、") if name.strip()]
    ids = _json_list(project.get("team_member_user_ids_json"))
    return [(name, ids[index] if index < len(ids) else None) for index, name in enumerate(names)]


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
            member["activeProjectCount"] += int(_is_active_by_status(project))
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
            department["activeProjectCount"] += int(_is_active_by_status(project))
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
    stage_groups = {}
    for project in projects:
        domain = "原料药/辅料" if is_raw_material_project(project.get("project_type")) else "制剂"
        stage = _text(project.get("project_status")) or "阶段未填写"
        key = (domain, stage)
        group = stage_groups.setdefault(key, {"stageDomain": domain, "stageName": stage, "projectCount": 0, "members": set()})
        group["projectCount"] += 1
        for name, user_id in projectMembersForSummary(project):
            group["members"].add(f"userid:{user_id}" if user_id else f"name:{name}")
    stage_rows = [{
        "stageDomain": row["stageDomain"], "stageName": row["stageName"],
        "projectCount": row["projectCount"], "memberCount": len(row["members"]),
    } for row in stage_groups.values()]
    stage_rows.sort(key=lambda row: (row["stageDomain"], -row["projectCount"], row["stageName"]))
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
        "stageRows": stage_rows,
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
            "stageCompletion": {
                "completedProjectCount": 0, "activeProjectCount": 0, "rate": None,
                "source": "F1 当前项目阶段",
                "byDomain": {"制剂": _status_completion([]), "原料药/辅料": _status_completion([])},
            },
            "health": {"costCounts": {key: 0 for key in HEALTH_ORDER}, "progressRagAvailable": False},
            "stageBars": {"制剂": [], "原料药/辅料": []},
            "metrics": {"approvedProjectCount": 0, "activeProjectCount": 0, "progressRedProjectCount": None},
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
        rows.sort(key=lambda row: (order.get(row.get("milestone_code"), len(order)), _text(row.get("milestone_code"))))

    projects = []
    for raw in snapshot.get("projects", []):
        row = _json_row(raw)
        row["milestones"] = milestones_by_project.get(row.get("project_code"), [])
        row["planningStage"] = _planning_stage(row)
        projects.append(row)

    stage_orbit, unclassified = _stage_orbit(projects)
    health_counts = {key: 0 for key in HEALTH_ORDER}
    for project in projects:
        health = project.get("health")
        health_counts[health if health in health_counts else "UNKNOWN"] += 1
    formulation_projects = [project for project in projects if not is_raw_material_project(project.get("project_type"))]
    raw_material_projects = [project for project in projects if is_raw_material_project(project.get("project_type"))]
    formulation_completion = _status_completion(formulation_projects)
    raw_material_completion = _status_completion(raw_material_projects)
    overall_completion = _status_completion(projects)
    # Keep the historical top-level fields as the formulation-domain values;
    # callers that need both independent domains should read ``byDomain``.
    approved_count = formulation_completion["completedProjectCount"]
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
                "completedProjectCount": approved_count,
                "activeProjectCount": formulation_completion["activeProjectCount"],
                "rate": formulation_completion["rate"],
                "source": "F1 当前项目阶段",
                "byDomain": {
                    "制剂": formulation_completion,
                    "原料药/辅料": raw_material_completion,
                },
            },
            "health": {
                "costCounts": health_counts,
                "progressRagAvailable": False,
            },
            "stageBars": _stage_bars(projects),
            "metrics": {
                "approvedProjectCount": overall_completion["completedProjectCount"],
                "activeProjectCount": overall_completion["activeProjectCount"],
                "progressRedProjectCount": None,
            },
        },
        "cost": _cost_summary(projects, snapshot.get("annual_costs", [])),
        "people": _people_summary(projects, person_rows),
        "issues": _followup_payload(snapshot.get("issues", []), served_at, kind="issue"),
        "risks": _followup_payload(snapshot.get("risks", []), served_at, kind="risk"),
    }


def render_pipeline_page(snapshot, served_at, principal=None):
    """Render the dashboard without allowing source text to close its script tag."""
    display_payload = build_pipeline_payload(snapshot, served_at)
    if principal is not None:
        display_payload["viewer"] = {
            "userId": principal.user_id,
            "displayName": principal.display_name,
        }
    payload = json.dumps(
        display_payload,
        ensure_ascii=False,
        separators=(",", ":"),
        # Keep the page available during mixed-version deployments where a
        # newly added snapshot column may still contain a Decimal/date value.
        default=_json_value,
    )
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e")
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    return template.replace("__PIPELINE_PAYLOAD__", payload)


def render_pipeline_auth_page(client_id, corp_id):
    """Render a data-free shell that obtains a DingTalk H5 auth code."""
    auth_config = json.dumps(
        {"clientId": str(client_id or ""), "corpId": str(corp_id or "")},
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("<", "\\u003c").replace(">", "\\u003e")
    return f'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>研发管线项目管理驾驶舱 - 钉钉登录</title>
  <style>
    :root {{ color-scheme: light; font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; background: #eef7ff; color: #102544; }}
    main {{ width: min(440px, calc(100vw - 32px)); padding: 34px 30px; border: 1px solid #d9e6f4; border-radius: 16px; background: #fff; box-shadow: 0 16px 40px rgba(38,89,145,.1); text-align: center; }}
    .mark {{ display: grid; place-items: center; width: 44px; height: 44px; margin: 0 auto 16px; border-radius: 12px; background: #2f6fed; color: #fff; font-weight: 800; }}
    h1 {{ margin: 0; font-size: 21px; }}
    p {{ margin: 10px 0 0; color: #6680a3; line-height: 1.7; font-size: 13px; }}
    button {{ margin-top: 22px; padding: 10px 18px; border: 0; border-radius: 9px; background: #1677ff; color: #fff; font: inherit; cursor: pointer; }}
    button:disabled {{ cursor: not-allowed; opacity: .55; }}
    a {{ display: inline-block; margin-top: 14px; color: #1768c8; font-size: 12px; text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    #auth-status {{ min-height: 22px; margin-top: 14px; color: #b33b45; font-size: 12px; }}
    .hint {{ margin-top: 18px; padding-top: 14px; border-top: 1px solid #edf2f8; color: #8494a8; font-size: 11px; }}
  </style>
</head>
<body>
  <main data-page="pipeline-auth">
    <div class="mark" aria-hidden="true">PM</div>
    <h1>研发管线项目管理驾驶舱</h1>
    <p>请从钉钉工作台打开本应用；普通浏览器可使用钉钉账号登录。</p>
    <button id="dingtalk-login" type="button">钉钉免登</button>
    <a href="/auth/dingtalk/start">普通浏览器使用钉钉登录</a>
    <div id="auth-status" role="status" aria-live="polite"></div>
    <div class="hint">页面只向已在“后台推送人ID”表单配置 <code>dashboard</code> 类型的人员开放。</div>
  </main>
  <script src="https://g.alicdn.com/dingding/dingtalk-jsapi/2.15.1/dingtalk.open.js"></script>
  <script>
    const authConfig = {auth_config};
    const button = document.getElementById('dingtalk-login');
    const status = document.getElementById('auth-status');
    const setStatus = (message) => {{ status.textContent = message || ''; }};
    const fail = (message) => {{ button.disabled = false; setStatus(message || '钉钉免登失败，请重试。'); }};
    const complete = async (result) => {{
      const code = result && (result.code || result.authCode);
      if (!code) {{ fail('未获取到钉钉授权码，请从钉钉工作台重新打开。'); return; }}
      button.disabled = true;
      setStatus('正在验证当前人员权限…');
      try {{
        const response = await fetch('/auth/dingtalk/login', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          credentials: 'same-origin',
          body: JSON.stringify({{ authCode: code }})
        }});
        if (!response.ok) {{
          const payload = await response.json().catch(() => ({{}}));
          throw new Error(payload.detail || '当前人员没有驾驶舱访问权限。');
        }}
        window.location.replace('/pipeline');
      }} catch (error) {{ fail(error.message); }}
    }};
    const invokeRequestCode = (dingtalk) => {{
      const legacy = dingtalk.runtime && dingtalk.runtime.permission && dingtalk.runtime.permission.requestAuthCode;
      const modern = dingtalk.requestAuthCode;
      const api = legacy || modern;
      if (!api) {{ fail('当前钉钉版本不支持免登，请升级钉钉后重试。'); return; }}
      button.disabled = true;
      setStatus('正在获取钉钉身份…');
      const options = {{
        clientId: authConfig.clientId,
        corpId: authConfig.corpId,
        onSuccess: complete,
        success: complete,
        onFail: fail,
        fail: fail
      }};
      try {{ api.call(legacy ? dingtalk.runtime.permission : dingtalk, options); }}
      catch (error) {{ fail(error.message); }}
    }};
    const requestCode = () => {{
      if (!authConfig.clientId || !authConfig.corpId) {{ fail('服务端尚未配置钉钉 Client ID 或 CorpId。'); return; }}
      const dingtalk = window.dd;
      if (!dingtalk) {{ window.location.assign('/auth/dingtalk/start'); return; }}
      if (typeof dingtalk.ready === 'function') dingtalk.ready(() => invokeRequestCode(dingtalk));
      else invokeRequestCode(dingtalk);
    }};
    button.addEventListener('click', requestCode);
    if (window.dd) requestCode();
  </script>
</body>
</html>'''


def render_pipeline_denied_page(display_name=""):
    """Render a safe permission-denied response without snapshot data."""
    name = escape(str(display_name or "").strip())
    greeting = f"当前人员：{name}。" if name else ""
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>无驾驶舱访问权限</title><style>
body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#eef7ff;color:#102544;font-family:"Microsoft YaHei UI","Microsoft YaHei",sans-serif}}
main{{width:min(440px,calc(100vw - 32px));padding:32px;border:1px solid #f0d3d6;border-radius:16px;background:#fff;text-align:center;box-shadow:0 16px 40px rgba(145,38,50,.08)}}
h1{{margin:0;font-size:21px}}p{{margin:12px 0 0;color:#6680a3;line-height:1.7;font-size:13px}}
</style></head><body><main data-page="pipeline-denied"><h1>暂无驾驶舱访问权限</h1><p>{greeting}请联系管理员在“后台推送人ID”表单中添加类型为 <code>dashboard</code> 的授权记录。</p></main></body></html>'''
