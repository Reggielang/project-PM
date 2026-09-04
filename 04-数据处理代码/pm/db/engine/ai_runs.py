# -*- coding: utf-8 -*-
"""AI 审计表读写：ai_report_runs（报告）与 ai_chat_runs（Pipeline 对话）"""
from . import core


def save_ai_report_run(record):
    """保存报告快照、结构化结果和可直接推送的 Markdown 正文，供审计与重放。"""
    sql = """
        INSERT INTO `ai_report_runs`
        (`report_id`, `period`, `status`, `data_as_of`, `model_name`,
         `snapshot_json`, `report_json`, `report_markdown`, `error_message`)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    values = [
        record["report_id"], record["period"], record["status"],
        record["data_as_of"], record.get("model_name"), record["snapshot_json"],
        record["report_json"], record["report_markdown"], record.get("error_message"),
    ]
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, values)
            return cur.lastrowid
    finally:
        conn.close()


def create_ai_chat_run(record):
    """Create one bounded Pipeline AI audit row before a model stream begins."""
    sql = """
        INSERT INTO `ai_chat_runs`
        (`chat_id`, `conversation_id`, `sync_id`, `data_as_of`, `question`, `scope_json`,
         `user_id`, `user_name`, `permission_type`, `answer_markdown`, `status`,
         `model_name`, `input_chars`, `output_chars`, `error_type`)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, 'STREAMING', %s, %s, 0, NULL)
    """
    values = [
        record["chat_id"], record.get("conversation_id"), record["sync_id"],
        record["data_as_of"], record["question"], record["scope_json"],
        record["user_id"], record.get("user_name"), record.get("permission_type", "dashboard"),
        record.get("model_name"), int(record.get("input_chars") or 0),
    ]
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, values)
            return cur.lastrowid
    finally:
        conn.close()


def finish_ai_chat_run(
    chat_id, *, status, answer_markdown, output_chars, error_type=None
):
    """Finalize one AI audit row with a bounded outcome classification only."""
    if status not in {"OK", "FALLBACK", "ABORTED", "FAILED"}:
        raise ValueError("AI chat audit status is invalid.")
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `ai_chat_runs`
                SET `status`=%s, `answer_markdown`=%s, `output_chars`=%s,
                    `error_type`=%s, `completed_at`=CURRENT_TIMESTAMP
                WHERE `chat_id`=%s AND `status`='STREAMING'
                """,
                [status, answer_markdown, int(output_chars), error_type, chat_id],
            )
            return cur.rowcount == 1
    finally:
        conn.close()


def fetch_ai_report_run(report_id):
    """Read an audit report for the API without selecting the raw input snapshot."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT `report_id`, `period`, `status`, `data_as_of`, `model_name`,
                       `report_json`, `report_markdown`, `created_at`
                FROM `ai_report_runs` WHERE `report_id`=%s
                """,
                [report_id],
            )
            return cur.fetchone()
    finally:
        conn.close()
