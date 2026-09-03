# -*- coding: utf-8 -*-
"""Regression coverage for the independent formulation/API stage domains."""
import unittest

import pandas as pd

from calc.build import build_all
from stage_resolution import resolve_project_stage, resolve_stage_frame


class StageResolutionTest(unittest.TestCase):
    def test_formulation_uses_only_formulation_stage(self):
        stage, source = resolve_project_stage(
            {"项目类型": "普通制剂", "制剂项目阶段": "已获批", "原料药项目阶段": "转A"}
        )
        self.assertEqual((stage, source), ("已获批", "F1.制剂项目阶段"))

    def test_api_uses_only_f1_stage(self):
        source = {"项目类型": "API", "原料药项目阶段": "F1阶段"}
        self.assertEqual(
            resolve_project_stage(source, {"原料药项目阶段": "F5阶段"}),
            ("F1阶段", "F1.原料药项目阶段"),
        )
        self.assertEqual(resolve_project_stage(source), ("F1阶段", "F1.原料药项目阶段"))
        self.assertEqual(
            resolve_project_stage({"项目类型": "API", "项目阶段": "旧阶段"}),
            (None, "原料药项目阶段未配置"),
        )

    def test_resolved_frame_keeps_domains_separate(self):
        f1 = pd.DataFrame([
            {"项目代码": "F-1", "项目类型": "普通制剂", "制剂项目阶段": "已获批"},
            {"项目代码": "A-1", "项目类型": "API", "原料药项目阶段": "转A"},
        ])
        f5 = pd.DataFrame([{"产品代码": "A-1", "原料药研发阶段": "F5研发"}])
        rows = resolve_stage_frame(f1, f5).set_index("项目代码")
        self.assertEqual(rows.loc["F-1", "阶段类型"], "制剂")
        self.assertEqual(rows.loc["F-1", "项目阶段"], "已获批")
        self.assertEqual(rows.loc["A-1", "阶段类型"], "原料药/辅料")
        self.assertEqual(rows.loc["A-1", "项目阶段"], "转A")

    def test_dashboard_metrics_do_not_combine_stage_domains(self):
        f1 = pd.DataFrame([
            {
                "项目代码": "F-1", "项目类型": "普通制剂", "产品类别": "测试",
                "制剂项目阶段": "已获批",
                "立项总预算": 100.0, "项目负责科室": None,
            },
            {
                "项目代码": "A-1", "项目类型": "API", "产品类别": "测试",
                "原料药项目阶段": "已转A",
                "立项总预算": 100.0, "项目负责科室": None,
            },
        ])
        f3 = pd.DataFrame(columns=["关联项目", "实际使用金额", "费用截止月份"])
        f5 = pd.DataFrame([{"产品代码": "A-1", "原料药项目阶段": "PV中"}])

        tables = build_all(f1, f3, f5)

        self.assertEqual(tables["kpi_overview"].iloc[0]["project_total"], 2)
        self.assertEqual(tables["kpi_overview"].iloc[0]["formulation_project_count"], 1)
        self.assertEqual(tables["kpi_overview"].iloc[0]["stage_completion_rate"], 1.0)
        self.assertEqual(tables["v1_stage_dist"].to_dict("records"), [
            {"project_stage": "已获批", "project_count": 1}
        ])
        self.assertEqual(tables["v1_raw_stage_dist"].to_dict("records"), [
            {"raw_material_stage": "已转A", "project_count": 1}
        ])
        self.assertEqual(
            tables["v4_cost"].set_index("project_code").loc["A-1", "stage_domain"],
            "原料药/辅料",
        )


if __name__ == "__main__":
    unittest.main()
