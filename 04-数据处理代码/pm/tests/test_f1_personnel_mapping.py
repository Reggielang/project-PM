"""F1 当前人员字段映射的回归测试。"""
import unittest

from yida.forms import TABLES


class F1PersonnelMappingTests(unittest.TestCase):
    def test_current_f1_employee_fields_are_normalized_with_business_labels(self):
        row = TABLES["F1"].normalize({
            "employeeField_msypobk8": ["项目负责人甲"],
            "employeeField_mss9egan": ["工艺甲", "工艺乙"],
            "employeeField_mtbeup5e": ["质量甲"],
            "employeeField_mtbeup5f": ["药理甲"],
        })

        self.assertEqual(row["项目负责人"], "项目负责人甲")
        self.assertEqual(row["工艺/合成/发酵人员"], "工艺甲、工艺乙")
        self.assertEqual(row["质量人员"], "质量甲")
        self.assertEqual(row["其他/药理人员"], "药理甲")


if __name__ == "__main__":
    unittest.main()
