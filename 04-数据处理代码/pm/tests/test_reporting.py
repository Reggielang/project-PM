import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from reporting.kimi import (
    KimiClient,
    KimiRequestError,
    PROMPT_FILE,
    ReportValidationError,
    _messages,
    load_system_prompt,
    parse_model_report,
)
from reporting.render import build_dingtalk_payload, fallback_insights, render_markdown
from reporting.service import _kimi_failure_message
from reporting.snapshot import build_report_snapshot


def sample_tables():
    return {
        "kpi_overview": [{
            "id": 1,
            "project_total": 2,
            "stage_completion_rate": 0.25,
            "cost_risk_project_count": 1,
            "alert_total": 1,
            "lag_project_ratio": 0,
            "avg_lag_days": 0,
        }],
        "v1_stage_dist": [
            {"project_stage": "研发中", "project_count": 2},
        ],
        "v2_yearly_target": [],
        "v2_lag_list": [],
        "v3_dept": [{
            "department": "研发部",
            "project_count": 2,
            "unique_owner_count": 1,
            "projects_per_owner": 2,
            "saturation": "正常",
        }],
        "v4_cost": [
            {
                "project_code": "PM-001",
                "project_stage": "研发中",
                "approved_budget": 100,
                "cumulative_actual_usage": 160,
                "budget_usage_rate": 1.6,
                "cost_risk": "高",
                "overspend_amount": 60,
            },
            {
                "project_code": "PM-002",
                "project_stage": "研发中",
                "approved_budget": 100,
                "cumulative_actual_usage": 50,
                "budget_usage_rate": 0.5,
                "cost_risk": "无",
                "overspend_amount": 0,
            },
        ],
        "v4_cost_yearly": [{
            "year": 2026,
            "annual_budget": 200,
            "cumulative_actual_usage": 210,
        }],
        "v_alert": [{
            "project_code": "PM-001",
            "alert_type": "成本超支",
            "severity": "红",
            "alert_message": "预算使用率 160%，超支风险",
            "generated_at": datetime(2026, 8, 20, 9, 0, 0),
        }],
    }


