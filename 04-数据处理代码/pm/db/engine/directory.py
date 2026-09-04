# -*- coding: utf-8 -*-
"""钉钉人员目录快照（dingtalk_person_directory）的读写"""
from datetime import datetime

from . import core

DINGTALK_DIRECTORY_COLUMNS = (
    "user_id", "user_name", "department_name", "department_path", "lookup_status", "last_synced_at",
)


def upsert_person_directory(rows):
    """Upsert reusable DingTalk directory rows keyed only by ``user_id``."""
    if not rows:
        return 0
    normalized = []
    synced_at = datetime.now().replace(microsecond=0)
    for row in rows:
        user_id = str(row.get("user_id") or "").strip()
        if not user_id:
            continue
        normalized.append({
            "user_id": user_id,
            "user_name": row.get("user_name"),
            "department_name": row.get("department_name"),
            "department_path": row.get("department_path"),
            "lookup_status": row.get("lookup_status") or "LOOKUP_FAILED",
            "last_synced_at": row.get("last_synced_at") or synced_at,
        })
    if not normalized:
        return 0
    cols = list(DINGTALK_DIRECTORY_COLUMNS)
    placeholders = ",".join(["%s"] * len(cols))
    # A transient lookup failure must not erase the last known department.
    # Successful and explicit no-lab results replace the department fields;
    # other statuses only advance status/timestamp and retain old values.
    update = ",".join([
        "`user_name`=VALUES(`user_name`)",
        "`department_name`=IF(VALUES(`lookup_status`) IN ('OK','NO_LAB_DEPARTMENT'), "
        "VALUES(`department_name`), `department_name`)",
        "`department_path`=IF(VALUES(`lookup_status`) IN ('OK','NO_LAB_DEPARTMENT'), "
        "VALUES(`department_path`), `department_path`)",
        "`lookup_status`=VALUES(`lookup_status`)",
        "`last_synced_at`=VALUES(`last_synced_at`)",
    ])
    sql = (
        "INSERT INTO `dingtalk_person_directory` "
        f"(`{'`,`'.join(cols)}`) VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {update}"
    )
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.executemany(
                sql,
                [[core._to_native(row[column]) for column in cols] for row in normalized],
            )
            return len(normalized)
    finally:
        conn.close()


def fetch_person_directory(user_ids=None):
    """Read cached directory rows, optionally restricted to a userid set."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            if user_ids is None:
                cur.execute(
                    "SELECT * FROM `dingtalk_person_directory` ORDER BY `user_id`"
                )
            else:
                ids = [str(value).strip() for value in user_ids if str(value).strip()]
                if not ids:
                    return []
                placeholders = ",".join(["%s"] * len(ids))
                cur.execute(
                    "SELECT * FROM `dingtalk_person_directory` "
                    f"WHERE `user_id` IN ({placeholders}) ORDER BY `user_id`",
                    ids,
                )
            return cur.fetchall()
    finally:
        conn.close()
