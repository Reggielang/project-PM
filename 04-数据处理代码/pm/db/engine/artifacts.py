# -*- coding: utf-8 -*-
"""任务产物二进制存储：甘特图 PNG 与 F7 导出 XLSX（含 SHA-256 校验和）"""
import hashlib

from . import core


def save_gantt_chart_artifact(
    *, chart_id, job_id, project_name, task_count, source_form_uuid, image_png, html_blob
):
    """Persist the immutable PNG and interactive HTML bytes with checksums for delivery."""
    if not isinstance(image_png, bytes) or not image_png:
        raise ValueError("Gantt chart image must be non-empty PNG bytes.")
    if not isinstance(html_blob, bytes) or not html_blob:
        raise ValueError("Gantt chart HTML must be non-empty bytes.")
    sql = """
        INSERT INTO `gantt_chart_artifacts`
        (`chart_id`, `job_id`, `project_name`, `task_count`, `source_form_uuid`,
         `image_png`, `image_sha256`, `html_blob`, `html_sha256`)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE `chart_id`=`chart_id`
    """
    values = [
        chart_id,
        job_id,
        project_name,
        task_count,
        source_form_uuid,
        image_png,
        hashlib.sha256(image_png).hexdigest(),
        html_blob,
        hashlib.sha256(html_blob).hexdigest(),
    ]
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, values)
            return cur.lastrowid
    finally:
        conn.close()


def save_f7_export_artifact(
    *, export_id, job_id, project_code, source_instance_id, file_name,
    task_count, skipped_row_count, xlsx_blob
):
    """Persist one generated F7 Excel file with a checksum for delivery and audit."""
    if not isinstance(xlsx_blob, bytes) or not xlsx_blob.startswith(b"PK\x03\x04"):
        raise ValueError("F7 export must be non-empty XLSX bytes.")
    sql = """
        INSERT INTO `f7_export_artifacts`
        (`export_id`, `job_id`, `project_code`, `source_instance_id`, `file_name`,
         `task_count`, `skipped_row_count`, `xlsx_blob`, `xlsx_sha256`)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE `export_id`=`export_id`
    """
    values = [
        export_id, job_id, project_code, source_instance_id, file_name,
        task_count, skipped_row_count, xlsx_blob, hashlib.sha256(xlsx_blob).hexdigest(),
    ]
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, values)
            return cur.lastrowid
    finally:
        conn.close()


def fetch_f7_export_artifact(export_id):
    """Read one persisted F7 Excel artifact for an authenticated delivery route."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT `export_id`, `job_id`, `project_code`, `source_instance_id`,
                       `file_name`, `task_count`, `skipped_row_count`, `xlsx_blob`, `xlsx_sha256`
                FROM `f7_export_artifacts` WHERE `export_id`=%s
                """,
                [export_id],
            )
            return cur.fetchone()
    finally:
        conn.close()


def delete_f7_export_artifacts(job_id):
    """Remove an export artifact if its worker job failed before completion."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `f7_export_artifacts` WHERE `job_id`=%s", [job_id])
            return cur.rowcount
    finally:
        conn.close()


def fetch_gantt_chart_artifact(chart_id):
    """Read one persisted Gantt artifact, including bytes, for the authenticated API route."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT `chart_id`, `job_id`, `project_name`, `image_png`, `image_sha256`,
                       `html_blob`, `html_sha256`
                FROM `gantt_chart_artifacts` WHERE `chart_id`=%s
                """,
                [chart_id],
            )
            return cur.fetchone()
    finally:
        conn.close()


def delete_gantt_chart_artifacts(job_id):
    """Remove partial Gantt artifacts when their worker job fails before completion."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `gantt_chart_artifacts` WHERE `job_id`=%s", [job_id])
            return cur.rowcount
    finally:
        conn.close()
