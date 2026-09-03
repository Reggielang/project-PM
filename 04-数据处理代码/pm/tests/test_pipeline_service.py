import unittest

import pandas as pd

from pipeline.service import build_followup_snapshots, build_pipeline_snapshot
from yida.forms import TABLES


class PipelineSnapshotTests(unittest.TestCase):
    def test_builds_real_statuses_and_costs_from_f1_f3_and_f5(self):
        f1 = pd.DataFrame([
            {
                "inst_id": "F1-FORM-001",
                "项目代码": "FORM-001",
                "产品名称": "制剂项目",
                "项目类型": "普通制剂",
                "制剂项目阶段": "注册审评",
                "项目负责人": "孙七",
                "工艺/合成/发酵人员": "张三、李四",
                "质量人员": "李四、王五",
                "其他/药理人员": "赵六",
                "项目负责科室": "药物研究院-化学药物研究所-化学研究四室",
                "立项总预算": 100.0,
                "立项通过时间": "2026-01-01 00:00:00",
                "_modified_time": "2026-01-02T03:04:05Z",
                "总体进度目标时间-处方工艺": "2026-02-01 00:00:00",
            },
            {
                "inst_id": "F1-API-001",
                "项目代码": "API-001",
                "产品名称": "原料药项目",
                "项目类型": "API",
                "原料药项目阶段": "申报资料撰写及稳定性考察",
                "立项总预算": 80.0,
            },
        ])
        f3 = pd.DataFrame([
            {"关联项目": "FORM-001", "实际使用金额": 120.0},
            {"关联项目": "API-001", "实际使用金额": 40.0},
            {"关联项目": "UNKNOWN", "实际使用金额": 999.0},
        ])
        f5 = pd.DataFrame([
            {
                "inst_id": "F5-API-001",
                "产品代码": "API-001",
                "制剂项目阶段": "申报资料撰写及稳定性考察",
                "原料药项目阶段": "",
                "原料药研发阶段": "PV中",
                "管线类型": "研发阶段",
            }
        ])
        f2 = pd.DataFrame([
            {
                "inst_id": "F2-OLD",
                "关联项目": "FORM-001",
                "填报周期-周": "2026-02-01 00:00:00",
                "阶段进度": "旧进展",
            },
            {
                "inst_id": "F2-NEW",
                "关联项目": "FORM-001",
                "填报周期-周": "2026-02-08 00:00:00",
                "阶段进度": "最新进展",
                "下一里程碑": "注册申报",
            },
        ])

        projects, milestones, quality = build_pipeline_snapshot(f1, f2, f3, f5)
        by_code = {row["project_code"]: row for row in projects}

        self.assertEqual(by_code["FORM-001"]["project_status"], "注册审评")
        self.assertEqual(by_code["FORM-001"]["status_source"], "F1.制剂项目阶段")
        self.assertEqual(by_code["FORM-001"]["actual_usage_yuan"], 120.0)
        self.assertEqual(by_code["FORM-001"]["owner_name"], "孙七")
        self.assertEqual(by_code["FORM-001"]["team_member_names"], "张三、李四、王五、赵六")
        self.assertEqual(by_code["FORM-001"]["team_size"], 4)
        self.assertEqual(by_code["FORM-001"]["source_f1_modified_at"], "2026-01-02 11:04:05")
        self.assertEqual(by_code["FORM-001"]["latest_stage_update"], "最新进展")
        self.assertEqual(by_code["API-001"]["project_status"], "申报资料撰写及稳定性考察")
        self.assertEqual(by_code["API-001"]["status_source"], "F1.原料药项目阶段")
        self.assertEqual(by_code["API-001"]["pipeline_type"], "研发阶段")
        self.assertEqual(by_code["API-001"]["budget_usage_rate"], 0.5)
        self.assertEqual(quality["f3_unmatched_project_count"], 1)
        self.assertEqual(len(milestones), 14)
        formulation_milestones = [row for row in milestones if row["project_code"] == "FORM-001"]
        self.assertEqual(formulation_milestones[0]["is_completed"], 1)
        self.assertEqual(formulation_milestones[1]["is_completed"], 0)
        self.assertEqual(formulation_milestones[1]["is_current"], 1)

    def test_marks_api_rows_without_raw_material_stage_as_missing(self):
        f1 = pd.DataFrame([{
            "项目代码": "API-EMPTY",
            "产品名称": "待补充原料药阶段项目",
            "项目类型": "API",
            "项目阶段": "注册审评",
        }])
        f5 = pd.DataFrame([{"产品代码": "API-EMPTY"}])

        projects, _milestones, quality = build_pipeline_snapshot(
            f1, pd.DataFrame(), pd.DataFrame(), f5
        )

        self.assertEqual(projects[0]["project_status"], "原料药项目阶段未配置")
        self.assertEqual(projects[0]["status_source"], "原料药项目阶段未配置")
        self.assertEqual(quality["api_stage_missing_count"], 1)

    def test_marks_formulation_rows_without_formulation_stage_as_missing(self):
        f1 = pd.DataFrame([{
            "项目代码": "FORM-EMPTY",
            "产品名称": "待补充制剂阶段项目",
            "项目类型": "普通制剂",
            "项目阶段": "旧值",
        }])

        projects, _milestones, quality = build_pipeline_snapshot(
            f1, pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
        )

        self.assertEqual(projects[0]["project_status"], "制剂项目阶段未配置")
        self.assertEqual(projects[0]["status_source"], "F1.制剂项目阶段未配置")
        self.assertEqual(quality["formulation_stage_missing_count"], 1)

    def test_later_milestone_date_marks_prior_blank_nodes_complete(self):
        f1 = pd.DataFrame([{
            "项目代码": "GAP-001",
            "产品名称": "存在日期跳跃的项目",
            "项目类型": "普通制剂",
            "制剂项目阶段": "工艺验证",
            "总体进度目标时间-工艺验证": "2026-08-28 00:00:00",
        }])

        projects, milestones, _quality = build_pipeline_snapshot(
            f1, pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
        )

        rows = [row for row in milestones if row["project_code"] == "GAP-001"]
        self.assertEqual([row["is_completed"] for row in rows[:4]], [1, 1, 1, 1])
        self.assertEqual(rows[4]["is_current"], 1)
        self.assertEqual(rows[4]["is_completed"], 0)
        self.assertIsNone(rows[1]["target_date"])

    def test_persists_owner_and_team_userids_without_using_names_as_identity(self):
        f1 = pd.DataFrame([{
            "项目代码": "FORM-ID-001",
            "产品名称": "带人员 ID 的项目",
            "项目类型": "普通制剂",
            "制剂项目阶段": "注册审评",
            "项目负责人": "负责人甲",
            "工艺/合成/发酵人员": "工艺甲、质量兼任",
            "质量人员": "质量兼任",
            "其他/药理人员": "药理甲",
            "_raw": {
                "employeeField_msypobk8": ["负责人甲"],
                "employeeField_msypobk8_id": ["owner-user-1"],
                "employeeField_mss9egan": ["工艺甲", "质量兼任"],
                "employeeField_mss9egan_id": ["process-user-1", "shared-user-1"],
                "employeeField_mtbeup5e": ["质量兼任"],
                "employeeField_mtbeup5e_id": ["shared-user-1"],
                "employeeField_mtbeup5f": ["药理甲"],
                "employeeField_mtbeup5f_id": ["pharm-user-1"],
            },
        }])

        projects, _milestones, _quality = build_pipeline_snapshot(
            f1, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(),
            directory={"owner-user-1": {"department_name": "化学研究四室"}},
        )

        project = projects[0]
        self.assertEqual(project["owner_user_id"], "owner-user-1")
        self.assertEqual(project["owner_department_name"], "化学研究四室")
        self.assertEqual(project["team_member_names"], "工艺甲、质量兼任、药理甲")
        self.assertEqual(project["team_member_user_ids_json"], '["process-user-1","shared-user-1","pharm-user-1"]')

    def test_deduplicates_f1_project_codes_using_latest_modified_row(self):
        f1 = pd.DataFrame([
            {
                "inst_id": "F1-AV319-OLD",
                "项目代码": "AV319",
                "产品名称": "旧项目名称",
                "项目类型": "普通制剂",
                "制剂项目阶段": "研发中",
                "_modified_time": "2026-08-01 10:00:00",
            },
            {
                "inst_id": "F1-AV319-NEW",
                "项目代码": "AV319",
                "产品名称": "新项目名称",
                "项目类型": "普通制剂",
                "制剂项目阶段": "注册审评",
                "_modified_time": "2026-08-02 10:00:00",
            },
        ])

        projects, milestones, quality = build_pipeline_snapshot(
            f1, pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
        )

        self.assertEqual(len(projects), 1)
        self.assertEqual(projects[0]["source_f1_instance_id"], "F1-AV319-NEW")
        self.assertEqual(projects[0]["project_name"], "新项目名称")
        self.assertEqual(len(milestones), 7)
        self.assertEqual(quality["f1_duplicate_project_code_count"], 1)
        self.assertEqual(quality["f1_duplicate_project_codes"], ["AV319"])

    def test_builds_followups_with_exact_project_code_and_reports_source_duplicates(self):
        f1 = pd.DataFrame([{
            "项目代码": "FORM-001", "产品名称": "制剂项目", "_modified_time": "2026-08-01 09:00:00",
        }])
        f8 = pd.DataFrame([
            {
                "inst_id": "issue-1", "关联项目": "FORM-001", "问题类型": "技术问题",
                "问题描述": "旧描述", "优先级排序": 3, "当前状态": "处理中", "_modified_time": "2026-08-01 09:00:00",
            },
            {
                "inst_id": "issue-1", "关联项目": "FORM-001", "问题类型": "技术问题",
                "问题描述": "新描述", "优先级排序": 2, "当前状态": "处理中", "_modified_time": "2026-08-02 09:00:00",
            },
        ])
        f9 = pd.DataFrame([{
            "inst_id": "risk-1", "关联项目": "NOT-IN-F1", "预警类型": "合规风险",
            "风险等级": "高", "风险描述": "待核查", "当前状态": "待整改",
        }])

        issues, risks, quality = build_followup_snapshots(f1, f8, f9, "sync-001")

        self.assertEqual(issues[0]["project_name"], "制剂项目")
        self.assertEqual(issues[0]["description"], "新描述")
        self.assertEqual(issues[0]["priority_order"], 2)
        self.assertEqual(quality["f8_duplicate_instance_id_count"], 1)
        self.assertIsNone(risks[0]["project_name"])
        self.assertEqual(quality["f9_unmatched_project_codes"], ["NOT-IN-F1"])

    def test_f8_mapping_includes_the_live_priority_field(self):
        field = TABLES["F8"].by_label["优先级排序"]

        self.assertEqual(field.fid, "numberField_mtjrf21s")
        self.assertEqual(field.type, "NumberField")
        self.assertEqual(TABLES["F8"].normalize({field.fid: 2.5})["优先级排序"], 2.5)


if __name__ == "__main__":
    unittest.main()
