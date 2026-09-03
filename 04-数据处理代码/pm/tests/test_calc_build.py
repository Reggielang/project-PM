"""回归测试：宜搭日期字段进入大屏计算层后的类型兼容。"""
from datetime import date
import unittest

import pandas as pd

from calc import build


class MilestoneDateTests(unittest.TestCase):
    def test_dashboard_tables_ignore_f1_rows_without_project_code(self):
        f1 = pd.DataFrame([
            {
                "项目代码": "VALID-001",
                "项目类型": "普通制剂",
                "制剂项目阶段": "已获批",
                "项目阶段": "已获批",
                "立项总预算": 100,
                "项目负责科室": "化学研究一室",
                "产品类别": "测试",
                "年度预算-2026": 100,
            },
            {
                "项目代码": None,
                "项目类型": "普通制剂",
                "制剂项目阶段": "已获批",
                "项目阶段": "已获批",
                "立项总预算": 200,
                "项目负责科室": "化学研究一室",
                "产品类别": "测试",
                "年度预算-2026": 200,
            },
            {
                "项目代码": "   ",
                "项目类型": "普通制剂",
                "制剂项目阶段": "已获批",
                "项目阶段": "已获批",
                "立项总预算": 300,
                "项目负责科室": "化学研究一室",
                "产品类别": "测试",
                "年度预算-2026": 300,
            },
        ])
        f3 = pd.DataFrame(columns=["关联项目", "实际使用金额", "费用截止月份"])

        tables = build.build_all(f1, f3)

        self.assertEqual(tables["kpi_overview"].iloc[0]["project_total"], 1)
        self.assertEqual(len(tables["v4_cost"]), 1)
        for name, frame in tables.items():
            if "project_code" in frame.columns:
                self.assertFalse(frame["project_code"].isna().any(), name)
                self.assertFalse(frame["project_code"].astype(str).str.strip().eq("").any(), name)

    def test_deviation_calculation_accepts_yida_datetime_text(self):
        f1 = pd.DataFrame([{
            "项目代码": "AC051",
            "项目阶段": "待启动",
            "总体进度目标-处方工艺": "2026-08-27 00:00:00",
        }])

        result = build._dev_df(f1)

        self.assertEqual(result.iloc[0]["目标日期"], date(2026, 8, 27))
        self.assertEqual(
            result.iloc[0]["偏差天数"],
            max((build.TODAY - date(2026, 8, 27)).days, 0),
        )

    def test_current_clinical_be_milestone_field_is_read(self):
        f1 = pd.DataFrame([{
            "项目代码": "AC051",
            "项目阶段": "待启动",
            "总体进度目标时间-临床研究/BE": "2026-08-27 00:00:00",
        }])

        result = build._dev_df(f1)

        clinical = result[result["阶段"] == "临床研究"].iloc[0]
        self.assertEqual(clinical["目标日期"], date(2026, 8, 27))

    def test_invalid_milestone_date_is_treated_as_unconfigured(self):
        f1 = pd.DataFrame([{
            "项目代码": "AC051",
            "项目阶段": "待启动",
            "总体进度目标-处方工艺": "not-a-date",
        }])

        result = build._dev_df(f1)

        self.assertTrue(result.empty)

    def test_non_scalar_milestone_value_is_treated_as_unconfigured(self):
        f1 = pd.DataFrame([{
            "项目代码": "AC051",
            "项目阶段": "待启动",
            "总体进度目标-处方工艺": {"unexpected": "2026-08-27"},
        }])

        result = build._dev_df(f1)

        self.assertTrue(result.empty)

    def test_cost_variance_keeps_negative_under_budget_value(self):
        f1 = pd.DataFrame([{
            "项目代码": "UNDER-001",
            "项目类型": "普通制剂",
            "制剂项目阶段": "研发中",
            "产品类别": "测试",
            "项目负责科室": None,
            "立项总预算": 100,
        }])
        f3 = pd.DataFrame([{
            "关联项目": "UNDER-001",
            "实际使用金额": 80,
        }])

        result = build.build_all(f1, f3)["v4_cost"]

        self.assertEqual(result.iloc[0]["overspend_amount"], -20)


if __name__ == "__main__":
    unittest.main()
