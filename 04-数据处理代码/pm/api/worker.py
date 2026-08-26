"""Standalone durable worker process for PM dashboard API jobs."""
from __future__ import annotations

import logging
import time

from config import WORKER_ID, WORKER_POLL_SECONDS
from db import engine
from api.jobs import execute_job
from dingtalk import service as dingtalk_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOGGER = logging.getLogger(__name__)


def run_once():
    """Claim and process one queue item; return True only when a job was claimed."""
    job = engine.claim_next_api_job(WORKER_ID)
    if job is None:
        return False
    try:
        result = execute_job(job)
        engine.finish_api_job(job["job_id"], result=result, report_id=result.get("reportId"))
        LOGGER.info("job_succeeded job_id=%s job_type=%s", job["job_id"], job["job_type"])
    except Exception:
        # Do not send exception details back through the task-polling API. They
        # can contain source-system responses, while the job ID is sufficient
        # to correlate with restricted service logs.
        LOGGER.exception("job_failed job_id=%s job_type=%s", job["job_id"], job["job_type"])
        if job["job_type"] in {"GANTT", "GANTT_PUSH"}:
            # Image rows are meaningful only with a SUCCEEDED job result. Remove
            # a partial batch so a retried request cannot inherit stale charts.
            engine.delete_gantt_chart_artifacts(job["job_id"])
        elif job["job_type"] in {"F7_EXPORT", "F7_EXPORT_PUSH"}:
            engine.delete_f7_export_artifacts(job["job_id"])
        engine.fail_api_job(job["job_id"], error_message="Job execution failed.")
        if job["job_type"] == "F7_EXPORT_PUSH":
            try:
                dingtalk_service.deliver_f7_export_failure(
                    job["job_id"], recipient_user_id=job.get("requested_by_user_id")
                )
            except Exception:
                LOGGER.exception("f7_export_failure_notice_failed job_id=%s", job["job_id"])
    return True


def main():
    """Run continuously; schema initialization is idempotent across restarts."""
    engine.init_db(verbose=False)
    recovered = engine.recover_api_jobs(WORKER_ID)
    LOGGER.info(
        "worker_started worker_id=%s poll_seconds=%s recovered_jobs=%s",
        WORKER_ID,
        WORKER_POLL_SECONDS,
        recovered,
    )
    while True:
        if not run_once():
            time.sleep(WORKER_POLL_SECONDS)


if __name__ == "__main__":
    main()
