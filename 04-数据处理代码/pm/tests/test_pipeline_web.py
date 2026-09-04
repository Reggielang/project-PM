"""Server-rendered interactive pipeline dashboard tests."""
from decimal import Decimal
import unittest

from pipeline import web as pipeline_web
from pipeline.payload import build_pipeline_payload
from pipeline.web import render_pipeline_page


def _rendered_page(snapshot, served_at):
    """Render the HTML plus every linked static asset, mirroring the browser view."""
    html = render_pipeline_page(snapshot, served_at)
    for name in pipeline_web.PIPELINE_STATIC_FILES:
        content, _media_type = pipeline_web.read_pipeline_static(name)
        html += content
    return html


class PipelineWebTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = {
            "run": {
                "sync_id": "sync-001",
                "published_at": "2026-08-26 10:00:00",
                "source_read_at": "2026-08-26 09:59:00",
                "quality_json": '{"api_stage_missing_count":0}',
            },
            "projects": [{
                "project_code": "API-001",
                "project_name": "原料药项目",
                "project_type": "API",
                "project_status": "PV中",
                "status_source": "F1.原料药项目阶段",
                "health": "GREEN",
                "health_reason": "成本执行正常",
                "approved_budget_yuan": 1000000,
                "actual_usage_yuan": 200000,
            }],
            "milestones": [{
                "project_code": "API-001",
                "milestone_code": "registration",
                "milestone_name": "注册申报",
                "target_date": "2026-12-31 00:00:00",
                "is_completed": 0,
                "is_current": 1,
            }],
        }

    def test_payload_combines_snapshot_projects_and_milestones(self):
        payload = build_pipeline_payload(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertTrue(payload["available"])
        self.assertEqual(payload["projectCount"], 1)
        self.assertEqual(payload["projects"][0]["milestones"][0]["milestone_code"], "registration")
        self.assertEqual(payload["sync"]["quality"]["api_stage_missing_count"], 0)

    def test_payload_requires_both_status_and_actual_date_to_close_followups(self):
        self.snapshot["issues"] = [{
            "source_instance_id": "issue-1", "project_code": "API-001", "project_name": "原料药项目",
            "status": "已闭环", "planned_close_at": "2026-08-20", "closed_at": None,
        }]
        self.snapshot["risks"] = [{
            "source_instance_id": "risk-1", "project_code": "API-001", "project_name": "原料药项目",
            "status": "已整改", "risk_level": "高", "planned_close_at": "2026-08-20", "closed_at": "2026-08-19",
        }]

        payload = build_pipeline_payload(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertFalse(payload["issues"]["rows"][0]["isClosed"])
        self.assertTrue(payload["issues"]["rows"][0]["statusDateMismatch"])
        self.assertTrue(payload["issues"]["rows"][0]["isOverdue"])
        self.assertTrue(payload["risks"]["rows"][0]["isClosed"])
        self.assertEqual(payload["risks"]["summary"]["highRisk"], 1)

    def test_issue_rows_use_priority_order_after_closure_flags(self):
        self.snapshot["issues"] = [
            {
                "source_instance_id": "issue-low", "project_code": "API-001",
                "project_name": "低优先级问题", "status": "处理中",
                "priority_order": 20, "planned_close_at": "2026-09-30",
            },
            {
                "source_instance_id": "issue-high", "project_code": "API-001",
                "project_name": "高优先级问题", "status": "处理中",
                "priority_order": 1, "planned_close_at": "2026-09-30",
            },
        ]

        payload = build_pipeline_payload(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertEqual(
            [row["source_instance_id"] for row in payload["issues"]["rows"]],
            ["issue-high", "issue-low"],
        )

    def test_payload_calculates_overview_cost_and_people_from_one_snapshot(self):
        self.snapshot["projects"] = [
            {
                "project_code": "P-001",
                "project_name": "制剂项目",
                "project_type": "普通制剂",
                "project_status": "处方工艺开发",
                "health": "GREEN",
                "approved_budget_yuan": 1000000,
                "actual_usage_yuan": 200000,
                "overspend_yuan": 0,
                "owner_name": "张三",
                "team_member_names": "张三、李四",
                "department_name": "化学研究一室",
            },
            {
                "project_code": "P-002",
                "project_name": "原料药项目",
                "project_type": "API",
                "project_status": "注册审评",
                "health": "RED",
                "approved_budget_yuan": 2000000,
                "actual_usage_yuan": 2500000,
                "overspend_yuan": 500000,
                "owner_name": "李四",
                "team_member_names": "李四、王五",
                "department_name": "化学研究二室",
            },
            {
                "project_code": "P-003",
                "project_name": "已获批项目",
                "project_type": "普通制剂",
                "project_status": "已获批",
                "health": "YELLOW",
                "approved_budget_yuan": 1000000,
                "actual_usage_yuan": 500000,
                "overspend_yuan": 0,
                "owner_name": "张三",
                "team_member_names": "张三、赵六",
                "department_name": "化学研究一室",
            },
        ]
        milestones = []
        names = {
            "formulation": "处方工艺",
            "nonclinical": "非临床研究",
            "clinical": "临床研究",
            "validation": "工艺验证",
            "registration": "注册申报",
            "supplement": "发补回复",
            "approval": "产品获批",
        }
        codes = list(names)
        for index, code in enumerate(codes):
            milestones.append({
                "project_code": "P-001",
                "milestone_code": code,
                "milestone_name": names[code],
                "is_completed": 0,
                "is_current": int(index == 0),
            })
            milestones.append({
                "project_code": "P-002",
                "milestone_code": code,
                "milestone_name": names[code],
                "is_completed": int(index < 4),
                "is_current": int(index == 4),
            })
            milestones.append({
                "project_code": "P-003",
                "milestone_code": code,
                "milestone_name": names[code],
                "is_completed": 1,
                "is_current": 0,
            })
        self.snapshot["milestones"] = milestones
        self.snapshot["annual_costs"] = [{
            "year": 2026, "annual_budget_yuan": 3000000,
            "actual_usage_yuan": 3200000, "usage_rate": 1.0667,
            "variance_yuan": 200000,
        }]

        payload = build_pipeline_payload(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertEqual(payload["overview"]["stageCompletion"]["completedProjectCount"], 1)
        self.assertEqual(payload["overview"]["stageCompletion"]["rate"], 0.5)
        self.assertEqual(
            payload["overview"]["stageCompletion"]["byDomain"]["原料药/辅料"]["rate"],
            0.0,
        )
        self.assertEqual(payload["overview"]["health"]["costCounts"], {
            "GREEN": 1, "YELLOW": 1, "RED": 1, "UNKNOWN": 0,
        })
        self.assertFalse(payload["overview"]["health"]["progressRagAvailable"])
        self.assertEqual(payload["overview"]["stageOrbit"][0]["projectCount"], 1)
        self.assertEqual(payload["overview"]["stageOrbit"][4]["projectCount"], 1)
        self.assertEqual(payload["overview"]["stageOrbit"][6]["projectCount"], 1)
        self.assertEqual(payload["overview"]["stageBars"]["制剂"], [
            {"stageName": "处方工艺开发", "projectCount": 1},
            {"stageName": "已获批", "projectCount": 1},
        ])
        self.assertEqual(payload["overview"]["stageBars"]["原料药/辅料"], [
            {"stageName": "注册审评", "projectCount": 1},
        ])
        self.assertEqual(payload["cost"]["budgetYuan"], 4000000)
        self.assertEqual(payload["cost"]["actualYuan"], 3200000)
        self.assertEqual(payload["cost"]["overspendYuan"], 500000)
        self.assertEqual(payload["cost"]["topOverspend"][0]["project_code"], "P-002")
        self.assertEqual(payload["cost"]["annual"][0]["varianceYuan"], 200000)
        self.assertEqual(payload["people"]["memberRows"][0]["memberName"], "张三")
        self.assertEqual(payload["people"]["memberRows"][0]["projectCount"], 2)
        self.assertEqual(payload["people"]["departmentRows"][0]["departmentName"], "化学研究一室")
        self.assertEqual(
            {(row["stageDomain"], row["stageName"]) for row in payload["people"]["stageRows"]},
            {("制剂", "处方工艺开发"), ("制剂", "已获批"), ("原料药/辅料", "注册审评")},
        )

    def test_render_escapes_database_text_before_embedding_inline_json(self):
        self.snapshot["projects"][0]["project_name"] = "</script><img src=x>"

        html = render_pipeline_page(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertIn('data-page="pipeline-dashboard"', html)
        self.assertIn("\\u003c/script\\u003e", html)
        self.assertNotIn("</script><img", html)

    def test_render_normalizes_decimal_annual_snapshot_values(self):
        self.snapshot["annual_costs"] = [{
            "year": 2026,
            "annual_budget_yuan": Decimal("3000000.0000"),
            "actual_usage_yuan": Decimal("3200000.0000"),
            "usage_rate": Decimal("1.0667"),
            "variance_yuan": Decimal("200000.0000"),
        }]

        payload = build_pipeline_payload(self.snapshot, "2026-08-26T10:01:00+08:00")
        self.assertEqual(payload["cost"]["annual"][0]["usageRate"], 1.0667)

        html = render_pipeline_page(self.snapshot, "2026-08-26T10:01:00+08:00")
        self.assertIn('"usageRate":1.0667', html)

    def test_people_use_persisted_dingtalk_departments_not_project_department(self):
        self.snapshot["projects"] = [{
            "project_code": "P-USER-001",
            "project_name": "人员科室项目",
            "project_type": "普通制剂",
            "project_status": "研发中",
            "health": "GREEN",
            "approved_budget_yuan": 100,
            "actual_usage_yuan": 10,
            "overspend_yuan": 0,
            "owner_name": "负责人甲",
            "owner_user_id": "owner-user-1",
            "owner_department_name": "化学研究四室",
            "department_name": "化学研究一室",
            "team_member_names": "成员甲、成员乙",
            "team_member_user_ids_json": '["member-user-1","member-user-2"]',
            "milestones": [],
        }]
        self.snapshot["milestones"] = []
        self.snapshot["persons"] = [
            {"user_id": "member-user-1", "user_name": "成员甲", "department_name": "化学研究二室", "lookup_status": "OK"},
            {"user_id": "member-user-2", "user_name": "成员乙", "department_name": "化学研究二室", "lookup_status": "OK"},
            {"user_id": "owner-user-1", "user_name": "负责人甲", "department_name": "化学研究四室", "lookup_status": "OK"},
        ]

        payload = build_pipeline_payload(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertEqual(payload["people"]["memberRows"][0]["departmentName"], "化学研究二室")
        self.assertEqual(payload["people"]["departmentRows"][0]["departmentName"], "化学研究二室")
        self.assertNotIn("化学研究一室", [row["departmentName"] for row in payload["people"]["departmentRows"]])

    def test_people_use_userid_identity_when_names_are_shared(self):
        self.snapshot["projects"] = [{
            "project_code": "P-SAME-NAME",
            "project_name": "同名人员项目",
            "project_type": "普通制剂",
            "project_status": "研发中",
            "health": "GREEN",
            "approved_budget_yuan": 100,
            "actual_usage_yuan": 10,
            "overspend_yuan": 0,
            "owner_name": "负责人甲",
            "team_member_names": "张伟、张伟",
            "team_member_user_ids_json": '["user-a","user-b"]',
            "milestones": [],
        }]
        self.snapshot["milestones"] = []
        self.snapshot["persons"] = [
            {"user_id": "user-a", "user_name": "张伟", "department_name": "化学研究一室", "lookup_status": "OK"},
            {"user_id": "user-b", "user_name": "张伟", "department_name": "化学研究二室", "lookup_status": "OK"},
        ]

        payload = build_pipeline_payload(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertEqual(len(payload["people"]["memberRows"]), 2)
        self.assertEqual(
            {row["departmentName"] for row in payload["people"]["memberRows"]},
            {"化学研究一室", "化学研究二室"},
        )

    def test_migrated_legacy_snapshot_keeps_department_fallback_until_refresh(self):
        self.snapshot["run"]["quality_json"] = "{}"
        self.snapshot["projects"] = [{
            "project_code": "P-LEGACY",
            "project_name": "历史快照",
            "project_type": "普通制剂",
            "project_status": "研发中",
            "health": "GREEN",
            "approved_budget_yuan": 100,
            "actual_usage_yuan": 10,
            "overspend_yuan": 0,
            "owner_name": "负责人",
            "team_member_names": "成员甲",
            "department_name": "化学研究一室",
        }]
        self.snapshot["milestones"] = []
        self.snapshot["persons"] = []

        payload = build_pipeline_payload(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertEqual(payload["people"]["memberRows"][0]["departmentName"], "化学研究一室")

    def test_render_contains_all_approved_dashboard_views_and_drilldown_surface(self):
        raw_html = render_pipeline_page(self.snapshot, "2026-08-26T10:01:00+08:00")
        html = _rendered_page(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertIn('href="/pipeline/static/pipeline.css"', raw_html)
        for name in ("pipeline-common.js", "pipeline-ai.js", "pipeline-dashboard.js"):
            self.assertIn(f'src="/pipeline/static/{name}"', raw_html)
        self.assertIn('window.__PIPELINE_DATA__ = {"available"', raw_html)
        self.assertEqual(render_pipeline_page(self.snapshot, "2026-08-26T10:01:00+08:00").count('__PIPELINE_PAYLOAD__'), 0)
        for view in ("overview", "progress", "cost", "people", "issues", "risks"):
            self.assertIn(f'data-view="{view}"', html)
            self.assertIn(f'id="{view}"', html)
        self.assertNotIn('data-view="projects"', html)
        self.assertNotIn('id="stage-orbit"', html)
        self.assertIn('id="formulation-stage-bars"', html)
        self.assertIn('id="raw-stage-bars"', html)
        self.assertIn('id="annual-cost-rows"', html)
        self.assertIn('id="stage-people-chart"', html)
        self.assertIn('class="progress-groups"', html)
        self.assertIn('progress-domain-group', html)
        self.assertIn('const progressMilestones =', html)
        self.assertIn('计划节点看板', html)
        self.assertIn('id="open-directive"', html)
        self.assertIn('id="health-distribution"', html)
        self.assertIn('id="cost-by-type"', html)
        self.assertIn('id="owner-load"', html)
        self.assertIn('id="project-dialog"', html)
        self.assertIn('id="issue-list"', html)
        self.assertIn('id="risk-list"', html)
        self.assertIn('id="risk-system-rows"', html)

    def test_render_places_cost_context_before_risk_projects_and_exposes_sortable_people_linkage(self):
        html = _rendered_page(self.snapshot, "2026-08-26T10:01:00+08:00")

        overview = html[html.index('id="overview"'):html.index('id="progress"')]
        self.assertLess(overview.index('id="health-distribution"'), overview.index('id="focus-heading"'))
        self.assertLess(overview.index('id="overview-budget-by-type"'), overview.index('id="focus-heading"'))
        self.assertIn('class="overview-cost-grid"', overview)
        self.assertNotIn('overview-aside', overview)
        self.assertIn('data-project-sort="project_code"', html)
        self.assertIn('data-project-sort="budget_usage_rate"', html)
        self.assertIn('function sortedProjects(', html)
        self.assertIn('id="stage-people-chart"', html)
        self.assertIn('data-people-stage', html)
        self.assertIn('id="clear-people-stage-filter"', html)
        self.assertIn('function filteredPeopleMembers(', html)
        people = html[html.index('id="people"'):html.index('id="issues"')]
        self.assertLess(people.index('id="stage-people-chart"'), people.index('class="people-grid"'))
        self.assertIn('.people-grid > .stack{align-content:start;align-self:start}', html)

    def test_render_keeps_business_explanation_next_to_each_dashboard_block(self):
        html = render_pipeline_page(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertGreaterEqual(html.count('class="business-definition"'), 10)
        self.assertIn('制剂和原料药/辅料分开统计', html)
        self.assertIn('制剂与原料药/辅料分别按各自 F1 阶段统计', html)
        self.assertIn('实际花费占计划投入的比例', html)
        self.assertNotIn('F1 / F2 / F3 / F5 · 只读展示', html)

    def test_render_moves_warning_summary_to_cost_view_without_detail_table(self):
        html = render_pipeline_page(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertNotIn('id="warning-center"', html)
        self.assertIn('id="cost-warning-center"', html)
        self.assertNotIn('id="warning-list"', html)
        cost_view = html[html.index('id="cost"'):html.index('id="people"')]
        self.assertIn('class="warning-summary-grid"', cost_view)
        self.assertIn('成本预警概览', html)
        self.assertIn('进度风险暂不可判定', html)

    def test_render_exposes_person_project_drilldown_and_keeps_department_content_outside_header(self):
        html = _rendered_page(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertIn('id="person-dialog"', html)
        self.assertIn('data-person-key', html)
        self.assertIn('function openPerson(', html)
        self.assertIn(
            '<div class="card-header"><div><h2 class="card-title">科室覆盖</h2></div></div><div id="department-load"',
            html,
        )

    def test_render_uses_reference_typography_tokens_for_body_and_numbers(self):
        html = _rendered_page(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertIn('--body: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", Arial, sans-serif;', html)
        self.assertIn('--number: "Bahnschrift", "DIN Alternate", "Segoe UI", "Microsoft YaHei UI", sans-serif;', html)
        self.assertIn('font: 14px/1.5 var(--body);', html)
        self.assertIn('font: 760 34px/1 var(--number);', html)

    def test_render_uses_compact_reference_sidebar_with_svg_navigation_icons(self):
        html = _rendered_page(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertIn('<aside class="sidebar" aria-label="研发管线管理导航">', html)
        self.assertIn('grid-template-columns:236px minmax(0,1fr)', html)
        self.assertIn('class="nav-icon" aria-hidden="true"><svg', html)
        self.assertIn('box-shadow:inset 3px 0 0 #2f6fed', html)
        self.assertIn('<small>数据快照</small>', html)

    def test_render_exposes_a_safe_right_side_ai_chat_drawer_without_new_sidebar_item(self):
        html = _rendered_page(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertIn('id="open-ai-chat"', html)
        self.assertIn('id="ai-chat-drawer"', html)
        self.assertIn('id="ai-chat-input"', html)
        self.assertIn('id="ai-chat-stop"', html)
        self.assertNotIn('id="ai-chat-retry"', html)
        self.assertIn("/pipeline/ai/stream", html)
        self.assertIn("function appendAiMessage", html)
        self.assertIn("function renderAiMarkdown", html)
        self.assertIn("function appendInlineMarkdown", html)
        self.assertIn("function normalizeAiBusinessTerms", html)
        self.assertIn("function renderAiSource", html)
        self.assertIn("此为建议", html)
        self.assertIn("F9风险预警表数据", html)
        self.assertIn("[（(]\\s*pipeline_risk_snapshots\\s*[）)]", html)
        self.assertIn("pipeline_[a-z0-9_]+", html)
        self.assertIn("event === 'done'", html)
        self.assertIn("answer.dataset.markdown", html)
        self.assertIn("ai-md-table", html)
        self.assertIn("ai-rag-red", html)
        self.assertIn("ai-rag-yellow", html)
        self.assertIn("ai-rag-green", html)
        self.assertIn("回答来源：Kimi大模型", html)
        self.assertIn("回答来源：系统数据摘要", html)
        self.assertNotIn("本次回答来源：Kimi 大模型流式分析", html)
        self.assertNotIn("ai-chat-answer').innerHTML", html)
        self.assertNotIn("answer.innerHTML", html)


if __name__ == "__main__":
    unittest.main()
