"""Refresh integration tests for the project-pipeline read model."""
import unittest
from unittest.mock import patch

import pandas as pd

from dashboard import service as dashboard_service


class PipelineRefreshTests(unittest.TestCase):
    @patch("dashboard.service.engine.upsert_many", return_value=1)
    @patch("dashboard.service.engine.save_pipeline_snapshot")
    @patch("dashboard.service.engine.init_db")
    @patch("dashboard.service.build.build_all", return_value={"kpi_overview": pd.DataFrame([{"id": 1}])})
    @patch("dashboard.service.extract_person_user_ids", return_value={"user-1": "成员甲"})
    @patch("dashboard.service.engine.fetch_person_directory", return_value=[{
        "user_id": "user-1",
        "user_name": "成员甲",
        "department_name": "化学研究一室",
        "department_path": "药物研究院-化学药物研究所-化学研究一室",
        "lookup_status": "OK",
    }])
    @patch("dashboard.service.etl.fetch_df")
    @patch("dashboard.service.etl.build_client")
    def test_refresh_persists_one_complete_pipeline_snapshot(
        self, build_client, fetch_df, fetch_directory, extract_people,
        build_all, init_db, save_snapshot, upsert_many
    ):
        build_client.return_value = object()
        frames = {
            "F1": pd.DataFrame([{
                "项目代码": "FORM-001",
                "产品名称": "制剂项目",
                "项目类型": "普通制剂",
                "项目阶段": "注册审评",
                "立项总预算": 100,
            }]),
            "F2": pd.DataFrame(),
            "F3": pd.DataFrame([{
                "关联项目": "FORM-001",
                "实际使用金额": 80,
            }]),
            "F5": pd.DataFrame(),
            "F8": pd.DataFrame(),
            "F9": pd.DataFrame(),
        }
        fetch_df.side_effect = lambda _client, key: frames[key]

        result = dashboard_service.refresh_dashboard()

        self.assertEqual(result["sourceRows"], {"F1": 1, "F2": 0, "F3": 1, "F5": 0, "F8": 0, "F9": 0})
        self.assertEqual(result["pipeline"]["projectCount"], 1)
        self.assertEqual(result["pipeline"]["milestoneCount"], 7)
        init_db.assert_called_once_with(verbose=False)
        build_all.assert_called_once_with(frames["F1"], frames["F3"], frames["F5"])
        save_snapshot.assert_called_once()
        persisted = save_snapshot.call_args.kwargs
        self.assertEqual(len(persisted["projects"]), 1)
        self.assertEqual(len(persisted["milestones"]), 7)
        self.assertEqual(persisted["projects"][0]["project_status"], "注册审评")
        self.assertEqual(persisted["projects"][0]["actual_usage_yuan"], 80.0)
        self.assertEqual(persisted["persons"][0]["sync_id"], persisted["sync_id"])
        self.assertEqual(persisted["issues"], [])
        self.assertEqual(persisted["risks"], [])
        fetch_directory.assert_called_once_with({"user-1": "成员甲"})
        extract_people.assert_called_once()
        upsert_many.assert_called_once()


if __name__ == "__main__":
    unittest.main()
