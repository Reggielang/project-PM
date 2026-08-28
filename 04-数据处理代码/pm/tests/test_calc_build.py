"""回归测试：宜搭日期字段进入大屏计算层后的类型兼容。"""
from datetime import date
import unittest

import pandas as pd

from calc import build


class MilestoneDateTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
