# -*- coding: utf-8 -*-
"""MySQL 底单库：连接、建表与行读写。

行按 ``(dataset, row_key)`` 唯一，``row_index`` 保存导入顺序——V6 的编辑
覆盖层对 issues/risks 用数组下标做 key，下发顺序变了编辑就会串行。
"""
from __future__ import annotations

import json
from typing import Any, Iterable

import pymysql
from pymysql.cursors import DictCursor

from config import MYSQL, mysql_configured


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS `board_dataset_rows` (
      `id` BIGINT NOT NULL AUTO_INCREMENT,
      `dataset` VARCHAR(32) NOT NULL,
      `row_key` VARCHAR(191) NOT NULL,
      `row_index` INT NOT NULL DEFAULT 0,
      `payload` JSON NOT NULL,
      `updated_by` VARCHAR(64) NULL,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_board_dataset_row` (`dataset`, `row_key`),
      KEY `idx_board_dataset_order` (`dataset`, `row_index`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='驾驶舱底单基线行'
    """,
    """
    CREATE TABLE IF NOT EXISTS `board_row_edits` (
      `id` BIGINT NOT NULL AUTO_INCREMENT,
      `dataset` VARCHAR(32) NOT NULL,
      `row_key` VARCHAR(191) NOT NULL,
      `patch` JSON NOT NULL,
      `edited_by` VARCHAR(64) NOT NULL,
      `edited_by_name` VARCHAR(64) NULL,
      `edited_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_board_row_edit` (`dataset`, `row_key`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='行编辑覆盖层，对应 V6 的 EDITS'
    """,
    """
    CREATE TABLE IF NOT EXISTS `board_row_history` (
      `id` BIGINT NOT NULL AUTO_INCREMENT,
      `dataset` VARCHAR(32) NOT NULL,
      `row_key` VARCHAR(191) NOT NULL,
      `patch_before` JSON NULL,
      `patch_after` JSON NULL,
      `actor` VARCHAR(64) NOT NULL,
      `actor_name` VARCHAR(64) NULL,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      KEY `idx_board_history_row` (`dataset`, `row_key`, `id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='每次编辑留痕，可追溯谁改了什么'
    """,
    """
    CREATE TABLE IF NOT EXISTS `board_user_state` (
      `user_id` VARCHAR(64) NOT NULL,
      `state` JSON NOT NULL,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`user_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='每人的页面状态：页签/月份/筛选'
    """,
    """
    CREATE TABLE IF NOT EXISTS `board_action_log` (
      `id` BIGINT NOT NULL AUTO_INCREMENT,
      `user_id` VARCHAR(64) NOT NULL,
      `actor_name` VARCHAR(64) NULL,
      `acted_at` VARCHAR(32) NULL,
      `action` VARCHAR(64) NOT NULL,
      `detail` TEXT NULL,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      KEY `idx_board_log_user` (`user_id`, `id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='填报操作日志，actor 由服务端写入'
    """,
    """
    CREATE TABLE IF NOT EXISTS `board_files` (
      `id` BIGINT NOT NULL AUTO_INCREMENT,
      `kind` VARCHAR(16) NOT NULL,
      `dataset` VARCHAR(64) NULL,
      `filename` VARCHAR(255) NOT NULL,
      `content_text` MEDIUMTEXT NULL,
      `content_xlsx` MEDIUMBLOB NULL,
      `row_count` INT NULL,
      `content_hash` CHAR(64) NULL,
      `created_by` VARCHAR(64) NOT NULL,
      `created_by_name` VARCHAR(64) NULL,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      KEY `idx_board_files_kind` (`kind`, `id`),
      KEY `idx_board_files_hash` (`dataset`, `kind`, `content_hash`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='导入导出的原始文件留档'
    """,
    """
    CREATE TABLE IF NOT EXISTS `board_shared_state` (
      `k` VARCHAR(64) NOT NULL,
      `payload` JSON NOT NULL,
      `updated_by` VARCHAR(64) NULL,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`k`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='批示、AI 配置等共享小块状态'
    """,
)


class DatabaseNotConfigured(RuntimeError):
    """MySQL 未配置；调用方应给出明确提示而不是静默返回空数据。"""


def get_conn():
    if not mysql_configured():
        raise DatabaseNotConfigured("MySQL 未配置：请设置 PM_MYSQL_HOST / PM_MYSQL_USER。")
    return pymysql.connect(
        host=MYSQL["host"],
        port=MYSQL["port"],
        user=MYSQL["user"],
        password=MYSQL["password"],
        database=MYSQL["db"],
        charset=MYSQL["charset"],
        cursorclass=DictCursor,
        autocommit=False,
    )


def ensure_schema() -> None:
    """可重复执行的建表；不改动已存在表的数据。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            for statement in SCHEMA_STATEMENTS:
                cur.execute(statement)
            # CREATE TABLE IF NOT EXISTS 不给已存在的表补列，所以显式做一次可重复执行的加列。
            cur.execute("SHOW COLUMNS FROM `board_files`")
            if "content_hash" not in {row["Field"] for row in cur.fetchall()}:
                cur.execute(
                    "ALTER TABLE `board_files` ADD COLUMN `content_hash` CHAR(64) NULL, "
                    "ADD KEY `idx_board_files_hash` (`dataset`, `kind`, `content_hash`)"
                )
        conn.commit()
    finally:
        conn.close()


def replace_dataset(dataset: str, rows: Iterable[tuple[str, dict]], updated_by: str | None = None) -> int:
    """整表替换一个底单：先清空该 dataset 再按序写入，单事务提交。"""
    payload_rows = [
        (dataset, row_key, index, json.dumps(row, ensure_ascii=False), updated_by)
        for index, (row_key, row) in enumerate(rows)
    ]
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_dataset_rows` WHERE `dataset` = %s", (dataset,))
            if payload_rows:
                cur.executemany(
                    "INSERT INTO `board_dataset_rows` "
                    "(`dataset`, `row_key`, `row_index`, `payload`, `updated_by`) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    payload_rows,
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return len(payload_rows)


def fetch_all_datasets() -> dict[str, list[dict[str, Any]]]:
    """一次读回全部底单，按 dataset 分组并保持 row_index 顺序。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `dataset`, `row_key`, `payload` FROM `board_dataset_rows` "
                "ORDER BY `dataset`, `row_index`, `id`"
            )
            records = cur.fetchall()
    finally:
        conn.close()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        payload = record["payload"]
        if isinstance(payload, (str, bytes, bytearray)):
            payload = json.loads(payload)
        grouped.setdefault(record["dataset"], []).append(payload)
    return grouped


def dataset_counts() -> dict[str, int]:
    """各底单行数，用于装载后的核对。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `dataset`, COUNT(*) AS `n` FROM `board_dataset_rows` GROUP BY `dataset`"
            )
            return {row["dataset"]: int(row["n"]) for row in cur.fetchall()}
    finally:
        conn.close()


def fetch_dataset_rows_with_keys() -> dict[str, list[tuple[str, dict[str, Any]]]]:
    """读回底单并保留 row_key，供服务端下发下标↔主键映射表。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `dataset`, `row_key`, `payload` FROM `board_dataset_rows` "
                "ORDER BY `dataset`, `row_index`, `id`"
            )
            records = cur.fetchall()
    finally:
        conn.close()
    grouped: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for record in records:
        payload = record["payload"]
        if isinstance(payload, (str, bytes, bytearray)):
            payload = json.loads(payload)
        grouped.setdefault(record["dataset"], []).append((record["row_key"], payload))
    return grouped


# ---------- 编辑覆盖层 ----------

def fetch_row_edits() -> dict[str, dict[str, dict[str, Any]]]:
    """读回全部编辑覆盖层，形如 {dataset: {row_key: patch}}。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `dataset`, `row_key`, `patch` FROM `board_row_edits`")
            records = cur.fetchall()
    finally:
        conn.close()
    grouped: dict[str, dict[str, dict[str, Any]]] = {}
    for record in records:
        patch = record["patch"]
        if isinstance(patch, (str, bytes, bytearray)):
            patch = json.loads(patch)
        grouped.setdefault(record["dataset"], {})[record["row_key"]] = patch
    return grouped


def apply_row_edits(changes: list[dict[str, Any]], actor: str, actor_name: str = "") -> None:
    """按行写入/删除编辑覆盖层，并记录变更前后。

    只处理调用方明确提交的行，绝不整表覆盖——否则并发编辑时，后提交的人会
    用自己的快照抹掉别人刚写入的其它行。
    """
    if not changes:
        return
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            for change in changes:
                dataset = change["dataset"]
                row_key = change["rowKey"]
                patch = change.get("patch")
                cur.execute(
                    "SELECT `patch` FROM `board_row_edits` WHERE `dataset` = %s AND `row_key` = %s",
                    (dataset, row_key),
                )
                current = cur.fetchone()
                before = current["patch"] if current else None
                if isinstance(before, (str, bytes, bytearray)):
                    before = json.loads(before)
                if patch is None:
                    cur.execute(
                        "DELETE FROM `board_row_edits` WHERE `dataset` = %s AND `row_key` = %s",
                        (dataset, row_key),
                    )
                else:
                    cur.execute(
                        "INSERT INTO `board_row_edits` "
                        "(`dataset`, `row_key`, `patch`, `edited_by`, `edited_by_name`) "
                        "VALUES (%s, %s, %s, %s, %s) "
                        "ON DUPLICATE KEY UPDATE `patch` = VALUES(`patch`), "
                        "`edited_by` = VALUES(`edited_by`), `edited_by_name` = VALUES(`edited_by_name`)",
                        (dataset, row_key, json.dumps(patch, ensure_ascii=False), actor, actor_name),
                    )
                cur.execute(
                    "INSERT INTO `board_row_history` "
                    "(`dataset`, `row_key`, `patch_before`, `patch_after`, `actor`, `actor_name`) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        dataset,
                        row_key,
                        json.dumps(before, ensure_ascii=False) if before is not None else None,
                        json.dumps(patch, ensure_ascii=False) if patch is not None else None,
                        actor,
                        actor_name,
                    ),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def append_dataset_row(dataset: str, row_key: str, payload: dict[str, Any], actor: str) -> None:
    """在底单末尾追加一行（V6 的新增问题、批示转问题会走这里）。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COALESCE(MAX(`row_index`), -1) + 1 AS `next_index` "
                "FROM `board_dataset_rows` WHERE `dataset` = %s",
                (dataset,),
            )
            next_index = int(cur.fetchone()["next_index"])
            cur.execute(
                "INSERT INTO `board_dataset_rows` "
                "(`dataset`, `row_key`, `row_index`, `payload`, `updated_by`) "
                "VALUES (%s, %s, %s, %s, %s)",
                (dataset, row_key, next_index, json.dumps(payload, ensure_ascii=False), actor),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------- 个人状态 / 日志 / 共享状态 ----------

def fetch_user_state(user_id: str) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `state` FROM `board_user_state` WHERE `user_id` = %s", (user_id,))
            record = cur.fetchone()
    finally:
        conn.close()
    if not record:
        return None
    state = record["state"]
    return json.loads(state) if isinstance(state, (str, bytes, bytearray)) else state


def save_user_state(user_id: str, state: dict[str, Any]) -> None:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO `board_user_state` (`user_id`, `state`) VALUES (%s, %s) "
                "ON DUPLICATE KEY UPDATE `state` = VALUES(`state`)",
                (user_id, json.dumps(state, ensure_ascii=False)),
            )
        conn.commit()
    finally:
        conn.close()


def fetch_action_log(user_id: str, limit: int = 800) -> list[dict[str, Any]]:
    """只读自己的操作日志，顺序与 V6 一致（旧在前）。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `acted_at`, `actor_name`, `action`, `detail` FROM `board_action_log` "
                "WHERE `user_id` = %s ORDER BY `id` DESC LIMIT %s",
                (user_id, int(limit)),
            )
            records = cur.fetchall()
    finally:
        conn.close()
    return [
        {"t": row["acted_at"] or "", "who": row["actor_name"] or "", "act": row["action"], "det": row["detail"] or ""}
        for row in reversed(records)
    ]


def append_action_log(user_id: str, entries: list[dict[str, Any]]) -> int:
    if not entries:
        return 0
    rows = [
        (
            user_id,
            str(entry.get("who") or "")[:64],
            str(entry.get("t") or "")[:32],
            str(entry.get("act") or "")[:64],
            str(entry.get("det") or ""),
        )
        for entry in entries
    ]
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO `board_action_log` "
                "(`user_id`, `actor_name`, `acted_at`, `action`, `detail`) VALUES (%s, %s, %s, %s, %s)",
                rows,
            )
        conn.commit()
    finally:
        conn.close()
    return len(rows)


# ---------- 导入导出留档 ----------

def save_file(
    kind: str,
    filename: str,
    *,
    dataset: str | None,
    content_text: str | None,
    content_xlsx: bytes | None,
    row_count: int | None,
    created_by: str,
    created_by_name: str = "",
    content_hash: str | None = None,
) -> int:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO `board_files` "
                "(`kind`, `dataset`, `filename`, `content_text`, `content_xlsx`, `row_count`, "
                "`content_hash`, `created_by`, `created_by_name`) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (kind, dataset, filename, content_text, content_xlsx, row_count,
                 content_hash, created_by, created_by_name),
            )
            file_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()
    return int(file_id)


def latest_snapshot_hash(dataset: str) -> str | None:
    """该底单最近一份快照的内容摘要；反复导入同一份数据时据此跳过重复快照。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `content_hash` FROM `board_files` "
                "WHERE `kind` = 'snapshot' AND `dataset` = %s ORDER BY `id` DESC LIMIT 1",
                (dataset,),
            )
            record = cur.fetchone()
    finally:
        conn.close()
    return record["content_hash"] if record else None


def list_files(limit: int = 100, owner: str | None = None) -> list[dict[str, Any]]:
    """只返回元数据，不带文件内容。``owner`` 非空时只列该人自己的留档。"""
    columns = (
        "SELECT `id`, `kind`, `dataset`, `filename`, `row_count`, `created_by_name`, "
        "`created_at`, LENGTH(`content_xlsx`) AS `xlsx_bytes` FROM `board_files`"
    )
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if owner:
                cur.execute(f"{columns} WHERE `created_by` = %s ORDER BY `id` DESC LIMIT %s", (owner, int(limit)))
            else:
                cur.execute(f"{columns} ORDER BY `id` DESC LIMIT %s", (int(limit),))
            return list(cur.fetchall())
    finally:
        conn.close()


def fetch_file(file_id: int, owner: str | None = None) -> dict[str, Any] | None:
    """``owner`` 非空时，别人创建的留档一律当作不存在。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if owner:
                cur.execute(
                    "SELECT `id`, `kind`, `dataset`, `filename`, `content_text`, `content_xlsx` "
                    "FROM `board_files` WHERE `id` = %s AND `created_by` = %s",
                    (int(file_id), owner),
                )
            else:
                cur.execute(
                    "SELECT `id`, `kind`, `dataset`, `filename`, `content_text`, `content_xlsx` "
                    "FROM `board_files` WHERE `id` = %s",
                    (int(file_id),),
                )
            return cur.fetchone()
    finally:
        conn.close()


def fetch_shared_state(key: str) -> Any:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `payload` FROM `board_shared_state` WHERE `k` = %s", (key,))
            record = cur.fetchone()
    finally:
        conn.close()
    if not record:
        return None
    payload = record["payload"]
    return json.loads(payload) if isinstance(payload, (str, bytes, bytearray)) else payload


def save_shared_state(key: str, payload: Any, updated_by: str) -> None:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO `board_shared_state` (`k`, `payload`, `updated_by`) VALUES (%s, %s, %s) "
                "ON DUPLICATE KEY UPDATE `payload` = VALUES(`payload`), `updated_by` = VALUES(`updated_by`)",
                (key, json.dumps(payload, ensure_ascii=False), updated_by),
            )
        conn.commit()
    finally:
        conn.close()
