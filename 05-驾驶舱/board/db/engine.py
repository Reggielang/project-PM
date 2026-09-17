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
      `version` INT NOT NULL DEFAULT 1,
      `deleted_at` DATETIME NULL,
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


class RowVersionConflict(RuntimeError):
    """别人先一步改了同一行。调用方必须让用户刷新后重来，不能静默覆盖。"""

    def __init__(self, dataset: str, row_key: str):
        super().__init__(f"{dataset}/{row_key} 已被其他人修改")
        self.dataset = dataset
        self.row_key = row_key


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
            # 行版本号：两个人同时编辑同一行时，后保存的人要被拦下而不是静默覆盖。
            cur.execute("SHOW COLUMNS FROM `board_dataset_rows`")
            columns = {row["Field"] for row in cur.fetchall()}
            if "version" not in columns:
                cur.execute(
                    "ALTER TABLE `board_dataset_rows` "
                    "ADD COLUMN `version` INT NOT NULL DEFAULT 1"
                )
            # 软删除：误增的一行要能撤掉，但不真删——留痕和历史导出都还要用得上它。
            if "deleted_at" not in columns:
                cur.execute(
                    "ALTER TABLE `board_dataset_rows` ADD COLUMN `deleted_at` DATETIME NULL"
                )
        conn.commit()
    finally:
        conn.close()


