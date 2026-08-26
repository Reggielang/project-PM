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

    def test_render_escapes_database_text_before_embedding_inline_json(self):
        self.snapshot["projects"][0]["project_name"] = "</script><img src=x>"

        html = render_pipeline_page(self.snapshot, "2026-08-26T10:01:00+08:00")

        self.assertIn('data-page="pipeline-dashboard"', html)
        self.assertIn("\\u003c/script\\u003e", html)
        self.assertNotIn("</script><img", html)


if __name__ == "__main__":
    unittest.main()