class ReportSnapshotTests(unittest.TestCase):
    def test_snapshot_converts_source_amounts_from_yuan_to_wan(self):
        snapshot = build_report_snapshot(sample_tables(), period="weekly")

        self.assertEqual(snapshot["amount_unit"], "万元")
        self.assertEqual(snapshot["cost"]["approved_budget_total"], 0.02)
        self.assertEqual(snapshot["cost"]["actual_usage_total"], 0.021)
        self.assertEqual(snapshot["cost"]["overspend_total"], 0.006)
        self.assertEqual(snapshot["cost"]["risk_projects"][0]["overspend_amount"], 0.006)

    def test_snapshot_marks_missing_progress_milestones_as_data_quality_issue(self):
        snapshot = build_report_snapshot(
            sample_tables(), period="weekly", generated_at=datetime(2026, 8, 20, 10, 0, 0)
        )

        self.assertEqual(snapshot["overview"]["project_total"], 2)
        self.assertFalse(snapshot["progress"]["available"])
        self.assertIn("进度里程碑目标日期", snapshot["data_quality"][0])
        self.assertEqual(snapshot["cost"]["risk_projects"][0]["project_code"], "PM-001")

    def test_snapshot_keeps_all_report_rows_and_progress_detail(self):
        tables = sample_tables()
        tables["v2_yearly_target"] = [{
            "year": 2026,
            "stage": "Stage A",
            "target_count": 12,
            "completed_count": 5,
            "completion_rate": 5 / 12,
        }]
        tables["v2_lag_list"] = [{
            "project_code": f"LAG-{index:02d}",
            "stage": "Stage A",
            "target_date": datetime(2026, 8, 20, 9, 0, 0),
            "deviation_days": index,
            "risk_level": "HIGH",
            "rag": "RED",
        } for index in range(12)]
        tables["v4_cost"] = [{
            "project_code": f"COST-{index:02d}",
            "project_stage": "Stage A",
            "approved_budget": 100,
            "cumulative_actual_usage": 120,
            "budget_usage_rate": 1.2,
            "cost_risk": "HIGH",
            "overspend_amount": 20,
        } for index in range(12)]
        tables["v4_cost_yearly"] = [{
            "year": 2020 + index,
            "annual_budget": 100,
            "cumulative_actual_usage": 110,
        } for index in range(7)]
        tables["v_alert"] = [{
            "project_code": f"ALERT-{index:02d}",
            "alert_type": "COST",
            "severity": "HIGH",
            "alert_message": f"Alert {index}",
            "generated_at": datetime(2026, 8, 20, 9, 0, 0),
        } for index in range(12)]
        tables["v1_stage_dist"] = [{
            "project_stage": f"Stage {index}",
            "project_count": index,
        } for index in range(21)]
        tables["v3_dept"] = [{
            "department": f"Dept {index}",
            "project_count": index,
            "unique_owner_count": 1,
            "projects_per_owner": index,
            "saturation": "NORMAL",
        } for index in range(11)]

        snapshot = build_report_snapshot(tables, period="weekly")

        self.assertEqual(len(snapshot["alerts"]), 12)
        self.assertEqual(len(snapshot["progress"]["top_lag_items"]), 12)
        self.assertEqual(len(snapshot["cost"]["risk_projects"]), 12)
        self.assertEqual(len(snapshot["cost"]["yearly"]), 7)
        self.assertEqual(len(snapshot["stage_distribution"]), 21)
        self.assertEqual(len(snapshot["department_load"]), 11)
        self.assertEqual(snapshot["progress"]["yearly_targets"], [{
            "year": 2026,
            "stage": "Stage A",
            "target_count": 12,
            "completed_count": 5,
            "completion_rate": 5 / 12,
        }])
        self.assertEqual(snapshot["progress"]["top_lag_items"][0]["rag"], "RED")
        self.assertEqual(snapshot["department_load"][0]["unique_owner_count"], 1)

        markdown = render_markdown(snapshot, fallback_insights(snapshot))
        self.assertIn("COST-11", markdown)
        self.assertIn("ALERT-11", markdown)

    def test_rendered_fallback_keeps_numeric_facts_deterministic(self):
        snapshot = build_report_snapshot(sample_tables(), period="weekly")

        markdown = render_markdown(snapshot, fallback_insights(snapshot))

        self.assertIn("项目总数：2", markdown)
        self.assertIn("PM-001", markdown)
        self.assertIn("进度里程碑目标日期", markdown)

    def test_rendered_report_contains_required_sections_tables_and_text_charts(self):
        snapshot = build_report_snapshot(sample_tables(), period="weekly")

        markdown = render_markdown(snapshot, fallback_insights(snapshot))

        for heading in (
            "## 📋 一、管理摘要",
            "## 📊 二、项目经营全景",
            "## ⚠️ 三、重点风险清单",
            "## 🧠 四、AI 深度研判",
            "## 🎯 五、建议行动",
            "## 📝 六、数据质量说明",
        ):
            self.assertIn(heading, markdown)
        self.assertNotIn("```mermaid", markdown)
        self.assertIn("### 成本风险 Top 5（超支金额，万元）", markdown)
        self.assertIn("### 预警等级矩阵", markdown)
        self.assertIn("🔴 HIGH 红色预警", markdown)
        self.assertIn("| 项目编号 | 风险类型 | 预算使用率 | 超支金额（万元） | 预警等级 |", markdown)
        self.assertIn("| 优先级 | 行动事项 | 责任角色 | 完成时限 | 预期产出 |", markdown)
        self.assertIn("🔴 HIGH", markdown)
        self.assertIn("万元", markdown)

        payload = build_dingtalk_payload(markdown, "weekly")
        self.assertNotIn("```mermaid", payload["markdown"]["text"])

    def test_rendered_report_formats_data_as_of_as_local_datetime(self):
        snapshot = build_report_snapshot(sample_tables(), period="weekly")

        markdown = render_markdown(snapshot, fallback_insights(snapshot))

        self.assertIn("> 数据截至：2026-08-20 09:00:00", markdown)
        self.assertNotIn("数据截至：2026-08-20T09:00:00", markdown)


