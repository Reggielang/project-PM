# -*- coding: utf-8 -*-
"""API 任务队列（api_jobs）：入队、查询、崩溃恢复、领取与收尾"""
import json
from uuid import uuid4

from . import core


def create_api_job(
    *, job_type, period=None, dry_run=False, project_code=None, source_job_id=None,
    source_instance_id=None, source_event=None, requested_by_user_id=None,
    idempotency_key=None
):
    """Create a durable job, returning an existing one for a retried request key."""
    job_id = str(uuid4())
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    """
                    INSERT INTO `api_jobs`
                    (`job_id`, `job_type`, `status`, `period`, `dry_run`, `project_code`, `source_job_id`,
                     `source_instance_id`, `source_event`, `requested_by_user_id`, `idempotency_key`)
                    VALUES (%s, %s, 'QUEUED', %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    [job_id, job_type, period, int(dry_run), project_code, source_job_id,
                     source_instance_id, source_event, requested_by_user_id, idempotency_key],
                )
                return {"job_id": job_id, "status": "QUEUED"}, True
            except Exception as exc:
                # A duplicate idempotency key is the only expected insert error.
                # Re-raise all other database failures unchanged for observability.
                try:
                    import pymysql
                except ImportError:
                    raise exc
                if not idempotency_key or not isinstance(exc, pymysql.err.IntegrityError):
                    raise
                cur.execute(
                    """
                    SELECT `job_id`, `status` FROM `api_jobs`
                    WHERE `job_type`=%s AND `idempotency_key`=%s
                    """,
                    [job_type, idempotency_key],
                )
                existing = cur.fetchone()
                if existing is None:
                    raise
                return existing, False
    finally:
        conn.close()


def get_api_job(job_id):
    """Return one job's safe-to-expose state, or None when the ID is unknown."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT `job_id`, `job_type`, `status`, `period`, `dry_run`, `project_code`, `source_job_id`,
                       `source_instance_id`, `source_event`,
                       `requested_by_user_id`, `report_id`, `result_json`, `error_message`,
                       `created_at`, `started_at`, `completed_at`
                FROM `api_jobs` WHERE `job_id`=%s
                """,
                [job_id],
            )
            return cur.fetchone()
    finally:
        conn.close()


def recover_api_jobs(worker_id):
    """Requeue jobs abandoned by this worker before it was restarted.

    A deployment runs one worker identity. This avoids leaving a task in
    RUNNING after the process was terminated between claiming and finishing it.
    """
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `api_jobs`
                SET `status`='QUEUED', `worker_id`=NULL, `started_at`=NULL
                WHERE `status`='RUNNING' AND `worker_id`=%s
                """,
                [worker_id],
            )
            return cur.rowcount
    finally:
        conn.close()


def claim_next_api_job(worker_id):
    """Atomically change the earliest queued job to RUNNING and return it.

    Simultaneous workers may read the same candidate, but only one conditional
    UPDATE can change its status from QUEUED. The loser retries the selection.
    """
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            while True:
                cur.execute(
                    """
                    SELECT `job_id` FROM `api_jobs`
                    WHERE `status`='QUEUED' ORDER BY `created_at`, `job_id` LIMIT 1
                    """
                )
                candidate = cur.fetchone()
                if candidate is None:
                    return None
                cur.execute(
                    """
                    UPDATE `api_jobs`
                    SET `status`='RUNNING', `worker_id`=%s, `started_at`=CURRENT_TIMESTAMP
                    WHERE `job_id`=%s AND `status`='QUEUED'
                    """,
                    [worker_id, candidate["job_id"]],
                )
                if cur.rowcount != 1:
                    continue
                cur.execute("SELECT * FROM `api_jobs` WHERE `job_id`=%s", [candidate["job_id"]])
                return cur.fetchone()
    finally:
        conn.close()


def finish_api_job(job_id, *, result, report_id=None):
    """Persist a completed worker result after the report audit record is saved."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `api_jobs`
                SET `status`='SUCCEEDED', `report_id`=%s, `result_json`=%s,
                    `error_message`=NULL, `completed_at`=CURRENT_TIMESTAMP
                WHERE `job_id`=%s AND `status`='RUNNING'
                """,
                [report_id, json.dumps(result, ensure_ascii=False, separators=(",", ":")), job_id],
            )
            return cur.rowcount == 1
    finally:
        conn.close()


def fail_api_job(job_id, *, error_message):
    """Record a generic failure without placing operational details in the API."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `api_jobs`
                SET `status`='FAILED', `error_message`=%s, `completed_at`=CURRENT_TIMESTAMP
                WHERE `job_id`=%s AND `status`='RUNNING'
                """,
                [error_message[:500], job_id],
            )
            return cur.rowcount == 1
    finally:
        conn.close()
