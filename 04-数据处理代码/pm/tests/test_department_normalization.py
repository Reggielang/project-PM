"""部门层级名称规范化的回归测试。"""
import unittest

import pandas as pd

from calc.build import build_v3_dept
from yida.forms import Field


class DepartmentNormalizationTests(unittest.TestCase):
    def test_department_field_keeps_only_the_last_level(self):
        field = Field("department", "DepartmentSelectField", "项目负责科室")

        result = field.decode({
            "department": [{"name": "药物研究院-化学药物研究所-化学研究四室"}],
        })

        self.assertEqual(result, "化学研究四室")

    def test_department_field_keeps_a_name_without_a_hierarchy(self):
        field = Field("department", "DepartmentSelectField", "项目负责科室")

        result = field.decode({"department": [{"name": "化学研究四室"}]})

        self.assertEqual(result, "化学研究四室")

    def test_department_metric_uses_last_level_when_called_without_etl(self):
        f1 = pd.DataFrame([
            {
                "项目负责科室": "药物研究院-化学药物研究所-化学研究四室",
                "工艺人员": "张三",
                "质量人员": "李四",
            },
            {
                "项目负责科室": "药物研究院-其他研究所-化学研究四室",
                "工艺人员": "张三",
                "药理人员": "王五",
            },
        ])

        result = build_v3_dept(f1)

        self.assertEqual(result.to_dict("records"), [{
            "科室": "化学研究四室",
            "项目数": 2,
            "去重负责人数": 3,
            "人均项目数": round(2 / 3, 4),
            "饱和度": "正常",
        }])


if __name__ == "__main__":
    unittest.main()
