"""Public HTTP contract tests for the PM dashboard backend."""
import os
import json
import hashlib
import unittest
from unittest.mock import patch

os.environ.setdefault("PM_API_KEY", "test-api-key")

from fastapi.testclient import TestClient

from api.main import app


class ApiContractTests(unittest.TestCase):
    """Verify authentication and enqueue-only HTTP behavior."""

    def setUp(self):
        self.client = TestClient(app)
        self.headers = {"X-API-Key": "test-api-key"}

    def test_health_check_is_public(self):
        response = self.client.get("/healthz")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_dashboard_iframe_test_page_is_public_html(self):
        response = self.client.get("/dashboard/iframe-test")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn('data-iframe-test="true"', response.text)
        self.assertIn("iFrame", response.text)
        self.assertNotIn("X-Frame-Options", response.headers)

    @patch("api.deps.dashboard_auth_enabled", return_value=False)
    @patch("api.routes_pages.dashboard_auth_enabled", return_value=False)
    @patch("api.routes_pages.engine.fetch_latest_pipeline_snapshot")
    def test_pipeline_page_renders_latest_complete_snapshot_without_api_key(self, fetch_snapshot, _auth_enabled, _deps_auth_enabled):
        fetch_snapshot.return_value = {
            "run": {"sync_id": "sync-001", "quality_json": "{}"},
            "projects": [{
                "project_code": "API-001",
                "project_name": "原料药项目",
                "project_type": "API",
                "project_status": "PV中",
                "health": "GREEN",
            }],
            "milestones": [],
        }

        response = self.client.get("/pipeline")

        self.assertEqual(response.status_code, 200)
        self.assertIn('data-page="pipeline-dashboard"', response.text)
        self.assertIn('"project_code":"API-001"', response.text)
        self.assertIn("Cache-Control", response.headers)

    def test_pipeline_page_without_session_returns_data_free_auth_shell(self):
        response = self.client.get("/pipeline")

        self.assertEqual(response.status_code, 200)
        self.assertIn('data-page="pipeline-auth"', response.text)
        self.assertNotIn('data-page="pipeline-dashboard"', response.text)
        self.assertNotIn('API-001', response.text)

    @patch("api.routes_pipeline.engine.fetch_latest_pipeline_snapshot")
    def test_pipeline_ai_stream_requires_a_dashboard_session_before_reading_snapshot(self, fetch_snapshot):
        response = self.client.post("/pipeline/ai/stream", json={"question": "当前风险有哪些？"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "DingTalk authentication is required."})
        fetch_snapshot.assert_not_called()

    @patch("api.routes_pipeline.engine.finish_ai_chat_run")
    @patch("api.routes_pipeline.engine.create_ai_chat_run")
    @patch("api.routes_pipeline.PipelineSnapshotAgent")
    @patch("api.routes_pipeline.engine.fetch_latest_pipeline_snapshot")
    @patch("api.deps.dashboard_auth_enabled", return_value=False)
    def test_pipeline_ai_stream_returns_facts_then_incremental_answer(
        self, _auth_enabled, fetch_snapshot, agent_cls, create_audit, finish_audit
    ):
        fetch_snapshot.return_value = {
            "run": {"sync_id": "sync-ai-api-001", "published_at": "2026-09-03 10:00:00", "quality_json": "{}"},
            "projects": [{
                "project_code": "API-001", "project_name": "原料药项目", "project_type": "API",
                "project_status": "PV中", "health": "RED", "approved_budget_yuan": 100,
                "actual_usage_yuan": 160, "budget_usage_rate": 1.6, "overspend_yuan": 60,
            }],
            "milestones": [], "issues": [], "risks": [], "persons": [],
        }
        create_audit.return_value = 1
        agent_cls.return_value.stream_events.return_value = iter([
            {"type": "tool", "name": "get_portfolio_overview", "round": 1},
            {"type": "delta", "text": "当前有 "},
            {"type": "delta", "text": "1 项成本风险。 "},
        ])

        response = self.client.post("/pipeline/ai/stream", json={"question": "当前风险有哪些？"})

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/event-stream", response.headers["content-type"])
        self.assertIn("event: meta", response.text)
        self.assertIn('"syncId":"sync-ai-api-001"', response.text)
        self.assertIn("event: facts", response.text)
        self.assertIn("event: tool", response.text)
        self.assertIn('"name":"get_portfolio_overview"', response.text)
        self.assertIn("event: delta", response.text)
        self.assertIn("当前有", response.text)
        self.assertIn('"status":"ok"', response.text)
        agent_cls.assert_called_once()
        agent_cls.return_value.stream_events.assert_called_once()
        create_audit.assert_called_once()
        finish_audit.assert_called_once()

    @patch("api.routes_pipeline.engine.finish_ai_chat_run")
    @patch("api.routes_pipeline.engine.create_ai_chat_run")
    @patch("api.routes_pipeline.PipelineSnapshotAgent")
    @patch("api.routes_pipeline.engine.fetch_latest_pipeline_snapshot")
    @patch("api.deps.dashboard_auth_enabled", return_value=False)
    def test_pipeline_ai_stream_delegates_question_to_readonly_snapshot_agent(
        self, _auth_enabled, fetch_snapshot, agent_cls, create_audit, finish_audit
    ):
        import config

        fetch_snapshot.return_value = {
            "run": {"sync_id": "sync-ai-team-001", "published_at": "2026-09-03 10:00:00", "quality_json": "{}"},
            "projects": [
                {"project_code": "P-001", "project_name": "项目甲", "team_member_names": "张三、李四"},
                {"project_code": "P-002", "project_name": "项目乙", "team_member_names": "王五"},
            ],
            "milestones": [], "issues": [], "risks": [], "persons": [],
        }
        create_audit.return_value = 1
        agent_cls.return_value.stream_events.return_value = iter(
            [{"type": "delta", "text": "项目甲（P-001）的项目成员最多，共 2 人。 "}]
        )

        response = self.client.post(
            "/pipeline/ai/stream",
            json={"question": "哪个项目人最多？", "history": [{"role": "user", "content": "上一问"}]},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("项目甲（P-001）的项目成员最多，共 2 人。", response.text)
        # The endpoint builds the read-only agent on the current display payload;
        # the question itself is never interpreted server-side any more.
        display_payload = agent_cls.call_args.args[0]
        self.assertTrue(display_payload["available"])
        self.assertIsNone(agent_cls.call_args.kwargs["project_code"])
        stream_events_kwargs = agent_cls.return_value.stream_events.call_args.kwargs
        self.assertEqual(stream_events_kwargs["question"], "哪个项目人最多？")
        self.assertEqual(
            stream_events_kwargs["history"], [{"role": "user", "content": "上一问"}]
        )
        self.assertEqual(stream_events_kwargs["max_output_chars"], config.AI_CHAT_MAX_OUTPUT_CHARS)
        self.assertNotIn('"intent"', response.text)
        scope_json = json.loads(create_audit.call_args.args[0]["scope_json"])
        self.assertIsNone(scope_json["projectCode"])
        self.assertIn("F1 项目清单数据", scope_json["sourceForms"])
        create_audit.assert_called_once()
        finish_audit.assert_called_once()

    @patch("api.routes_pipeline.engine.create_pipeline_directive")
    @patch("api.routes_pipeline.engine.fetch_latest_pipeline_snapshot", return_value={"run": {"sync_id": "sync-directive-001"}})
    @patch("api.deps.dashboard_auth_enabled", return_value=False)
    def test_pipeline_directive_is_saved_against_current_snapshot(
        self, _auth_enabled, fetch_snapshot, create_directive
    ):
        response = self.client.post("/api/v1/pipeline/directives", json={"content": "请优先核查红色成本预警。"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["syncId"], "sync-directive-001")
        create_directive.assert_called_once()
        self.assertEqual(create_directive.call_args.args[0]["content"], "请优先核查红色成本预警。")
        fetch_snapshot.assert_called_once()

    @patch("api.deps.DASHBOARD_PERMISSION_CHECKER.has_permission", return_value=False)
    @patch("api.deps.session_from_request")
    @patch("api.routes_pages.engine.fetch_latest_pipeline_snapshot")
    def test_pipeline_page_denies_logged_in_user_without_dashboard_type(
        self, fetch_snapshot, session_from_request, has_permission
    ):
        from dashboard.auth import DashboardPrincipal

        session_from_request.return_value = DashboardPrincipal("user-001", "张三")

        response = self.client.get("/pipeline")

        self.assertEqual(response.status_code, 403)
        self.assertIn('data-page="pipeline-denied"', response.text)
        self.assertNotIn("API-001", response.text)
        fetch_snapshot.assert_not_called()

    @patch("api.routes_auth.set_session_cookie")
    @patch("api.deps.DASHBOARD_PERMISSION_CHECKER.has_permission", return_value=True)
    @patch("api.deps.DingTalkSSOClient")
    def test_dingtalk_login_issues_session_after_dashboard_permission(
        self, sso_client_class, has_permission, set_session_cookie
    ):
        from dashboard.auth import DashboardPrincipal

        sso_client_class.return_value.exchange_auth_code.return_value = DashboardPrincipal(
            "user-001", "张三", ("user-001",)
        )

        response = self.client.post("/auth/dingtalk/login", json={"authCode": "auth-code"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"userId": "user-001", "displayName": "张三"})
        set_session_cookie.assert_called_once()

    @patch("api.routes_auth.dashboard_auth_enabled", return_value=True)
    @patch("api.routes_auth.set_sso_state_cookie")
    @patch("api.routes_auth.build_authorization_url", return_value="https://login.example.test/oauth2/auth?state=state-001")
    @patch("api.routes_auth.create_sso_state", return_value="state-001")
    def test_dingtalk_browser_start_sets_state_and_redirects(
        self, create_state, build_url, set_state_cookie, _auth_enabled
    ):
        response = self.client.get("/auth/dingtalk/start", follow_redirects=False)

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "https://login.example.test/oauth2/auth?state=state-001")
        create_state.assert_called_once()
        build_url.assert_called_once_with("state-001")
        set_state_cookie.assert_called_once()

    @patch("api.routes_auth.set_session_cookie")
    @patch("api.routes_auth.clear_sso_state_cookie")
    @patch("api.routes_auth._authenticate_dashboard_code")
    def test_dingtalk_browser_callback_validates_state_and_issues_session(
        self, authenticate, clear_state_cookie, set_session_cookie
    ):
        from dashboard.auth import DashboardPrincipal, SSO_STATE_COOKIE_NAME

        principal = DashboardPrincipal("user-001", "寮犱笁", ("user-001",))
        authenticate.return_value = principal

        response = self.client.get(
            "/auth/dingtalk/callback?state=state-001&authCode=auth-code-001",
            cookies={SSO_STATE_COOKIE_NAME: "state-001"},
            follow_redirects=False,
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/pipeline")
        authenticate.assert_called_once_with("auth-code-001")
        clear_state_cookie.assert_called_once()
        set_session_cookie.assert_called_once()
        self.assertIs(set_session_cookie.call_args.args[1], principal)

    def test_dingtalk_browser_callback_rejects_state_mismatch(self):
        from dashboard.auth import SSO_STATE_COOKIE_NAME

        response = self.client.get(
            "/auth/dingtalk/callback?state=wrong-state&authCode=auth-code-001",
            cookies={SSO_STATE_COOKIE_NAME: "state-001"},
            follow_redirects=False,
        )

        self.assertEqual(response.status_code, 400)

    @patch("api.routes_pages.engine.fetch_dashboard_snapshot_tables")
    def test_dashboard_page_renders_live_kpi_and_tabs(self, fetch_tables):
        fetch_tables.return_value = {
            "kpi_overview": [{
                "id": 1,
                "project_total": 139,
                "stage_completion_rate": 0.3309,
                "cost_risk_project_count": 14,
                "alert_total": 14,
                "lag_project_ratio": 0,
                "avg_lag_days": 0,
            }],
            "v1_stage_dist": [],
            "v1_type_dist": [],
            "v1_category_top10": [],
            "v2_yearly_target": [],
            "v2_lag_list": [],
            "v2_s_curve": [],
            "v2_heatmap": [],
            "v2_roll_forecast": [],
            "v3_dept": [],
            "v3_project_team": [],
            "v4_cost": [],
            "v4_cost_yearly": [],
            "v_alert": [],
        }

        response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        self.assertIn('data-page="pm-dashboard"', response.text)
        self.assertIn('"project_total":139', response.text)
        self.assertNotIn("window.{", response.text)
        for tab in ("项目版块", "进度版块", "人员版块", "成本版块"):
            self.assertIn(tab, response.text)

    def test_refresh_requires_api_key(self):
        response = self.client.post("/api/v1/dashboard/refresh")

        self.assertEqual(response.status_code, 401)

    @patch("api.routes_jobs.engine.fetch_dashboard_snapshot_tables")
    def test_dashboard_snapshot_rows_returns_flat_rows(self, fetch_tables):
        fetch_tables.return_value = {
            "kpi_overview": [{"id": 1, "project_total": 139}],
        }

        response = self.client.get(
            "/api/v1/dashboard/snapshot/rows", headers=self.headers
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["schemaVersion"], 1)
        self.assertEqual(len(payload["rows"]), 1)
        self.assertEqual(payload["rows"][0]["dataset"], "kpi_overview")
        self.assertEqual(payload["rows"][0]["metric"], "project_total")
        self.assertEqual(payload["rows"][0]["value"], 139)

    def test_dashboard_snapshot_rows_requires_api_key(self):
        response = self.client.get("/api/v1/dashboard/snapshot/rows")

        self.assertEqual(response.status_code, 401)

    @patch("api.routes_jobs.engine.fetch_dashboard_snapshot_tables")
    def test_dashboard_snapshot_rows_hides_database_errors(self, fetch_tables):
        fetch_tables.side_effect = RuntimeError("database password must not leak")

        response = self.client.get(
            "/api/v1/dashboard/snapshot/rows", headers=self.headers
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Dashboard snapshot is unavailable."})

    @patch("api.routes_jobs.engine.create_api_job")
    def test_gantt_endpoint_enqueues_durable_job(self, create_api_job):
        create_api_job.return_value = ({"job_id": "gantt-job-001", "status": "QUEUED"}, True)

        response = self.client.post(
            "/api/v1/gantt-charts",
            headers=self.headers,
            json={"projectCode": "AC051"},
        )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"jobId": "gantt-job-001", "status": "QUEUED"})
        create_api_job.assert_called_once_with(
            job_type="GANTT", project_code="AC051", idempotency_key=None
        )

    @patch("api.routes_jobs.engine.create_api_job")
    def test_gantt_endpoint_keeps_all_project_behavior_without_a_body(self, create_api_job):
        create_api_job.return_value = ({"job_id": "gantt-job-001", "status": "QUEUED"}, True)

        response = self.client.post("/api/v1/gantt-charts", headers=self.headers)

        self.assertEqual(response.status_code, 202)
        create_api_job.assert_called_once_with(
            job_type="GANTT", project_code=None, idempotency_key=None
        )

    @patch("api.routes_jobs.engine.create_api_job")
    def test_f7_export_endpoint_requires_one_project_code(self, create_api_job):
        create_api_job.return_value = ({"job_id": "f7-export-job-001", "status": "QUEUED"}, True)

        response = self.client.post(
            "/api/v1/f7/exports",
            headers=self.headers,
            json={"projectCode": "AC051"},
        )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"jobId": "f7-export-job-001", "status": "QUEUED"})
        create_api_job.assert_called_once_with(
            job_type="F7_EXPORT", project_code="AC051", idempotency_key=None
        )

    def test_f7_export_endpoint_rejects_all_projects(self):
        response = self.client.post(
            "/api/v1/f7/exports",
            headers=self.headers,
            json={"projectCode": "全部"},
        )

        self.assertEqual(response.status_code, 422)

    def test_f7_task_sync_event_endpoint_is_retired(self):
        response = self.client.post(
            "/api/v1/yida/f7-task-sync",
            headers=self.headers,
            json={"formInstanceId": "F7-001", "eventType": "edited"},
        )

        self.assertEqual(response.status_code, 410)
        self.assertIn("retired", response.json()["detail"])

    def test_f7_task_sync_event_requires_a_source_instance(self):
        response = self.client.post(
            "/api/v1/yida/f7-task-sync",
            headers=self.headers,
            json={"eventType": "edited"},
        )

        # FastAPI validates the required legacy payload before reaching the
        # retired endpoint body.
        self.assertEqual(response.status_code, 422)

    def test_f7_task_sync_event_rejects_a_blank_source_instance(self):
        response = self.client.post(
            "/api/v1/yida/f7-task-sync",
            headers=self.headers,
            json={"formInstanceId": "   ", "eventType": "edited"},
        )

        self.assertEqual(response.status_code, 410)

    @patch("api.routes_jobs.engine.create_api_job")
    def test_f7_task_backfill_requires_explicit_confirmation_and_only_enqueues(self, create_api_job):
        create_api_job.return_value = ({"job_id": "f7-backfill-job-001", "status": "QUEUED"}, True)

        response = self.client.post(
            "/api/v1/yida/f7-task-sync/backfill",
            headers=self.headers,
            json={"confirm": True},
        )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"jobId": "f7-backfill-job-001", "status": "QUEUED"})
        create_api_job.assert_called_once_with(
            job_type="F7_TASK_BACKFILL", idempotency_key=None
        )

    def test_f7_task_backfill_rejects_missing_confirmation(self):
        response = self.client.post(
            "/api/v1/yida/f7-task-sync/backfill",
            headers=self.headers,
            json={"confirm": False},
        )

        self.assertEqual(response.status_code, 422)

    @patch("api.routes_jobs.engine.fetch_gantt_chart_artifact")
    @patch("api.routes_jobs.engine.get_api_job")
    def test_gantt_image_is_returned_from_database(self, get_api_job, fetch_artifact):
        get_api_job.return_value = {
            "job_id": "gantt-job-001",
            "job_type": "GANTT",
            "status": "SUCCEEDED",
            "created_at": None,
            "started_at": None,
            "completed_at": None,
            "result_json": json.dumps({"gantt": {"charts": [{"chartId": "chart-001"}]}}),
        }
        fetch_artifact.return_value = {
            "chart_id": "chart-001",
            "job_id": "gantt-job-001",
            "image_png": b"\x89PNG\r\n\x1a\nmock-image",
            "image_sha256": hashlib.sha256(b"\x89PNG\r\n\x1a\nmock-image").hexdigest(),
        }

        response = self.client.get(
            "/api/v1/gantt-charts/gantt-job-001/images/chart-001", headers=self.headers
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "image/png")
        self.assertEqual(response.content, b"\x89PNG\r\n\x1a\nmock-image")

    @patch("api.routes_jobs.engine.fetch_f7_export_artifact")
    @patch("api.routes_jobs.engine.get_api_job")
    def test_f7_export_file_is_returned_only_after_success(self, get_api_job, fetch_artifact):
        payload = b"PK\x03\x04mock-xlsx"
        get_api_job.return_value = {
            "job_id": "f7-export-job-001",
            "job_type": "F7_EXPORT",
            "status": "SUCCEEDED",
            "result_json": json.dumps({"f7Export": {"artifactId": "export-001"}}),
        }
        fetch_artifact.return_value = {
            "export_id": "export-001",
            "file_name": "F7-AC051.xlsx",
            "xlsx_blob": payload,
            "xlsx_sha256": hashlib.sha256(payload).hexdigest(),
        }

        response = self.client.get(
            "/api/v1/f7/exports/f7-export-job-001/file", headers=self.headers
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, payload)
        self.assertIn("F7-AC051.xlsx", response.headers["content-disposition"])

    @patch("api.routes_jobs.engine.create_api_job")
    def test_report_enqueues_durable_job(self, create_api_job):
        create_api_job.return_value = ({"job_id": "job-001", "status": "QUEUED"}, True)

        response = self.client.post(
            "/api/v1/reports",
            headers=self.headers,
            json={"period": "weekly", "dryRun": False},
        )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"jobId": "job-001", "status": "QUEUED"})
        create_api_job.assert_called_once_with(
            job_type="REPORT", period="weekly", dry_run=False, idempotency_key=None
        )

    @patch("api.routes_jobs.engine.create_api_job")
    def test_dingtalk_report_enqueues_a_separate_durable_job(self, create_api_job):
        create_api_job.return_value = ({"job_id": "report-push-job-001", "status": "QUEUED"}, True)

        response = self.client.post(
            "/api/v1/dingtalk/reports",
            headers=self.headers,
            json={"period": "weekly", "dryRun": False},
        )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"jobId": "report-push-job-001", "status": "QUEUED"})
        create_api_job.assert_called_once_with(
            job_type="REPORT_PUSH", period="weekly", dry_run=False, idempotency_key=None
        )

    @patch("api.routes_jobs.engine.create_api_job")
    def test_dingtalk_gantt_enqueues_a_separate_durable_job(self, create_api_job):
        create_api_job.return_value = ({"job_id": "gantt-push-job-001", "status": "QUEUED"}, True)

        response = self.client.post(
            "/api/v1/dingtalk/gantt-charts",
            headers=self.headers,
            json={"projectCode": "AC051"},
        )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"jobId": "gantt-push-job-001", "status": "QUEUED"})
        create_api_job.assert_called_once_with(
            job_type="GANTT_PUSH", project_code="AC051", idempotency_key=None
        )

    @patch("api.routes_jobs.engine.create_api_job")
    @patch("api.routes_jobs.engine.get_api_job")
    def test_dingtalk_delivery_retry_creates_a_retry_job(self, get_api_job, create_api_job):
        get_api_job.return_value = {"job_id": "report-push-job-001", "job_type": "REPORT_PUSH"}
        create_api_job.return_value = ({"job_id": "retry-job-001", "status": "QUEUED"}, True)

        response = self.client.post(
            "/api/v1/dingtalk/deliveries/report-push-job-001/retry", headers=self.headers
        )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"jobId": "retry-job-001", "status": "QUEUED"})
        create_api_job.assert_called_once_with(
            job_type="DINGTALK_RETRY", source_job_id="report-push-job-001", idempotency_key=None
        )
