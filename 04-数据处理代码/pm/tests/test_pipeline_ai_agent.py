"""Tests for the bounded, read-only Pipeline snapshot tool agent."""
import unittest

from pipeline.ai_agent import (
    MAX_TOOL_ROUNDS,
    PipelineSnapshotAgent,
    SnapshotToolError,
    SnapshotTools,
    TOOL_SPECS,
)


def _payload(project_count=2):
    projects = []
    for index in range(project_count):
        projects.append({
            "project_code": f"P-{index + 1:03d}",
            "project_name": f"项目{index + 1}",
            "project_type": "API",
            "project_status": "处方工艺",
            "owner_name": f"负责人{index + 1}",
            "department_name": "化学研究一室",
            "team_member_names": "甲、乙、丙",
            "team_size": project_count - index,
            "approved_budget_yuan": 100,
            "actual_usage_yuan": 160,
            "budget_usage_rate": 1.6,
            "overspend_yuan": 60,
            "health": "RED",
            "health_reason": "预算使用率超过 150%",
            "source_f1_instance_id": f"secret-{index}",
            "owner_user_id": f"user-{index}",
            "team_member_user_ids_json": '["user-1"]',
            "planningStage": {
                "code": "formulation",
                "name": "处方工艺",
                "completedCount": 0,
                "totalCount": 1,
                "progressPercent": 0,
                "isCompleted": False,
            },
            "latest_update_period": "2026-08",
            "latest_stage_update": "已完成处方筛选",
            "latest_next_milestone": "工艺验证",
            "latest_corrective_action": "加快物料采购",
            "milestones": [{
                "milestone_code": "formulation",
                "milestone_name": "处方工艺",
                "target_date": "2026-09-30",
                "is_completed": 0,
                "is_current": 1,
            }],
        })
    return {
        "available": True,
        "projectCount": project_count,
        "sync": {"id": "sync-agent-001", "publishedAt": "2026-09-03 10:00:00"},
        "projects": projects,
        "overview": {
            "stageOrbit": [],
            "stageCompletion": {"activeProjectCount": project_count, "completedProjectCount": 0},
            "health": {"costCounts": {"RED": project_count}},
        },
        "cost": {
            "budgetYuan": 100 * project_count,
            "actualYuan": 160 * project_count,
            "overspendYuan": 60 * project_count,
            "usageRate": 1.6,
            "riskProjectCount": project_count,
            "topOverspend": [],
        },
        "people": {
            "memberRows": [
                {"memberName": "甲", "memberUserId": "user-jiashao", "departmentName": "化学研究一室",
                 "projectCount": 2, "activeProjectCount": 2, "riskProjectCount": 2},
                {"memberName": "同名", "memberUserId": "user-a", "departmentName": "药理室",
                 "projectCount": 1, "activeProjectCount": 1, "riskProjectCount": 0},
                {"memberName": "同名", "memberUserId": "user-b", "departmentName": "质量室",
                 "projectCount": 1, "activeProjectCount": 0, "riskProjectCount": 1},
            ],
            "departmentRows": [
                {"departmentName": "化学研究一室", "memberCount": 1, "projectCount": 2,
                 "activeProjectCount": 2, "riskProjectCount": 2},
            ],
        },
        "issues": {
            "rows": [{
                "source_instance_id": "secret-issue-1",
                "project_code": "P-001",
                "project_name": "项目1",
                "issue_type": "工艺",
                "description": "关键参数待确认",
                "status": "处理中",
                "owner_name": "负责人1",
                "department_name": "化学研究一室",
                "planned_close_at": "2026-09-01",
                "isClosed": False,
                "isOverdue": True,
                "overdueDays": 2,
            }, {
                "source_instance_id": "secret-issue-2",
                "project_code": "P-002",
                "project_name": "项目2",
                "issue_type": "设备",
                "description": "已解决",
                "status": "已闭环",
                "isClosed": True,
                "isOverdue": False,
                "overdueDays": 0,
            }],
            "summary": {"total": 2, "open": 1, "closed": 1, "overdue": 1},
        },
        "risks": {
            "rows": [{
                "source_instance_id": "secret-risk-1",
                "project_code": "P-001",
                "project_name": "项目1",
                "risk_type": "成本",
                "risk_level": "高",
                "description": "预算使用率较高",
                "status": "处理中",
                "isClosed": False,
                "isOverdue": False,
                "overdueDays": 0,
            }],
            "summary": {"total": 1, "open": 1, "highRisk": 1},
        },
    }


def _tool_call(name, arguments, call_id="call-001"):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }


