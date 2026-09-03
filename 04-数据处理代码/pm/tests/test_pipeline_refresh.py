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
    @patch("dashboard.service.etl.fetch_forms_with_raw")
    @patch("dashboard.service.etl.build_client")
    def test_refresh_persists_one_complete_pipeline_snapshot(
        self, build_client, fetch_forms, fetch_directory, extract_people,
        build_all, init_db, save_snapshot, upsert_many
    ):
        build_client.return_value = object()
        frames = {
            "F1": pd.DataFrame([{
                "项目代码": "FORM-001",
                "产品名称": "制剂项目",
                "项目类型": "普通制剂",
                "制剂项目阶段": "注册审评",
                "立项总预算": 100,
            }]),
            "F2": pd.DataFrame(),
            "F3": pd.DataFrame([{
                "关联项目": "FORM-001",
                "实际使用金额": 80,
            }]),
            "F4": pd.DataFrame(),
            "F5": pd.DataFrame(),
            "F8": pd.DataFrame(),
            "F9": pd.DataFrame(),
        }
        raw_rows = [{
            "form_key": "F1", "form_uuid": "FORM-F1", "source_instance_id": "f1-001",
            "source_created_at": "2026-01-01T00:00:00Z",
            "source_modified_at": "2026-01-02T00:00:00Z", "source_version": "1",
            "fetched_at": "2026-09-02 10:00:00", "raw_hash": "a" * 64,
            "raw_json": '{"inst_id":"f1-001"}',
        }, {
            "form_key": "F3", "form_uuid": "FORM-F3", "source_instance_id": "f3-001",
            "source_created_at": "2026-01-01T00:00:00Z",
            "source_modified_at": "2026-01-02T00:00:00Z", "source_version": "1",
            "fetched_at": "2026-09-02 10:00:00", "raw_hash": "c" * 64,
            "raw_json": '{"inst_id":"f3-001"}',
        }]
        fetch_forms.return_value = (frames, raw_rows)

        result = dashboard_service.refresh_dashboard()

        self.assertEqual(result["sourceRows"], {
            "F1": 1, "F2": 0, "F3": 1, "F4": 0, "F5": 0, "F8": 0, "F9": 0,
        })
        self.assertEqual(result["pipeline"]["projectCount"], 1)
        self.assertEqual(result["pipeline"]["milestoneCount"], 7)
        self.assertTrue(result["pipeline"]["quality"]["raw_backup_count_match"])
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
        self.assertEqual(persisted["raw_rows"][0]["sync_id"], persisted["sync_id"])
        fetch_directory.assert_called_once_with({"user-1": "成员甲"})
        fetch_forms.assert_called_once_with(
            build_client.return_value, dashboard_service.SOURCE_FORM_KEYS
        )
        extract_people.assert_called_once()
        upsert_many.assert_called_once()


if __name__ == "__main__":
    unittest.main()