def soft_delete_row(dataset: str, row_key: str, actor: str, actor_name: str = "",
                    version: int | None = None) -> None:
    """标记删除一行，不真删。

    留着行本身，是因为 ``board_row_history`` 的留痕、导出的历史文件都还指向它；
    真删之后这些引用就成了断线。读取一律带 ``deleted_at IS NULL``，页面上看不见。
    """
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `payload`, `version` FROM `board_dataset_rows` "
                "WHERE `dataset` = %s AND `row_key` = %s AND `deleted_at` IS NULL FOR UPDATE",
                (dataset, row_key),
            )
            found = cur.fetchone()
            if not found:
                raise ValueError(f"底单 {dataset} 里没有 {row_key} 这一行")
            if version is not None and int(version) != int(found["version"]):
                raise RowVersionConflict(dataset, row_key)
            before = found["payload"]
            if isinstance(before, (str, bytes, bytearray)):
                before = json.loads(before)
            cur.execute(
                "UPDATE `board_dataset_rows` SET `deleted_at` = NOW(), `updated_by` = %s, "
                "`version` = `version` + 1 WHERE `dataset` = %s AND `row_key` = %s",
                (actor, dataset, row_key),
            )
            cur.execute(
                "INSERT INTO `board_row_history` "
                "(`dataset`, `row_key`, `patch_before`, `patch_after`, `actor`, `actor_name`) "
                "VALUES (%s, %s, %s, NULL, %s, %s)",
                (dataset, row_key, json.dumps(before, ensure_ascii=False), actor, actor_name),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def replace_dataset(dataset: str, rows: Iterable[tuple[str, dict]], updated_by: str | None = None) -> int:
    """整表替换一个底单：先清空该 dataset 再按序写入，单事务提交。

    **连同该底单的编辑覆盖层一起清掉。** 整表导入是「这张表从现在起以这份为准」的声明，
    留着旧覆盖层的话，之前被编辑过的行会在合并时把导入的新值盖回去——
    页面上看起来就是「导入没生效」，而且只对改过的那几行不生效，最难查。
    覆盖前快照已经在路由层存好，需要回退走 restore_snapshot.py。
    """
    payload_rows = [
        (dataset, row_key, index, json.dumps(row, ensure_ascii=False), updated_by)
        for index, (row_key, row) in enumerate(rows)
    ]
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_dataset_rows` WHERE `dataset` = %s", (dataset,))
            cur.execute("DELETE FROM `board_row_edits` WHERE `dataset` = %s", (dataset,))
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
                "WHERE `deleted_at` IS NULL ORDER BY `dataset`, `row_index`, `id`"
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
    return {name: [(key, row) for key, row, _v in rows]
            for name, rows in fetch_dataset_rows_with_versions().items()}


def fetch_dataset_rows_with_versions() -> dict[str, list[tuple[str, dict[str, Any], int]]]:
    """同上，但把行版本号一起带出来——提交编辑时要拿它和库里的比。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `dataset`, `row_key`, `payload`, `version` FROM `board_dataset_rows` "
                "WHERE `deleted_at` IS NULL ORDER BY `dataset`, `row_index`, `id`"
            )
            records = cur.fetchall()
    finally:
        conn.close()
    grouped: dict[str, list[tuple[str, dict[str, Any], int]]] = {}
    for record in records:
        payload = record["payload"]
        if isinstance(payload, (str, bytes, bytearray)):
            payload = json.loads(payload)
        grouped.setdefault(record["dataset"], []).append(
            (record["row_key"], payload, int(record["version"]))
        )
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
    """把改动直接合并进底单行的 payload —— 一条记录只有一个当前值。

    只处理调用方明确提交的行，绝不整表覆盖——否则并发编辑时，后提交的人会
    用自己的快照抹掉别人刚写入的其它行。

    原来这里写的是 ``board_row_edits`` 覆盖层，合并交给浏览器里的 applyEdits()。
    两层模型不符合表单系统的常识：同一条记录两个值来源，直接查底单表看到的是旧值，
    整表导入还会被旧覆盖层盖回去。现在合并在写入时完成，覆盖层只剩历史遗留。

    顺带把这一行的历史覆盖层删掉，让老数据随着编辑自然排空——不删的话读取时
    它会盖在刚写入的新值上面，这次编辑就白做了。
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
                if not patch:
                    # 一层模型里没有「撤销」这个动作：记录只有当前值，要改回去就再填一次。
                    continue
                cur.execute(
                    "SELECT `payload`, `version` FROM `board_dataset_rows` "
                    "WHERE `dataset` = %s AND `row_key` = %s AND `deleted_at` IS NULL FOR UPDATE",
                    (dataset, row_key),
                )
                found = cur.fetchone()
                if not found:
                    raise ValueError(f"底单 {dataset} 里没有 {row_key} 这一行")
                expected = change.get("version")
                if expected is not None and int(expected) != int(found["version"]):
                    # 两个人同时开着同一行的编辑弹窗，各自提交的是整张表单。
                    # 不比版本号的话，后保存的人会用自己那份过期快照抹掉前一个人的全部改动。
                    raise RowVersionConflict(dataset, row_key)
                before = found["payload"]
                if isinstance(before, (str, bytes, bytearray)):
                    before = json.loads(before)
                # 这一行如果还有历史覆盖层，用户看到的是叠加后的值，留痕要以它为准。
                cur.execute(
                    "SELECT `patch` FROM `board_row_edits` WHERE `dataset` = %s AND `row_key` = %s",
                    (dataset, row_key),
                )
                residual = cur.fetchone()
                if residual:
                    stale = residual["patch"]
                    if isinstance(stale, (str, bytes, bytearray)):
                        stale = json.loads(stale)
                    if isinstance(stale, dict):
                        before = {**before, **stale}
                after = {**before, **patch}
                cur.execute(
                    "UPDATE `board_dataset_rows` SET `payload` = %s, `updated_by` = %s, "
                    "`version` = `version` + 1 WHERE `dataset` = %s AND `row_key` = %s",
                    (json.dumps(after, ensure_ascii=False), actor, dataset, row_key),
                )
                cur.execute(
                    "DELETE FROM `board_row_edits` WHERE `dataset` = %s AND `row_key` = %s",
                    (dataset, row_key),
                )
                # 列名沿用 patch_before / patch_after，存的已经是整行的前后值。
                cur.execute(
                    "INSERT INTO `board_row_history` "
                    "(`dataset`, `row_key`, `patch_before`, `patch_after`, `actor`, `actor_name`) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        dataset,
                        row_key,
                        json.dumps(before, ensure_ascii=False),
                        json.dumps(after, ensure_ascii=False),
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
