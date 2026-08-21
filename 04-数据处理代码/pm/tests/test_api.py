"""Public HTTP contract tests for the PM dashboard backend."""
import os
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

