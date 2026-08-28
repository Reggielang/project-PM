"""Server-rendered interactive pipeline dashboard tests."""
import unittest

from pipeline.web import build_pipeline_payload, render_pipeline_page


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
                "status_source": "F5.原料药研发阶段",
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

        payload = build_pipeline_payload(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertEqual(payload["overview"]["stageCompletion"]["completedProjectCount"], 1)
        self.assertEqual(payload["overview"]["stageCompletion"]["rate"], 0.3333)
        self.assertEqual(payload["overview"]["health"]["costCounts"], {
            "GREEN": 1, "YELLOW": 1, "RED": 1, "UNKNOWN": 0,
        })
        self.assertFalse(payload["overview"]["health"]["progressRagAvailable"])
        self.assertEqual(payload["overview"]["stageOrbit"][0]["projectCount"], 1)
        self.assertEqual(payload["overview"]["stageOrbit"][4]["projectCount"], 1)
        self.assertEqual(payload["overview"]["stageOrbit"][6]["projectCount"], 1)
        self.assertEqual(payload["cost"]["budgetYuan"], 4000000)
        self.assertEqual(payload["cost"]["actualYuan"], 3200000)
        self.assertEqual(payload["cost"]["overspendYuan"], 500000)
        self.assertEqual(payload["cost"]["topOverspend"][0]["project_code"], "P-002")
        self.assertEqual(payload["people"]["memberRows"][0]["memberName"], "张三")
        self.assertEqual(payload["people"]["memberRows"][0]["projectCount"], 2)
        self.assertEqual(payload["people"]["departmentRows"][0]["departmentName"], "化学研究一室")

    def test_render_escapes_database_text_before_embedding_inline_json(self):
        self.snapshot["projects"][0]["project_name"] = "</script><img src=x>"

        html = render_pipeline_page(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertIn('data-page="pipeline-dashboard"', html)
        self.assertIn("\\u003c/script\\u003e", html)
        self.assertNotIn("</script><img", html)

    def test_render_contains_all_approved_dashboard_views_and_drilldown_surface(self):
        html = render_pipeline_page(self.snapshot, "2026-08-26T10:01:00+08:00")

        for view in ("overview", "projects", "stages", "cost", "people"):
            self.assertIn(f'data-view="{view}"', html)
            self.assertIn(f'id="{view}"', html)
        self.assertIn('id="stage-orbit"', html)
        self.assertIn('id="health-distribution"', html)
        self.assertIn('id="cost-by-type"', html)
        self.assertIn('id="owner-load"', html)
        self.assertIn('id="project-dialog"', html)


if __name__ == "__main__":
    unittest.main()