class _ScriptedKimi:
    """Replay planned non-streaming messages, then capture the final stream."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.complete_calls = []
        self.stream_calls = []

    def complete_with_tools(self, messages, *, tools):
        self.complete_calls.append((messages, tools))
        return self.responses[len(self.complete_calls) - 1]

    def stream_messages(self, messages, *, max_output_chars):
        self.stream_calls.append((messages, max_output_chars))
        return iter(["项目1（P-001）人员最多，共 2 人。"])


class PipelineSnapshotToolTests(unittest.TestCase):
    def test_project_tool_returns_every_current_project_and_uses_persisted_team_size(self):
        result = SnapshotTools(_payload(project_count=35)).execute(
            "get_projects", {"sortBy": "team_size", "sortOrder": "desc"}
        )

        self.assertEqual(len(result["projects"]), 35)
        self.assertEqual(result["matchedCount"], 35)
        self.assertEqual(result["projects"][0]["projectCode"], "P-001")
        self.assertEqual(result["projects"][0]["teamSize"], 35)
        self.assertTrue(result["comparisonComplete"])
        self.assertEqual(result["teamCountBasis"], "F1 三类项目成员合并去重，不含项目负责人。")

    def test_project_tool_filters_by_exact_code_and_keeps_business_fields_only(self):
        result = SnapshotTools(_payload()).execute("get_projects", {"projectCode": "P-002"})

        self.assertEqual(result["matchedCount"], 1)
        row = result["projects"][0]
        self.assertEqual(row["projectCode"], "P-002")
        self.assertEqual(row["latestUpdate"]["stageUpdate"], "已完成处方筛选")
        self.assertEqual(row["planningStage"]["name"], "处方工艺")
        rendered = str(result)
        self.assertNotIn("source_f1_instance_id", rendered)
        self.assertNotIn("owner_user_id", rendered)
        self.assertNotIn("team_member_user_ids_json", rendered)
        self.assertNotIn("secret-1", rendered)
        self.assertNotIn("user-1", rendered)
        self.assertNotIn("target_date", rendered)

    def test_tools_reject_unknown_tool_and_unknown_arguments(self):
        tools = SnapshotTools(_payload())
        with self.assertRaisesRegex(SnapshotToolError, "未知工具"):
            tools.execute("run_sql", {"sql": "SELECT *"})
        with self.assertRaisesRegex(SnapshotToolError, "不接受参数"):
            tools.execute("get_projects", {"unexpected": "value"})
        with self.assertRaisesRegex(SnapshotToolError, "只能是"):
            tools.execute("get_projects", {"sortBy": "owner_name"})
        with self.assertRaisesRegex(SnapshotToolError, "必须是文本"):
            tools.execute("get_projects", {"projectCode": 123})

    def test_issue_and_risk_tools_return_all_rows_without_internal_ids(self):
        tools = SnapshotTools(_payload())

        issues = tools.execute("list_project_issues", {"status": "open"})
        self.assertEqual(issues["matchedCount"], 1)
        self.assertEqual(issues["issues"][0]["projectCode"], "P-001")
        self.assertEqual(issues["issues"][0]["overdueDays"], 2)
        self.assertEqual(issues["summary"]["total"], 2)
        closed = tools.execute("list_project_issues", {"status": "closed"})
        self.assertEqual([row["projectCode"] for row in closed["issues"]], ["P-002"])

        risks = tools.execute("list_project_risks", {})
        self.assertEqual(risks["matchedCount"], 1)
        self.assertEqual(risks["risks"][0]["riskLevel"], "高")
        for result in (issues, closed, risks):
            self.assertNotIn("source_instance_id", str(result))
            self.assertNotIn("secret-", str(result))

    def test_person_tool_hides_member_userid_and_flags_duplicate_names(self):
        tools = SnapshotTools(_payload())

        everything = tools.execute("get_person_workload", {})
        self.assertEqual(len(everything["members"]), 3)
        self.assertNotIn("memberUserId", str(everything))
        self.assertNotIn("user-jiashao", str(everything))

        matched = tools.execute("get_person_workload", {"memberName": "甲"})
        self.assertEqual(len(matched["matchedMembers"]), 1)
        self.assertFalse(matched["nameAmbiguous"])
        self.assertEqual(len(matched["projects"]), 2)

        ambiguous = tools.execute("get_person_workload", {"memberName": "同名"})
        self.assertTrue(ambiguous["nameAmbiguous"])

    def test_overview_tool_exposes_only_display_summaries(self):
        result = SnapshotTools(_payload()).execute("get_portfolio_overview", {})

        self.assertEqual(result["projectCount"], 2)
        self.assertEqual(result["cost"]["budgetYuan"], 200)
        self.assertEqual(result["issueSummary"]["open"], 1)
        self.assertEqual(result["riskSummary"]["highRisk"], 1)
        self.assertNotIn("source_f1_instance_id", str(result))


class PipelineSnapshotAgentTests(unittest.TestCase):
    def test_agent_allows_at_most_three_tool_rounds_then_streams_the_final_answer(self):
        kimi = _ScriptedKimi([
            {"role": "assistant", "content": None, "tool_calls": [
                _tool_call("get_projects", '{"sortBy":"team_size","sortOrder":"desc"}', "call-1"),
            ]},
            {"role": "assistant", "content": None, "tool_calls": [
                _tool_call("get_projects", '{"sortBy":"team_size","sortOrder":"desc"}', "call-2"),
            ]},
            {"role": "assistant", "content": None, "tool_calls": [
                _tool_call("get_projects", '{"sortBy":"team_size","sortOrder":"desc"}', "call-3"),
            ]},
        ])
        agent = PipelineSnapshotAgent(_payload(), client=kimi)

        events = list(agent.stream_events(
            question="哪个项目人最多？", history=[], max_output_chars=1000
        ))
        answer = "".join(event["text"] for event in events if event["type"] == "delta")

        self.assertEqual(answer, "项目1（P-001）人员最多，共 2 人。")
        self.assertEqual(
            [event for event in events if event["type"] == "tool"],
            [
                {"type": "tool", "name": "get_projects", "round": 1},
                {"type": "tool", "name": "get_projects", "round": 2},
                {"type": "tool", "name": "get_projects", "round": 3},
            ],
        )
        self.assertEqual(len(kimi.complete_calls), MAX_TOOL_ROUNDS)
        self.assertEqual(agent.tool_rounds, 3)
        self.assertEqual(agent.tools_used, ["get_projects"] * 3)
        self.assertEqual(len(kimi.stream_calls), 1)
        self.assertEqual(kimi.stream_calls[0][1], 1000)
        final_messages = kimi.stream_calls[0][0]
        self.assertEqual(sum(item["role"] == "tool" for item in final_messages), 3)
        for request, tools in kimi.complete_calls:
            self.assertEqual(tools, TOOL_SPECS)

    def test_agent_streams_directly_when_the_model_calls_no_tool(self):
        kimi = _ScriptedKimi([
            {"role": "assistant", "content": "预算数据已足够。", "tool_calls": []},
        ])
        agent = PipelineSnapshotAgent(_payload(), client=kimi, project_code="P-001")

        events = list(agent.stream_events(
            question="当前项目预算情况如何？", history=[], max_output_chars=500
        ))
        answer = "".join(event["text"] for event in events if event["type"] == "delta")

        self.assertEqual(answer, "项目1（P-001）人员最多，共 2 人。")
        self.assertEqual([event for event in events if event["type"] == "tool"], [])
        self.assertEqual(agent.tool_rounds, 0)
        self.assertEqual(agent.tools_used, [])
        self.assertEqual(len(kimi.complete_calls), 1)
        final_messages = kimi.stream_calls[0][0]
        self.assertEqual(final_messages[0]["role"], "system")
        self.assertEqual(final_messages[-1]["role"], "user")
        self.assertIn("P-001", final_messages[-1]["content"])
        self.assertIn("当前项目预算情况如何？", final_messages[-1]["content"])

    def test_agent_keeps_history_turns_before_the_new_question(self):
        kimi = _ScriptedKimi([
            {"role": "assistant", "content": None, "tool_calls": []},
        ])
        agent = PipelineSnapshotAgent(_payload(), client=kimi)
        history = [
            {"role": "user", "content": "上一问"},
            {"role": "assistant", "content": "上一答"},
        ]

        list(agent.stream_events(question="追问", history=history, max_output_chars=100))

        final_messages = kimi.stream_calls[0][0]
        self.assertEqual(
            [item["role"] for item in final_messages],
            ["system", "user", "assistant", "user"],
        )
        self.assertEqual(final_messages[1]["content"], "上一问")

    def test_tool_errors_become_tool_messages_and_the_loop_continues(self):
        kimi = _ScriptedKimi([
            {"role": "assistant", "content": None, "tool_calls": [
                _tool_call("run_sql", '{"sql":"SELECT *"}', "call-1"),
            ]},
            {"role": "assistant", "content": None, "tool_calls": [
                _tool_call("get_projects", "not-json", "call-2"),
            ]},
            {"role": "assistant", "content": "已改用正确工具。", "tool_calls": []},
        ])
        agent = PipelineSnapshotAgent(_payload(), client=kimi)

        events = list(agent.stream_events(question="查数据", history=[], max_output_chars=100))

        self.assertEqual(
            [event for event in events if event["type"] == "tool"],
            [
                {"type": "tool", "name": "run_sql", "round": 1},
                {"type": "tool", "name": "get_projects", "round": 2},
            ],
        )
        final_messages = kimi.stream_calls[0][0]
        tool_messages = [item for item in final_messages if item["role"] == "tool"]
        self.assertEqual(len(tool_messages), 2)
        self.assertEqual(tool_messages[0]["tool_call_id"], "call-1")
        self.assertIn("未知工具", tool_messages[0]["content"])
        self.assertEqual(tool_messages[1]["tool_call_id"], "call-2")
        self.assertIn("JSON", tool_messages[1]["content"])
        self.assertEqual(agent.tools_used, ["run_sql", "get_projects"])
        assistant_messages = [item for item in final_messages if item["role"] == "assistant"]
        self.assertEqual(len(assistant_messages), 2)


if __name__ == "__main__":
    unittest.main()
