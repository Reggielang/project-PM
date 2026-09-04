# -*- coding: utf-8 -*-
"""钉钉推送送达日志（dingtalk_delivery_logs）：外发意图、尝试计数与结果记录"""
from uuid import uuid4

from . import core


def create_dingtalk_delivery_log(*, job_id, recipient_user_id, delivery_type, artifact_key):
    """Create one auditable outbound intent before contacting DingTalk."""
    delivery_id = str(uuid4())
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO `dingtalk_delivery_logs`
                (`delivery_id`, `job_id`, `recipient_user_id`, `delivery_type`, `artifact_key`, `status`)
                VALUES (%s, %s, %s, %s, %s, 'PENDING')
                ON DUPLICATE KEY UPDATE `delivery_id`=`delivery_id`
                """,
                [delivery_id, job_id, recipient_user_id, delivery_type, artifact_key],
            )
            if cur.rowcount == 1:
                return {
                    "delivery_id": delivery_id,
                    "recipient_user_id": recipient_user_id,
                    "delivery_type": delivery_type,
                    "artifact_key": artifact_key,
                    "status": "PENDING",
                }
            cur.execute(
                """
                SELECT `delivery_id`, `recipient_user_id`, `delivery_type`, `artifact_key`, `status`
                FROM `dingtalk_delivery_logs`
                WHERE `job_id`=%s AND `recipient_user_id`=%s AND `delivery_type`=%s AND `artifact_key`=%s
                """,
                [job_id, recipient_user_id, delivery_type, artifact_key],
            )
            return cur.fetchone()
    finally:
        conn.close()


def begin_dingtalk_delivery(delivery_id):
    """Increment only the selected delivery attempt; report/image bodies stay elsewhere."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `dingtalk_delivery_logs`
                SET `status`='SENDING', `attempt_count`=`attempt_count`+1, `error_message`=NULL
                WHERE `delivery_id`=%s
                """,
                [delivery_id],
            )
            return cur.rowcount == 1
    finally:
        conn.close()


def mark_dingtalk_delivery_sent(delivery_id, process_query_key):
    """Record DingTalk's safe message correlation key after a confirmed response."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `dingtalk_delivery_logs`
                SET `status`='SENT', `process_query_key`=%s, `error_message`=NULL,
                    `sent_at`=CURRENT_TIMESTAMP
                WHERE `delivery_id`=%s
                """,
                [process_query_key[:500], delivery_id],
            )
            return cur.rowcount == 1
    finally:
        conn.close()


def mark_dingtalk_delivery_failed(delivery_id, error_message):
    """Persist a generic delivery outcome without retaining remote response bodies."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `dingtalk_delivery_logs`
                SET `status`='FAILED', `error_message`=%s
                WHERE `delivery_id`=%s
                """,
                [error_message[:500], delivery_id],
            )
            return cur.rowcount == 1
    finally:
        conn.close()


def fetch_dingtalk_delivery_logs(job_id):
    """Return delivery metadata only; report and image content never leaves source tables here."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT `delivery_id`, `recipient_user_id`, `delivery_type`, `artifact_key`, `status`,
                       `attempt_count`, `process_query_key`, `error_message`, `created_at`, `sent_at`
                FROM `dingtalk_delivery_logs` WHERE `job_id`=%s
                ORDER BY `created_at`, `delivery_id`
                """,
                [job_id],
            )
            return cur.fetchall()
    finally:
        conn.close()
