import unittest

from dashboard.web import build_dashboard_payload, render_dashboard_page


class DashboardWebTests(unittest.TestCase):
    def test_department_rows_are_normalized_and_duplicate_paths_are_collapsed(self):
        payload = build_dashboard_payload(
            {
                "v3_dept": [
                    {
                        "department": "化学研究一室",
                        "project_count": 16,
                        "unique_owner_count": 0,
                        "projects_per_owner": 0,
                        "saturation": "正常",
                    },
                    {
                        "department": "药物研究院-化学药物研究所-化学研究一室",
                        "project_count": 16,
                        "unique_owner_count": 0,
                        "projects_per_owner": 0,
                        "saturation": "正常",
                    },
                    {
                        "department": "化学研究四室",
                        "project_count": 10,
                        "unique_owner_count": 0,
                        "projects_per_owner": 0,
                        "saturation": "正常",
                    },
                ]
            },
            "2026-08-25T10:00:00+08:00",
        )

        departments = payload["people"]["department"]

        self.assertEqual(
            [row["department"] for row in departments],
            ["化学药物研究一室", "化学药物研究四室"],
        )
        self.assertEqual(departments[0]["project_count"], 16)

    def test_dashboard_contains_saturation_donut_and_stacked_yearly_cost_chart(self):
        html = render_dashboard_page({}, "2026-08-25T10:00:00+08:00")

        self.assertIn('id="saturation-chart"', html)
        self.assertIn("function stackedColumns", html)
        self.assertIn("function rateColumns", html)
        self.assertIn("stacked-values", html)
        self.assertIn("set('yearly-cost-chart', stackedColumns", html)
        self.assertIn("set('stage-cost-chart', rateColumns", html)
        self.assertIn("donut(rows(data.people?.department), 'department', 'project_count')", html)
        self.assertIn(".bar-fill { display: block;", html)
        self.assertIn("const formatDateTime", html)
        self.assertIn("set('served-at', `数据读取：${formatDateTime(data.servedAt)}`)", html)

    def test_stage_cost_is_aggregated_from_existing_cost_metric_rows(self):
        payload = build_dashboard_payload(
            {
                "v4_cost": [
                    {
                        "project_code": "A-001",
                        "project_stage": "注册审评",
                        "approved_budget": 100,
                        "cumulative_actual_usage": 40,
                    },
                    {
                        "project_code": "A-002",
                        "project_stage": "注册审评",
                        "approved_budget": 200,
                        "cumulative_actual_usage": 120,
                    },
                    {
                        "project_code": "A-003",
                        "project_stage": None,
                        "approved_budget": 50,
                        "cumulative_actual_usage": 100,
                    },
                ]
            },
            "2026-08-25T10:00:00+08:00",
        )

        stages = payload["cost"]["stage"]

        self.assertEqual([row["project_stage"] for row in stages], ["未填写", "注册审评"])
        self.assertEqual(stages[0]["approved_budget"], 50)
        self.assertEqual(stages[0]["cumulative_actual_usage"], 100)
        self.assertEqual(stages[0]["budget_usage_rate"], 2.0)
        self.assertEqual(stages[1]["approved_budget"], 300)
        self.assertEqual(stages[1]["cumulative_actual_usage"], 160)
        self.assertEqual(stages[1]["budget_usage_rate"], round(160 / 300, 4))


if __name__ == "__main__":
    unittest.main()
