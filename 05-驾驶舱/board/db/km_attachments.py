# -*- coding: utf-8 -*-
"""关键指标附件存储；文件字节只通过受控接口读取。"""
from __future__ import annotations

import hashlib
import json

from db import engine


META_COLUMNS = ("`id`, `project_code`, `module_key`, `row_key`, `section_key`, `filename`, "
                "`mime_type`, `byte_size`, `sha256`, `uploaded_by`, `uploaded_by_name`, "
                "`uploaded_at`, `deleted_at`")


def _metadata(row):
    if not row:
        return None
    return {
        "id": row["id"], "code": row["project_code"], "module": row["module_key"],
        "rowKey": row["row_key"] or "", "sectionKey": row["section_key"] or "",
        "filename": row["filename"], "mime": row["mime_type"],
        "size": row["byte_size"], "sha256": row["sha256"],
        "uploadedBy": row["uploaded_by_name"] or row["uploaded_by"],
        "uploadedAt": row["uploaded_at"].isoformat() if row["uploaded_at"] else "",
        "deleted": bool(row["deleted_at"]),
    }


def list_files(code: str, module: str, row_key: str = "", section_key: str = "") -> list[dict]:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT %s FROM `board_km_attachment` WHERE `project_code` = %%s "
                        "AND `module_key` = %%s AND `row_key` <=> %%s AND `section_key` <=> %%s "
                        "AND `deleted_at` IS NULL ORDER BY `id`" % META_COLUMNS,
                        (code, module, row_key or None, section_key or None))
            return [_metadata(row) for row in cur.fetchall()]
    finally:
        conn.close()


def fetch_file(file_id: int, *, include_content: bool = False) -> dict | None:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            columns = "*" if include_content else META_COLUMNS
            cur.execute("SELECT %s FROM `board_km_attachment` WHERE `id` = %%s" % columns,
                        (file_id,))
            row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        return None
    return dict(_metadata(row), content=bytes(row["content"]) if include_content else None)


def save_file(code: str, module: str, row_key: str, section_key: str, filename: str,
              mime: str, content: bytes, *, actor: str, actor_name: str) -> dict:
    digest = hashlib.sha256(content).hexdigest()
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO `board_km_attachment` "
                        "(`project_code`, `module_key`, `row_key`, `section_key`, `filename`, "
                        "`mime_type`, `byte_size`, `sha256`, `content`, `uploaded_by`, `uploaded_by_name`) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        (code, module, row_key or None, section_key or None, filename, mime,
                         len(content), digest, content, actor, actor_name))
            file_id = int(cur.lastrowid)
            cur.execute("INSERT INTO `board_row_history` "
                        "(`dataset`, `row_key`, `patch_after`, `actor`, `actor_name`) "
                        "VALUES ('km_attachment', %s, %s, %s, %s)",
                        (str(file_id), json.dumps(dict(code=code, module=module, filename=filename,
                                                       sha256=digest), ensure_ascii=False), actor, actor_name))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return fetch_file(file_id)


def set_deleted(file_id: int, deleted: bool, *, actor: str, actor_name: str) -> bool:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `deleted_at` FROM `board_km_attachment` WHERE `id` = %s FOR UPDATE", (file_id,))
            row = cur.fetchone()
            if not row or bool(row["deleted_at"]) == deleted:
                conn.rollback()
                return False
            if deleted:
                cur.execute("UPDATE `board_km_attachment` SET `deleted_at` = NOW(), "
                            "`deleted_by` = %s WHERE `id` = %s", (actor, file_id))
            else:
                cur.execute("UPDATE `board_km_attachment` SET `deleted_at` = NULL, "
                            "`deleted_by` = NULL WHERE `id` = %s", (file_id,))
            cur.execute("INSERT INTO `board_row_history` "
                        "(`dataset`, `row_key`, `patch_before`, `patch_after`, `actor`, `actor_name`) "
                        "VALUES ('km_attachment', %s, %s, %s, %s, %s)",
                        (str(file_id), json.dumps({"deleted": not deleted}),
                         json.dumps({"deleted": deleted}), actor, actor_name))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return True
