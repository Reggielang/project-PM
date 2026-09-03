"""Bounded, read-only snapshot tool agent for Pipeline AI conversations."""
from __future__ import annotations

import json
from typing import Any, Callable, Iterator, Mapping

from pipeline.ai_chat import AI_CHAT_SYSTEM_PROMPT
from reporting.kimi import KimiClient


MAX_TOOL_ROUNDS = 3
TEAM_COUNT_BASIS = "F1 三类项目成员合并去重，不含项目负责人。"
MAX_TEXT_CHARS = 500
MAX_ARG_CHARS = 100

_PROJECT_SORTS = ("team_size", "budget_usage_rate", "overspend_yuan", "stage_progress")


class SnapshotToolError(ValueError):
    """Raised when the model requests a tool outside the read-only whitelist."""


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


def _arg_text(value: Any) -> str | None:
    """Tool arguments accept only short plain text; everything else is rejected."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise SnapshotToolError("工具参数必须是文本。")
    text = value.strip()
    if not text:
        return None
    if len(text) > MAX_ARG_CHARS:
        raise SnapshotToolError(f"工具参数不能超过 {MAX_ARG_CHARS} 个字符。")
    return text


def _arg_enum(value: Any, allowed: tuple[str, ...]) -> str | None:
    if value is None:
        return None
    if value not in allowed:
        raise SnapshotToolError(f"工具参数只能是 {'、'.join(allowed)}。")
    return value


def _team_size(project: Mapping[str, Any]) -> int | None:
    """Use the persisted F1-derived count, with a legacy-snapshot fallback."""
    persisted_size = _number(project.get("team_size"))
    if persisted_size is not None:
        return max(0, int(persisted_size))
    member_names = [
        name.strip()
        for name in str(project.get("team_member_names") or "").split("、")
        if name.strip()
    ]
    return len(member_names) if member_names else None


def _project_sort_value(row: Mapping[str, Any], sort_by: str) -> float | None:
    if sort_by == "team_size":
        return row["teamSize"]
    if sort_by == "budget_usage_rate":
        return row["cost"]["budgetUsageRate"]
    if sort_by == "overspend_yuan":
        return row["cost"]["overspendYuan"]
    return row["planningStage"]["progressPercent"]


_TOOL_PARAMS: dict[str, dict[str, Callable[[Any], Any]]] = {
    "get_portfolio_overview": {},
    "get_projects": {
        "projectCode": _arg_text,
        "nameKeyword": _arg_text,
        "sortBy": lambda value: _arg_enum(value, _PROJECT_SORTS),
        "sortOrder": lambda value: _arg_enum(value, ("asc", "desc")),
    },
    "list_project_issues": {
        "projectCode": _arg_text,
        "status": lambda value: _arg_enum(value, ("open", "closed")),
    },
    "list_project_risks": {
        "projectCode": _arg_text,
        "status": lambda value: _arg_enum(value, ("open", "closed")),
    },
    "get_person_workload": {"memberName": _arg_text},
}


def _tool_specs() -> list[dict[str, Any]]:
    """OpenAI-compatible function schemas; the set is the whole attack surface."""
    return [
        {
            "type": "function",
            "function": {
                "name": "get_portfolio_overview",
                "description": "查询组合总览：项目总数、阶段完成度、成本汇总、成本健康度分布、F8 问题与 F9 风险汇总。",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_projects",
                "description": "查询 F1 项目清单：按项目代码精确查询、按名称关键字筛选，或按成员数/预算使用率/超支金额/阶段进度排序，返回符合条件的全部项目。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "projectCode": {"type": "string", "description": "F1 项目代码，精确匹配"},
                        "nameKeyword": {"type": "string", "description": "项目名称包含的关键字"},
                        "sortBy": {
                            "type": "string",
                            "enum": list(_PROJECT_SORTS),
                            "description": "排序字段：team_size 成员数、budget_usage_rate 预算使用率、overspend_yuan 超支金额、stage_progress 阶段进度",
                        },
                        "sortOrder": {"type": "string", "enum": ["asc", "desc"], "description": "排序方向，默认 desc"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_project_issues",
                "description": "查询 F8 问题跟进表：全部问题及其闭环状态，可按项目代码或 open/closed 状态筛选。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "projectCode": {"type": "string", "description": "F1 项目代码，精确匹配"},
                        "status": {"type": "string", "enum": ["open", "closed"], "description": "按闭环状态筛选"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_project_risks",
                "description": "查询 F9 风险预警表：全部风险及其状态，可按项目代码或 open/closed 状态筛选。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "projectCode": {"type": "string", "description": "F1 项目代码，精确匹配"},
                        "status": {"type": "string", "enum": ["open", "closed"], "description": "按闭环状态筛选"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_person_workload",
                "description": "查询人员负载：全部成员的项目覆盖统计，或某一成员（项目负责人或 F1 成员）负责的项目列表。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "memberName": {"type": "string", "description": "成员姓名，精确匹配；不传则返回全部成员统计"},
                    },
                },
            },
        },
    ]


TOOL_SPECS = _tool_specs()


class SnapshotTools:
    """Whitelisted read-only projections of one display payload; nothing else exists."""

    def __init__(self, display_payload: Mapping[str, Any]):
        source = display_payload if isinstance(display_payload, Mapping) else {}
        self._source = source
        self._projects = list(source.get("projects") or [])
        self._issues = self._mapping(source.get("issues"))
        self._risks = self._mapping(source.get("risks"))
        self._people = self._mapping(source.get("people"))
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
            "get_portfolio_overview": self._get_portfolio_overview,
            "get_projects": self._get_projects,
            "list_project_issues": self._list_project_issues,
            "list_project_risks": self._list_project_risks,
            "get_person_workload": self._get_person_workload,
        }

    @staticmethod
    def _mapping(value: Any) -> Mapping[str, Any]:
        return value if isinstance(value, Mapping) else {}

    def execute(self, name: str, arguments: Any) -> dict[str, Any]:
        """Run one whitelisted tool; anything undeclared is rejected before use."""
        params = _TOOL_PARAMS.get(name)
        if params is None:
            raise SnapshotToolError(f"未知工具：{name}")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise SnapshotToolError("工具参数必须是对象。")
        unknown = sorted(str(key) for key in arguments if str(key) not in params)
        if unknown:
            raise SnapshotToolError(f"工具不接受参数：{'、'.join(unknown)}")
        cleaned = {}
        for key, validate in params.items():
            if arguments.get(key) is not None:
                cleaned[key] = validate(arguments[key])
        return self._handlers[name](cleaned)

    def _get_portfolio_overview(self, args: dict[str, Any]) -> dict[str, Any]:
        overview = self._mapping(self._source.get("overview"))
        stage_completion = self._mapping(overview.get("stageCompletion"))
        health = self._mapping(overview.get("health"))
        return {
            "projectCount": int(self._source.get("projectCount") or 0),
            "stageCompletion": {
                "completedProjectCount": int(stage_completion.get("completedProjectCount") or 0),
                "activeProjectCount": int(stage_completion.get("activeProjectCount") or 0),
                "rate": _number(stage_completion.get("rate")),
                "byDomain": stage_completion.get("byDomain") or {},
            },
            "cost": self._mapping(self._source.get("cost")),
            "costHealthCounts": health.get("costCounts") or {},
            "issueSummary": self._mapping(self._issues.get("summary")),
            "riskSummary": self._mapping(self._risks.get("summary")),
        }

    def _get_projects(self, args: dict[str, Any]) -> dict[str, Any]:
        project_code = args.get("projectCode")
        name_keyword = args.get("nameKeyword")
        sort_by = args.get("sortBy")
        sort_order = args.get("sortOrder") or "desc"
        rows = []
        for project in self._projects:
            if project_code and _text(project.get("project_code"), MAX_ARG_CHARS) != project_code:
                continue
            if name_keyword and name_keyword not in str(project.get("project_name") or ""):
                continue
            rows.append(self._project_row(project))
        rows.sort(key=lambda row: str(row["projectCode"] or ""))
        if sort_by:
            known = [row for row in rows if _project_sort_value(row, sort_by) is not None]
            unknown = [row for row in rows if _project_sort_value(row, sort_by) is None]
            known.sort(key=lambda row: _project_sort_value(row, sort_by), reverse=sort_order == "desc")
            rows = known + unknown
        result: dict[str, Any] = {"matchedCount": len(rows), "projects": rows}
        if sort_by == "team_size":
            result["comparisonComplete"] = all(row["teamSize"] is not None for row in rows)
            result["teamCountBasis"] = TEAM_COUNT_BASIS
        return result

    def _project_row(self, project: Mapping[str, Any]) -> dict[str, Any]:
        """Whitelist business fields only; instance IDs and user IDs never cross."""
        stage = self._mapping(project.get("planningStage"))
        return {
            "projectCode": _text(project.get("project_code"), MAX_ARG_CHARS),
            "projectName": _text(project.get("project_name")),
            "projectType": _text(project.get("project_type"), MAX_ARG_CHARS),
            "projectStatus": _text(project.get("project_status"), 200),
            "planningStage": {
                "name": _text(stage.get("name"), MAX_ARG_CHARS),
                "completedCount": _number(stage.get("completedCount")),
                "totalCount": _number(stage.get("totalCount")),
                "progressPercent": _number(stage.get("progressPercent")),
                "isCompleted": bool(stage.get("isCompleted")),
            },
            "ownerName": _text(project.get("owner_name"), 200),
            "ownerDepartmentName": _text(
                project.get("owner_department_name") or project.get("department_name")
            ),
            "teamMemberNames": _text(project.get("team_member_names")),
            "teamSize": _team_size(project),
            "cost": {
                "approvedBudgetYuan": _number(project.get("approved_budget_yuan")),
                "actualUsageYuan": _number(project.get("actual_usage_yuan")),
                "budgetUsageRate": _number(project.get("budget_usage_rate")),
                "overspendYuan": _number(project.get("overspend_yuan")),
                "health": _text(project.get("health"), 20),
                "healthReason": _text(project.get("health_reason")),
            },
            "latestUpdate": {
                "period": _text(project.get("latest_update_period"), MAX_ARG_CHARS),
                "stageUpdate": _text(project.get("latest_stage_update")),
                "nextMilestone": _text(project.get("latest_next_milestone")),
                "correctiveAction": _text(project.get("latest_corrective_action")),
            },
        }

    def _issue_row(self, row: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "projectCode": _text(row.get("project_code"), MAX_ARG_CHARS),
            "projectName": _text(row.get("project_name")),
            "issueType": _text(row.get("issue_type"), 200),
            "description": _text(row.get("description")),
            "ownerName": _text(row.get("owner_name"), 200),
            "departmentName": _text(row.get("department_name")),
            "status": _text(row.get("sourceStatus") or row.get("status"), 200),
            "computedStatus": _text(row.get("computedStatus"), 200),
            "reportedAt": _text(row.get("reported_at"), 40),
            "plannedCloseAt": _text(row.get("planned_close_at"), 40),
            "closedAt": _text(row.get("closed_at"), 40),
            "isClosed": bool(row.get("isClosed")),
            "isOverdue": bool(row.get("isOverdue")),
            "overdueDays": _number(row.get("overdueDays")),
            "statusDateMismatch": bool(row.get("statusDateMismatch")),
            "outcome": _text(row.get("outcome")),
            "priorityOrder": _number(row.get("priority_order")),
        }

    def _risk_row(self, row: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "projectCode": _text(row.get("project_code"), MAX_ARG_CHARS),
            "projectName": _text(row.get("project_name")),
            "riskType": _text(row.get("risk_type"), 200),
            "riskLevel": _text(row.get("risk_level"), MAX_ARG_CHARS),
            "description": _text(row.get("description")),
            "ownerName": _text(row.get("owner_name"), 200),
            "departmentName": _text(row.get("department_name")),
            "status": _text(row.get("sourceStatus") or row.get("status"), 200),
            "computedStatus": _text(row.get("computedStatus"), 200),
            "reportedAt": _text(row.get("reported_at"), 40),
            "plannedCloseAt": _text(row.get("planned_close_at"), 40),
            "closedAt": _text(row.get("closed_at"), 40),
            "isClosed": bool(row.get("isClosed")),
            "isOverdue": bool(row.get("isOverdue")),
            "overdueDays": _number(row.get("overdueDays")),
            "statusDateMismatch": bool(row.get("statusDateMismatch")),
            "outcome": _text(row.get("outcome")),
        }

    def _followup_rows(self, kind: str, args: dict[str, Any]) -> dict[str, Any]:
        source = self._issues if kind == "issue" else self._risks
        make_row = self._issue_row if kind == "issue" else self._risk_row
        rows = [make_row(row) for row in source.get("rows") or []]
        project_code = args.get("projectCode")
        status = args.get("status")
        if project_code:
            rows = [row for row in rows if row["projectCode"] == project_code]
        if status == "open":
            rows = [row for row in rows if not row["isClosed"]]
        elif status == "closed":
            rows = [row for row in rows if row["isClosed"]]
        return {
            "matchedCount": len(rows),
            f"{kind}s": rows,
            "summary": self._mapping(source.get("summary")),
        }

    def _list_project_issues(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._followup_rows("issue", args)

    def _list_project_risks(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._followup_rows("risk", args)

    def _get_person_workload(self, args: dict[str, Any]) -> dict[str, Any]:
        member_name = args.get("memberName")
        members = [
            {
                "memberName": _text(row.get("memberName"), 200),
                "departmentName": _text(row.get("departmentName")),
                "projectCount": int(row.get("projectCount") or 0),
                "activeProjectCount": int(row.get("activeProjectCount") or 0),
                "riskProjectCount": int(row.get("riskProjectCount") or 0),
            }
            for row in self._people.get("memberRows") or []
        ]
        result: dict[str, Any] = {"departments": list(self._people.get("departmentRows") or [])}
        if member_name:
            matched = [row for row in members if row["memberName"] == member_name]
            # Same display names may belong to different accounts; the model must say so.
            result["matchedMembers"] = matched
            result["nameAmbiguous"] = len(matched) > 1
            result["projects"] = [
                self._project_row(project)
                for project in self._projects
                if self._person_in_project(member_name, project)
            ]
        else:
            result["members"] = members
        return result

    @staticmethod
    def _person_in_project(name: str, project: Mapping[str, Any]) -> bool:
        owner = str(project.get("owner_name") or "").strip()
        if name == owner:
            return True
        members = str(project.get("team_member_names") or "").split("、")
        return name in (item.strip() for item in members)


class PipelineSnapshotAgent:
    """Run at most three read-only tool rounds, then stream only the final answer."""

    def __init__(
        self,
        display_payload: Mapping[str, Any],
        *,
        client: Any = None,
        project_code: str | None = None,
    ):
        self.tools = SnapshotTools(display_payload)
        self.client = client if client is not None else KimiClient()
        self.project_code = project_code
        self.tool_rounds = 0
        self.tools_used: list[str] = []

    def stream_events(
        self, *, question: str, history: Sequence[Mapping[str, str]], max_output_chars: int
    ) -> Iterator[dict[str, Any]]:
        """Yield tool-progress events, then the streamed final answer chunks."""
        messages = [self._system_message()]
        for item in history:
            messages.append({"role": item["role"], "content": item["content"]})
        content = question
        if self.project_code:
            content = (
                f"{question}\n（用户当前正在查看项目 {self.project_code} 的详情页，"
                "相关问题请优先查询该项目。）"
            )
        messages.append({"role": "user", "content": content})
        for _ in range(MAX_TOOL_ROUNDS):
            response = self.client.complete_with_tools(messages, tools=TOOL_SPECS)
            tool_calls = response.get("tool_calls") or []
            if not tool_calls:
                break
            messages.append(response)
            for call in tool_calls:
                message, name = self._run_tool_call(call)
                messages.append(message)
                yield {"type": "tool", "name": name, "round": self.tool_rounds + 1}
            self.tool_rounds += 1
        for chunk in self.client.stream_messages(messages, max_output_chars=max_output_chars):
            yield {"type": "delta", "text": chunk}

    @staticmethod
    def _system_message() -> dict[str, str]:
        return {"role": "system", "content": AI_CHAT_SYSTEM_PROMPT}

    def _run_tool_call(self, call: Any) -> tuple[dict[str, str], str]:
        """Every tool_call must get a tool message, even when the call is malformed."""
        call_id, name, result = self._execute_call(call)
        self.tools_used.append(name)
        message = {
            "role": "tool",
            "tool_call_id": call_id,
            "content": json.dumps(result, ensure_ascii=False, separators=(",", ":")),
        }
        return message, name

    def _execute_call(self, call: Any) -> tuple[str, str, dict[str, Any]]:
        if not isinstance(call, dict):
            return "", "unknown", {"error": "工具调用无法解析。"}
        call_id = str(call.get("id") or "")
        function = call.get("function") if isinstance(call.get("function"), dict) else {}
        name = str(function.get("name") or "unknown")
        try:
            arguments = json.loads(function.get("arguments") or "{}")
        except ValueError:
            return call_id, name, {"error": "工具参数不是有效的 JSON 对象。"}
        try:
            return call_id, name, self.tools.execute(name, arguments)
        except SnapshotToolError as exc:
            return call_id, name, {"error": str(exc)}