class ModelReportValidationTests(unittest.TestCase):
    def test_model_report_keeps_expected_output_for_action_plan(self):
        content = json.dumps({
            "management_summary": "请优先关注成本风险。",
            "key_observations": [],
            "risk_analysis": [],
            "recommended_actions": [{
                "priority": "P0",
                "action": "核查成本明细并制定纠偏计划。",
                "owner_role": "项目负责人",
                "due_window": "下一报告周期前",
                "expected_output": "形成经负责人确认的纠偏计划。",
            }],
        }, ensure_ascii=False)

        parsed = parse_model_report(content, allowed_project_codes={"PM-001"})

        self.assertEqual(
            parsed["recommended_actions"][0]["expected_output"],
            "形成经负责人确认的纠偏计划。",
        )

    def test_kimi_failure_message_keeps_a_safe_validation_detail(self):
        self.assertEqual(
            _kimi_failure_message(ReportValidationError("key_observations must be a list")),
            "KIMI response validation failed: key_observations must be a list",
        )
        self.assertEqual(
            _kimi_failure_message(KimiRequestError("remote response body")),
            "KIMI request failed: KimiRequestError",
        )

    def test_model_report_accepts_only_known_project_codes(self):
        content = json.dumps({
            "management_summary": "请优先关注成本风险。",
            "key_observations": ["成本风险需要及时处置。"],
            "risk_analysis": [{
                "severity": "HIGH",
                "project_codes": ["PM-001"],
                "analysis": "建议尽快核查并闭环。",
            }],
            "recommended_actions": [{
                "priority": "P0",
                "action": "核查成本明细并制定纠偏计划。",
                "owner_role": "项目负责人",
                "due_window": "尽快",
            }],
        }, ensure_ascii=False)

        parsed = parse_model_report(content, allowed_project_codes={"PM-001"})

        self.assertEqual(parsed["risk_analysis"][0]["project_codes"], ["PM-001"])

    def test_model_report_does_not_emit_project_codes_not_in_snapshot(self):
        content = json.dumps({
            "management_summary": "请优先关注成本风险。",
            "key_observations": ["成本风险需要及时处置。"],
            "risk_analysis": [{
                "severity": "HIGH",
                "project_codes": ["NOT-IN-SNAPSHOT"],
                "analysis": "需立即核查。",
            }],
            "recommended_actions": [{
                "priority": "P0",
                "action": "核查成本明细并制定纠偏计划。",
                "owner_role": "项目负责人",
                "due_window": "尽快",
            }],
        }, ensure_ascii=False)

        parsed = parse_model_report(content, allowed_project_codes={"PM-001"})

        self.assertEqual(parsed["risk_analysis"], [])

    def test_model_report_skips_unknown_risk_item_but_keeps_valid_insights(self):
        content = json.dumps({
            "management_summary": "请优先关注成本风险。",
            "key_observations": ["快照中存在可核对的成本风险。"],
            "risk_analysis": [
                {
                    "severity": "HIGH",
                    "project_codes": ["NOT-IN-SNAPSHOT"],
                    "analysis": "这条研判不能归属到本次快照。",
                },
                {
                    "severity": "MEDIUM",
                    "project_codes": ["PM-001"],
                    "analysis": "这条研判可以归属到本次快照。",
                },
            ],
            "recommended_actions": [],
        }, ensure_ascii=False)

        parsed = parse_model_report(content, allowed_project_codes={"PM-001"})

        self.assertEqual(len(parsed["risk_analysis"]), 1)
        self.assertEqual(parsed["risk_analysis"][0]["project_codes"], ["PM-001"])

    def test_model_report_skips_risk_item_with_invalid_project_codes(self):
        content = json.dumps({
            "management_summary": "保留可核对的风险分析。",
            "key_observations": ["成本风险需要及时处置。"],
            "risk_analysis": [
                {
                    "severity": "HIGH",
                    "analysis": "这条风险缺少项目代码，不能归属到快照。",
                },
                {
                    "severity": "MEDIUM",
                    "project_codes": ["PM-001"],
                    "analysis": "这条风险可以归属到当前快照。",
                },
            ],
            "recommended_actions": [],
        }, ensure_ascii=False)

        with self.assertLogs("reporting.kimi", level="WARNING") as logs:
            parsed = parse_model_report(content, allowed_project_codes={"PM-001"})

        self.assertEqual(len(parsed["risk_analysis"]), 1)
        self.assertEqual(parsed["risk_analysis"][0]["project_codes"], ["PM-001"])
        self.assertIn("reason=invalid_project_codes", "\n".join(logs.output))

    def test_model_report_keeps_all_model_list_items(self):
        content = json.dumps({
            "management_summary": "Review the available risk signals.",
            "key_observations": [f"Observation {index}" for index in range(1, 5)],
            "risk_analysis": [{
                "severity": "MEDIUM",
                "project_codes": ["PM-001"],
                "analysis": f"Risk analysis {index}",
            } for index in range(1, 5)],
            "recommended_actions": [{
                "priority": "P1",
                "action": f"Action {index}",
                "owner_role": "Project owner",
                "due_window": "Next reporting cycle",
            } for index in range(1, 7)],
        }, ensure_ascii=False)

        parsed = parse_model_report(content, allowed_project_codes={"PM-001"})

        self.assertEqual(len(parsed["key_observations"]), 4)
        self.assertEqual(len(parsed["risk_analysis"]), 4)
        self.assertEqual(len(parsed["recommended_actions"]), 6)

    def test_model_report_accepts_extended_risk_analysis_text(self):
        analysis = "风险依据：预算使用率和累计实际使用均显示需要持续跟踪。" * 50
        content = json.dumps({
            "management_summary": "请优先关注成本风险。",
            "key_observations": [],
            "risk_analysis": [{
                "severity": "HIGH",
                "project_codes": ["PM-001"],
                "analysis": analysis,
            }],
            "recommended_actions": [],
        }, ensure_ascii=False)

        parsed = parse_model_report(content, allowed_project_codes={"PM-001"})

        self.assertEqual(parsed["risk_analysis"][0]["analysis"], analysis)

    def test_model_report_accepts_empty_string_as_an_empty_list(self):
        content = json.dumps({
            "management_summary": "当前没有额外研判。",
            "key_observations": "",
            "risk_analysis": "",
            "recommended_actions": "",
        }, ensure_ascii=False)

        parsed = parse_model_report(content, allowed_project_codes={"PM-001"})

        self.assertEqual(parsed["key_observations"], [])
        self.assertEqual(parsed["risk_analysis"], [])
        self.assertEqual(parsed["recommended_actions"][0]["priority"], "P1")

    def test_model_report_allows_data_quality_progress_advice_when_progress_is_missing(self):
        summary = "\u8fdb\u5ea6\u76ee\u6807\u65e5\u671f\u4ecd\u9700\u8865\u9f50\u3002"
        content = json.dumps({
            "management_summary": summary,
            "key_observations": [],
            "risk_analysis": [],
            "recommended_actions": [],
        }, ensure_ascii=False)

        parsed = parse_model_report(
            content, allowed_project_codes={"PM-001"}, progress_available=False
        )

        self.assertEqual(parsed["management_summary"], summary)

    def test_prompt_allows_snapshot_backed_numeric_text(self):
        system_prompt = _messages({})[0]["content"]

        self.assertNotIn("\u4e0d\u5f97\u5305\u542b\u963f\u62c9\u4f2f\u6570\u5b57", system_prompt)

    def test_prompt_is_loaded_from_the_editable_prompt_file(self):
        self.assertEqual(PROMPT_FILE.suffix, ".md")
        expected = PROMPT_FILE.read_text(encoding="utf-8").strip()

        self.assertEqual(_messages({})[0]["content"], expected)

    def test_missing_prompt_fails_with_a_clear_request_error(self):
        with tempfile.TemporaryDirectory() as directory:
            missing_prompt = Path(directory) / "missing.txt"
            with patch("reporting.kimi.PROMPT_FILE", missing_prompt):
                with self.assertRaises(KimiRequestError):
                    load_system_prompt()

    def test_audit_schema_declares_report_markdown_column(self):
        schema_path = Path(__file__).resolve().parents[1] / "db" / "schema.sql"
        schema = schema_path.read_text(encoding="utf-8")

        self.assertIn("`report_markdown` LONGTEXT", schema)

    def test_model_report_accepts_safe_singular_risk_and_action_aliases(self):
        content = json.dumps({
            "management_summary": "请优先关注成本风险。",
            "key_observations": [],
            "risk_analysis": [{
                "severity": "红",
                "project_code": "PM-001",
                "risk": "建议优先核查并闭环。",
            }],
            "recommended_actions": [{
                "priority": "高",
                "action": "推动成本纠偏计划。",
                "owner": "项目负责人",
                "timeframe": "尽快",
            }],
        }, ensure_ascii=False)

        parsed = parse_model_report(content, allowed_project_codes={"PM-001"})

        self.assertEqual(parsed["risk_analysis"][0]["severity"], "HIGH")
        self.assertEqual(parsed["risk_analysis"][0]["project_codes"], ["PM-001"])
        self.assertEqual(parsed["recommended_actions"][0]["priority"], "P0")

    def test_model_report_filters_progress_claims_when_progress_is_unavailable(self):
        content = json.dumps({
            "management_summary": "当前有十四项预警需要关注。",
            "key_observations": [
                "成本风险需要及时处置。",
                "预算使用率达到 160%。",
                "目前无进度滞后。",
            ],
            "risk_analysis": [],
            "recommended_actions": [{
                "priority": "P1",
                "action": "推动重点风险闭环。",
                "owner_role": "项目负责人",
                "due_window": "尽快",
            }],
        }, ensure_ascii=False)

        parsed = parse_model_report(
            content, allowed_project_codes={"PM-001"}, progress_available=False
        )

        self.assertEqual(parsed["management_summary"], "当前有十四项预警需要关注。")
        self.assertEqual(
            parsed["key_observations"],
            ["成本风险需要及时处置。", "预算使用率达到 160%。"],
        )

    def test_kimi_client_calls_the_configured_openai_endpoint(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, traceback):
                return False

            def read(self):
                return json.dumps({"choices": [{"message": {"content": json.dumps({
                    "management_summary": "请优先关注成本风险。",
                    "key_observations": [],
                    "risk_analysis": [],
                    "recommended_actions": [{
                        "priority": "P1",
                        "action": "持续复核风险处置进度。",
                        "owner_role": "项目负责人",
                        "due_window": "下一周期前",
                    }],
                }, ensure_ascii=False)}}]}).encode("utf-8")

        snapshot = build_report_snapshot(sample_tables(), period="weekly")
        settings = {
            "base_url": "http://kimi.internal/v1",
            "model": "internal-kimi",
            "api_key": "test-key",
            "timeout_seconds": 5,
            "max_tokens": 4096,
        }
        with patch("reporting.kimi.urlopen", return_value=FakeResponse()) as opener:
            KimiClient(settings).generate(snapshot)

        request = opener.call_args.args[0]
        self.assertEqual(request.full_url, "http://kimi.internal/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        request_body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request_body["max_tokens"], 4096)
        self.assertEqual(request_body["chat_template_kwargs"], {"thinking": False})

    def test_kimi_client_omits_max_tokens_when_unlimited(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, traceback):
                return False

            def read(self):
                return json.dumps({"choices": [{"message": {"content": json.dumps({
                    "management_summary": "请优先关注成本风险。",
                    "key_observations": [],
                    "risk_analysis": [],
                    "recommended_actions": [],
                }, ensure_ascii=False)}}]}).encode("utf-8")

        snapshot = build_report_snapshot(sample_tables(), period="weekly")
        settings = {
            "base_url": "http://kimi.internal/v1",
            "model": "internal-kimi",
            "timeout_seconds": 5,
            "max_tokens": None,
        }
        with patch("reporting.kimi.urlopen", return_value=FakeResponse()) as opener:
            KimiClient(settings).generate(snapshot)

        request_body = json.loads(opener.call_args.args[0].data.decode("utf-8"))
        self.assertNotIn("max_tokens", request_body)
        self.assertEqual(request_body["chat_template_kwargs"], {"thinking": False})

    def test_kimi_client_rejects_an_empty_final_content(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, traceback):
                return False

            def read(self):
                return json.dumps({"choices": [{"message": {
                    "content": None,
                    "reasoning_content": "internal reasoning",
                }}]}).encode("utf-8")

        snapshot = build_report_snapshot(sample_tables(), period="weekly")
        settings = {"base_url": "http://kimi.internal/v1", "model": "internal-kimi"}
        with patch("reporting.kimi.urlopen", return_value=FakeResponse()):
            with self.assertRaises(ReportValidationError):
                KimiClient(settings).generate(snapshot)


if __name__ == "__main__":
    unittest.main()
