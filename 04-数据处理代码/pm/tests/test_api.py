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

    def test_refresh_requires_api_key(self):
        response = self.client.post("/api/v1/dashboard/refresh")

        self.assertEqual(response.status_code, 401)

    @patch("api.main.engine.create_api_job")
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

    @patch("api.main.engine.create_api_job")
    def test_gantt_endpoint_keeps_all_project_behavior_without_a_body(self, create_api_job):
        create_api_job.return_value = ({"job_id": "gantt-job-001", "status": "QUEUED"}, True)

        response = self.client.post("/api/v1/gantt-charts", headers=self.headers)

        self.assertEqual(response.status_code, 202)
        create_api_job.assert_called_once_with(
            job_type="GANTT", project_code=None, idempotency_key=None
        )

    @patch("api.main.engine.fetch_gantt_chart_artifact")
    @patch("api.main.engine.get_api_job")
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

    @patch("api.main.engine.create_api_job")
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

    @patch("api.main.engine.create_api_job")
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

    @patch("api.main.engine.create_api_job")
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

    @patch("api.main.engine.create_api_job")
    @patch("api.main.engine.get_api_job")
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
