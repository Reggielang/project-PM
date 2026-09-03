"""Build a minimal, read-only fact package for Pipeline AI conversations."""
from __future__ import annotations

from collections import Counter
from typing import Any, Mapping, Sequence


MAX_QUESTION_CHARS = 1000
MAX_HISTORY_ROUNDS = 6
MAX_HISTORY_MESSAGES = MAX_HISTORY_ROUNDS * 2
MAX_HISTORY_MESSAGE_CHARS = 2000
MAX_FOLLOWUP_ROWS = 30
MAX_TEXT_CHARS = 500


class AiChatInputError(ValueError):
    """Raised when a browser chat request is outside the supported boundary."""


def _text(value: Any, maximum: int = MAX_TEXT_CHARS) -> str | None:
    if value is None:
        return None
    text = str(value).replace("\r", " ").replace("\n", " ").strip()
    return text[:maximum] if text else None


def _number(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def validate_ai_chat_request(question: str, history: Sequence[Mapping[str, Any]] | None) -> dict[str, Any]:
    """Validate only caller-controlled text before it reaches snapshot/model code."""
    if not isinstance(question, str):
        raise AiChatInputError("问题必须是文本。")
    normalized_question = question.strip()
    if not normalized_question:
        raise AiChatInputError("请输入需要分析的问题。")
    if len(normalized_question) > MAX_QUESTION_CHARS:
        raise AiChatInputError(f"问题不能超过 {MAX_QUESTION_CHARS} 个字符。")
    if history is None:
        history = []
    if not isinstance(history, Sequence) or isinstance(history, (str, bytes)):
        raise AiChatInputError("对话历史格式无效。")
    if len(history) > MAX_HISTORY_MESSAGES:
        raise AiChatInputError(f"对话历史最多保留 {MAX_HISTORY_ROUNDS} 轮。")

    normalized_history = []
    for item in history:
        if not isinstance(item, Mapping):
            raise AiChatInputError("对话历史格式无效。")
        role = item.get("role")
        content = item.get("content")
        if role not in {"user", "assistant"} or not isinstance(content, str):
            raise AiChatInputError("对话历史仅支持用户和助手文本。")
        content = content.strip()
        if not content or len(content) > MAX_HISTORY_MESSAGE_CHARS:
            raise AiChatInputError(f"单条对话历史不能超过 {MAX_HISTORY_MESSAGE_CHARS} 个字符。")
        normalized_history.append({"role": role, "content": content})
    return {"question": normalized_question, "history": normalized_history}


def _intent(question: str, project_codes: list[str]) -> str:
    if project_codes:
        return "project_detail"
    text = question.lower()
    if any(keyword in text for keyword in ("问题", "闭环", "整改")):
        return "issue_summary"
    if any(keyword in text for keyword in ("风险", "预警", "超支", "预算")):
        return "risk_summary"
    if any(keyword in text for keyword in ("人员", "负责人", "谁负责", "科室", "成员")):
        return "person_summary"
    if any(keyword in text for keyword in ("进度", "阶段", "里程碑")):
        return "progress_summary"
    return "overview"


def _project_codes_in_question(question: str, projects: list[Mapping[str, Any]]) -> list[str]:
    return [
        str(project.get("project_code"))
        for project in projects
        if project.get("project_code") and str(project["project_code"]) in question
    ]


def _project_row(project: Mapping[str, Any]) -> dict[str, Any]:
    stage = project.get("planningStage") or {}
    return {
        "project_code": _text(project.get("project_code"), 100),
        "project_name": _text(project.get("project_name")),
        "project_type": _text(project.get("project_type"), 100),
        "project_status": _text(project.get("project_status"), 200),
        "planning_stage": {
            "name": _text(stage.get("name"), 100),
            "completed_count": _number(stage.get("completedCount")),
            "total_count": _number(stage.get("totalCount")),
            "progress_percent": _number(stage.get("progressPercent")),
            "is_completed": bool(stage.get("isCompleted")),
        },
        "owner_name": _text(project.get("owner_name"), 200),
        "owner_department_name": _text(
            project.get("owner_department_name") or project.get("department_name"), 500
        ),
        "team_member_names": _text(project.get("team_member_names")),
        "cost": {
            "approved_budget_yuan": _number(project.get("approved_budget_yuan")),
            "actual_usage_yuan": _number(project.get("actual_usage_yuan")),
            "budget_usage_rate": _number(project.get("budget_usage_rate")),
            "overspend_yuan": _number(project.get("overspend_yuan")),
            "health": _text(project.get("health"), 20),
            "health_reason": _text(project.get("health_reason")),
        },
        "latest_update": {
            "period": _text(project.get("latest_update_period"), 100),
            "stage_update": _text(project.get("latest_stage_update")),
            "next_milestone": _text(project.get("latest_next_milestone")),
            "corrective_action": _text(project.get("latest_corrective_action")),
        },
    }


def _followup_row(row: Mapping[str, Any], *, kind: str) -> dict[str, Any]:
    type_field = "issue_type" if kind == "issue" else "risk_type"
    result = {
        "project_code": _text(row.get("project_code"), 100),
        "project_name": _text(row.get("project_name")),
        type_field: _text(row.get(type_field), 200),
        "description": _text(row.get("description")),
        "risk_level": _text(row.get("risk_level"), 100) if kind == "risk" else None,
        "owner_name": _text(row.get("owner_name"), 200),
        "department_name": _text(row.get("department_name"), 500),
        "status": _text(row.get("sourceStatus") or row.get("status"), 200),
        "computed_status": _text(row.get("computedStatus"), 200),
        "reported_at": _text(row.get("reported_at"), 40),
        "planned_close_at": _text(row.get("planned_close_at"), 40),
        "closed_at": _text(row.get("closed_at"), 40),
        "is_closed": bool(row.get("isClosed")),
        "is_overdue": bool(row.get("isOverdue")),
        "overdue_days": _number(row.get("overdueDays")),
        "status_date_mismatch": bool(row.get("statusDateMismatch")),
        "outcome": _text(row.get("outcome")),
    }
    if kind == "issue":
        result["priority_order"] = _number(row.get("priority_order"))
    return result


def _overview(display: Mapping[str, Any]) -> dict[str, Any]:
    stage_completion = (display.get("overview") or {}).get("stageCompletion") or {}
    health = (display.get("overview") or {}).get("health") or {}
    cost = display.get("cost") or {}
    return {
        "projectCount": int(display.get("projectCount") or 0),
        "stageOrbit": (display.get("overview") or {}).get("stageOrbit") or [],
        "stageCompletion": {
            "completedProjectCount": int(stage_completion.get("completedProjectCount") or 0),
            "activeProjectCount": int(stage_completion.get("activeProjectCount") or 0),
            "rate": _number(stage_completion.get("rate")),
            "byDomain": stage_completion.get("byDomain") or {},
            "progressRagAvailable": bool(health.get("progressRagAvailable")),
        },
        "cost": {
            "budgetYuan": _number(cost.get("budgetYuan")),
            "actualYuan": _number(cost.get("actualYuan")),
            "overspendYuan": _number(cost.get("overspendYuan")),
            "usageRate": _number(cost.get("usageRate")),
            "riskProjectCount": int(cost.get("riskProjectCount") or 0),
            "topOverspend": cost.get("topOverspend") or [],
        },
        "costHealthCounts": health.get("costCounts") or {},
    }


def _matching_person_names(question: str, people: Mapping[str, Any]) -> list[str]:
    return [
        str(item.get("memberName"))
        for item in people.get("memberRows") or []
        if item.get("memberName") and str(item["memberName"]) in question
    ]


def _person_projects(projects: list[Mapping[str, Any]], person_names: list[str]) -> list[dict[str, Any]]:
    if not person_names:
        return []
    selected = []
    for project in projects:
        team_names = str(project.get("team_member_names") or "").split("、")
        owner_name = str(project.get("owner_name") or "")
        if any(name == owner_name or name in team_names for name in person_names):
            selected.append(_project_row(project))
    return selected


def _facts_cards(display: Mapping[str, Any]) -> list[dict[str, str]]:
    issues = (display.get("issues") or {}).get("summary") or {}
    risks = (display.get("risks") or {}).get("summary") or {}
    cost = display.get("cost") or {}
    return [
        {"label": "项目总数", "value": f"{int(display.get('projectCount') or 0)} 项"},
        {"label": "成本风险项目", "value": f"{int(cost.get('riskProjectCount') or 0)} 项"},
        {"label": "待闭环问题", "value": f"{int(issues.get('open') or 0)} 条"},
        {"label": "高风险事项", "value": f"{int(risks.get('highRisk') or 0)} 条"},
    ]


def build_ai_context(
    display_payload: Mapping[str, Any], question: str, *, project_code: str | None = None
) -> dict[str, Any]:
    """Select only the minimal current-snapshot facts required for a chat answer."""
    if not isinstance(display_payload, Mapping) or not display_payload.get("available"):
        raise AiChatInputError("当前没有已发布的数据快照，请先刷新驾驶舱。")
    projects = list(display_payload.get("projects") or [])
    known_codes = {str(row.get("project_code")) for row in projects if row.get("project_code")}
    requested_code = _text(project_code, 100)
    if project_code is not None and not requested_code:
        raise AiChatInputError("项目代码不能为空。")
    if requested_code and requested_code not in known_codes:
        raise AiChatInputError("项目代码不在当前 F1 项目清单中。")
    project_codes = [requested_code] if requested_code else _project_codes_in_question(question, projects)
    intent = _intent(question, project_codes)
    selected_projects = [row for row in projects if row.get("project_code") in set(project_codes)]
    issues = (display_payload.get("issues") or {}).get("rows") or []
    risks = (display_payload.get("risks") or {}).get("rows") or []
    people = display_payload.get("people") or {}
    person_names = _matching_person_names(question, people) if intent == "person_summary" else []
    source_tables = {"pipeline_sync_runs", "pipeline_project_snapshots"}
    facts: dict[str, Any] = {"overview": _overview(display_payload)}
    limitations = [
        "项目代码仅按宜搭 F1 项目清单精确匹配。",
        "进度只展示宜搭 F1 计划节点；当前宜搭表单数据没有整体计划与实际日期口径，不能据此判断整体进度风险。",
    ]

    if intent == "project_detail":
        facts["projects"] = [_project_row(row) for row in selected_projects]
        facts["issues"] = [
            _followup_row(row, kind="issue") for row in issues
            if row.get("project_code") in project_codes
        ][:MAX_FOLLOWUP_ROWS]
        facts["risks"] = [
            _followup_row(row, kind="risk") for row in risks
            if row.get("project_code") in project_codes
        ][:MAX_FOLLOWUP_ROWS]
        source_tables.update({"pipeline_milestone_snapshots", "pipeline_issue_snapshots", "pipeline_risk_snapshots"})
    elif intent == "issue_summary":
        facts["issues"] = [_followup_row(row, kind="issue") for row in issues[:MAX_FOLLOWUP_ROWS]]
        facts["issueSummary"] = (display_payload.get("issues") or {}).get("summary") or {}
        source_tables.add("pipeline_issue_snapshots")
    elif intent == "risk_summary":
        facts["risks"] = [_followup_row(row, kind="risk") for row in risks[:MAX_FOLLOWUP_ROWS]]
        facts["riskSummary"] = (display_payload.get("risks") or {}).get("summary") or {}
        source_tables.add("pipeline_risk_snapshots")
    elif intent == "person_summary":
        counts = Counter(str(row.get("memberName")) for row in people.get("memberRows") or [] if row.get("memberName"))
        facts["people"] = {
            "members": [
                {
                    "memberName": _text(row.get("memberName"), 200),
                    "departmentName": _text(row.get("departmentName"), 500),
                    "projectCount": int(row.get("projectCount") or 0),
                    "activeProjectCount": int(row.get("activeProjectCount") or 0),
                    "riskProjectCount": int(row.get("riskProjectCount") or 0),
                }
                for row in (people.get("memberRows") or [])[:MAX_FOLLOWUP_ROWS]
            ],
            "departments": (people.get("departmentRows") or [])[:MAX_FOLLOWUP_ROWS],
            "matchedNames": person_names,
            "projects": _person_projects(projects, person_names),
        }
        if any(counts[name] > 1 for name in person_names):
            limitations.append("存在同名人员，不能仅凭姓名确认个人项目范围，请在人员负载页按具体人员查看。")
        source_tables.add("pipeline_person_snapshots")
    elif intent == "progress_summary":
        source_tables.add("pipeline_milestone_snapshots")

    sync = display_payload.get("sync") or {}
    return {
        "snapshot": {
            "syncId": _text(sync.get("id"), 36),
            "dataAsOf": _text(sync.get("publishedAt") or sync.get("sourceReadAt"), 40),
        },
        "scope": {
            "intent": intent,
            "projectCodes": project_codes,
            "personNames": person_names,
            "sourceTables": sorted(source_tables),
        },
        "facts": facts,
        "cards": _facts_cards(display_payload),
        "limitations": limitations,
    }
