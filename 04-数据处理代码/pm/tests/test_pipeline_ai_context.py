"""Tests for the bounded, snapshot-only Pipeline AI fact package."""
import unittest

from pipeline.ai_chat import AI_CHAT_SYSTEM_PROMPT, build_chat_messages
from pipeline.ai_context import AiChatInputError, build_ai_context, validate_ai_chat_request
from pipeline.web import build_pipeline_payload


class PipelineAiContextTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = {
            "run": {
                "sync_id": "sync-ai-001",
                "published_at": "2026-09-03 09:30:00",
                "source_read_at": "2026-09-03 09:20:00",
                "quality_json": "{}",
            },
            "projects": [
                {
                    "project_code": "P-001",
                    "project_name": "制剂一号",
                    "project_type": "普通制剂",
                    "project_status": "处方工艺开发",
                    "owner_name": "张三",
                    "department_name": "化学研究一室",
                    "approved_budget_yuan": 1000000,
                    "actual_usage_yuan": 1600000,
                    "budget_usage_rate": 1.6,
                    "overspend_yuan": 600000,
                    "health": "RED",
                    "health_reason": "预算使用率超过 150%",
                    "latest_stage_update": "已完成处方筛选",
                    "latest_next_milestone": "工艺验证",
                    "team_member_names": "张三、李四",
                },
                {
                    "project_code": "P-002",
                    "project_name": "原料药二号",
                    "project_type": "API",
                    "project_status": "注册申报",
                    "owner_name": "王五",
                    "department_name": "药理室",
                    "approved_budget_yuan": 1000000,
                    "actual_usage_yuan": 300000,
                    "budget_usage_rate": 0.3,
                    "overspend_yuan": 0,
                    "health": "GREEN",
                },
            ],
            "milestones": [],
            "issues": [{
                "source_instance_id": "issue-001",
                "project_code": "P-001",
                "project_name": "制剂一号",
                "issue_type": "工艺",
                "description": "关键参数待确认",
                "status": "处理中",
                "owner_name": "张三",
                "planned_close_at": "2026-09-01",
            }],
            "risks": [{
                "source_instance_id": "risk-001",
                "project_code": "P-001",
                "project_name": "制剂一号",
                "risk_type": "成本",
                "risk_level": "高",
                "description": "预算使用率较高",
                "status": "处理中",
                "owner_name": "张三",
            }],
        }
        self.payload = build_pipeline_payload(self.snapshot, "2026-09-03T10:00:00+08:00")

    def test_prompt_describes_yida_form_data_instead_of_internal_fact_package(self):
        self.assertIn("宜搭表单数据", AI_CHAT_SYSTEM_PROMPT)
        self.assertNotIn("事实包", AI_CHAT_SYSTEM_PROMPT)
        self.assertIn("不要添加操作免责声明", AI_CHAT_SYSTEM_PROMPT)
        messages = build_chat_messages(
            question="请分析成本风险",
            history=[],
            context={
                "facts": {"overview": {}},
                "scope": {"intent": "risk_summary"},
                "limitations": [],
            },
        )
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[1]["role"], "user")
        self.assertIn('"data"', messages[1]["content"])
        self.assertNotIn("pipeline_", messages[1]["content"])

    def test_model_context_exposes_business_form_labels_not_backend_snapshot_tables(self):
        context = build_ai_context(self.payload, "当前有哪些风险需要关注？")
        content = build_chat_messages(
            question="当前有哪些风险需要关注？", history=[], context=context
        )[1]["content"]

        self.assertIn("F9 风险预警表数据", content)
        self.assertNotIn("sourceTables", content)
        self.assertNotIn("pipeline_risk_snapshots", content)

        legacy_content = build_chat_messages(
            question="请查看风险",
            history=[],
            context={
                "facts": {},
                "scope": {"intent": "risk_summary", "sourceTables": ["pipeline_risk_snapshots"]},
                "limitations": [],
            },
        )[1]["content"]
        self.assertNotIn("pipeline_risk_snapshots", legacy_content)

    def test_general_question_uses_only_summary_and_followup_fact_rows(self):
        context = build_ai_context(self.payload, "当前有哪些风险需要关注？")

        self.assertEqual(context["scope"]["intent"], "risk_summary")
        self.assertEqual(context["snapshot"]["syncId"], "sync-ai-001")
        self.assertEqual(context["facts"]["overview"]["projectCount"], 2)
        self.assertEqual(context["facts"]["risks"][0]["risk_level"], "高")
        self.assertNotIn("source_f1_instance_id", str(context))
        self.assertEqual(context["cards"][0], {"label": "项目总数", "value": "2 项"})

    def test_project_code_limits_the_fact_package_to_that_exact_project(self):
        context = build_ai_context(self.payload, "请分析该项目的状态和建议。", project_code="P-001")

        self.assertEqual(context["scope"]["intent"], "project_detail")
        self.assertEqual(context["scope"]["projectCodes"], ["P-001"])
        self.assertEqual([item["project_code"] for item in context["facts"]["projects"]], ["P-001"])
        self.assertEqual([item["project_code"] for item in context["facts"]["issues"]], ["P-001"])
        self.assertEqual(context["facts"]["projects"][0]["cost"]["health"], "RED")

    def test_unknown_project_code_is_rejected_before_model_call(self):
        with self.assertRaisesRegex(AiChatInputError, "项目代码"):
            build_ai_context(self.payload, "请分析项目。", project_code="P-404")

    def test_request_validation_limits_question_and_history_at_the_boundary(self):
        validated = validate_ai_chat_request(
            "  请概览当前项目情况  ",
            [{"role": "user", "content": "上一次问题"}],
        )

        self.assertEqual(validated["question"], "请概览当前项目情况")
        self.assertEqual(validated["history"], [{"role": "user", "content": "上一次问题"}])
        with self.assertRaisesRegex(AiChatInputError, "1000"):
            validate_ai_chat_request("x" * 1001, [])
        with self.assertRaisesRegex(AiChatInputError, "6"):
            validate_ai_chat_request("项目情况", [{"role": "user", "content": "x"}] * 13)


if __name__ == "__main__":
    unittest.main()
