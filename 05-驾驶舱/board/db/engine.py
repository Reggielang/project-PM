# -*- coding: utf-8 -*-
"""MySQL 底单库：连接、建表与行读写。

行按 ``(dataset, row_key)`` 唯一，``row_index`` 保存导入顺序——V6 的编辑
覆盖层对 issues/risks 用数组下标做 key，下发顺序变了编辑就会串行。
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable

import pymysql
from pymysql.cursors import DictCursor

from config import MYSQL, mysql_configured
from data import km, spend
from data.datasets import require_goal_completion
from errors import FinanceInputError
from data import projects as projects_data
from db import km_schema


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
      `page` VARCHAR(32) NULL,
      `ip` VARCHAR(45) NULL,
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
    """
    CREATE TABLE IF NOT EXISTS `board_ai_call_log` (
      `id` BIGINT NOT NULL AUTO_INCREMENT,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `kind` VARCHAR(16) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `actor_name` VARCHAR(64) NULL,
      `page` VARCHAR(32) NULL,
      `as_of` VARCHAR(16) NULL,
      `model` VARCHAR(64) NULL,
      `ok` TINYINT(1) NOT NULL DEFAULT 0,
      `finished` TINYINT(1) NOT NULL DEFAULT 0,
      `error_type` VARCHAR(32) NULL,
      `duration_ms` INT NOT NULL DEFAULT 0,
      `prompt_tokens` INT NULL,
      `completion_tokens` INT NULL,
      `system_prompt` MEDIUMTEXT NULL,
      `user_prompt` MEDIUMTEXT NULL,
      `answer` MEDIUMTEXT NULL,
      `context_chars` INT NOT NULL DEFAULT 0,
      PRIMARY KEY (`id`),
      KEY `idx_board_ai_log_user` (`user_id`, `id`),
      KEY `idx_board_ai_log_time` (`created_at`, `id`),
      KEY `idx_board_ai_log_ok` (`ok`, `id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='AI 调用台账，每次调模型一行'
    """,
    """
    CREATE TABLE IF NOT EXISTS `board_push_log` (
      `id` BIGINT NOT NULL AUTO_INCREMENT,
      `week` VARCHAR(8) NOT NULL,
      `kind` VARCHAR(32) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `recipient_name` VARCHAR(64) NULL,
      `row_keys` JSON NOT NULL,
      `message_title` TEXT NULL,
      `message_text` MEDIUMTEXT NULL,
      `ok` TINYINT(1) NOT NULL DEFAULT 0,
      `error` VARCHAR(255) NULL,
      `sent_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      -- 只有成功的行才参与去重：失败行这一列是 NULL，而 MySQL 的唯一索引把 NULL
      -- 当作互不相同，所以同一人同一周可以失败任意多次、每次都留痕，下次重跑照样补发。
      -- 不能直接把 ok 放进唯一键——那样第二次失败就插不进去，等于把重试路堵死。
      `once_key` VARCHAR(160) GENERATED ALWAYS AS
        (IF(`ok` = 1, CONCAT(`week`, '|', `kind`, '|', `user_id`), NULL)) STORED,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_board_push_once` (`once_key`),
      KEY `idx_board_push_time` (`sent_at`, `id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='对外推送记录，按周去重'
    """,
    """
    CREATE TABLE IF NOT EXISTS `board_roster_members` (
      `user_id` VARCHAR(191) NOT NULL,
      `display_name` VARCHAR(191) NOT NULL,
      `department_id` BIGINT NOT NULL,
      `department_name` VARCHAR(255) NOT NULL,
      `inside_institute` TINYINT(1) NOT NULL,
      `snapshot_at` DATETIME(6) NOT NULL,
      PRIMARY KEY (`user_id`, `department_id`),
      KEY `idx_board_roster_name` (`display_name`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='钉钉花名册，每行一个账号的部门归属'
    """,
    """
    CREATE TABLE IF NOT EXISTS `board_access_grants` (
      `user_id` VARCHAR(191) NOT NULL,
      `board_person_name` VARCHAR(191) NOT NULL,
      `role` VARCHAR(32) NOT NULL,
      `permissions` JSON NOT NULL,
      `allowed_pages` JSON NOT NULL,
      `version` INT NOT NULL DEFAULT 1,
      `updated_by` VARCHAR(191) NULL,
      `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),
      PRIMARY KEY (`user_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='驾驶舱逐人有效授权，与花名册快照独立'
    """,
    """
    CREATE TABLE IF NOT EXISTS `board_role_policies` (
      `role` VARCHAR(32) NOT NULL,
      `permissions` JSON NOT NULL,
      `allowed_pages` JSON NOT NULL,
      `issue_categories` JSON NULL,
      `version` INT NOT NULL DEFAULT 1,
      `updated_by` VARCHAR(191) NULL,
      `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),
      PRIMARY KEY (`role`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='驾驶舱角色统一权限策略'
    """,
)


class RowVersionConflict(RuntimeError):
    """别人先一步改了同一行。调用方必须让用户刷新后重来，不能静默覆盖。"""

    def __init__(self, dataset: str, row_key: str):
        super().__init__(f"{dataset}/{row_key} 已被其他人修改")
        self.dataset = dataset
        self.row_key = row_key


class DatasetChanged(RuntimeError):
    """整表导入期间，这张底单已经被别人改过。

    行编辑有 version 乐观锁挡着，整表导入一直没有——两个人各自开着页面，
    后提交的那份整表覆盖先提交的，不报错也不提示。2026-09-18 就这么丢了 17 行问题
    （15:49 写进 50 行，15:50 另一个人的浏览器拿着 68 行的旧状态又推了一次）。
    """

    def __init__(self, dataset: str, actor_name: str = "", changed_at: str = ""):
        super().__init__(f"{dataset} 已被其他人改过")
        self.dataset = dataset
        self.actor_name = actor_name
        self.changed_at = changed_at


class DuplicateRowKey(RuntimeError):
    """这个主键已经有人用了。建项目时代码撞车走这里，不能兜成「请稍后重试」。"""

    def __init__(self, dataset: str, row_key: str):
        super().__init__(f"{dataset}/{row_key} 已存在")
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
            cur.execute("SHOW COLUMNS FROM `board_push_log`")
            push_columns = {row["Field"] for row in cur.fetchall()}
            if "message_title" not in push_columns:
                cur.execute("ALTER TABLE `board_push_log` ADD COLUMN `message_title` TEXT NULL")
            if "message_text" not in push_columns:
                cur.execute("ALTER TABLE `board_push_log` ADD COLUMN `message_text` MEDIUMTEXT NULL")
            cur.execute("SHOW COLUMNS FROM `board_role_policies`")
            if "issue_categories" not in {row["Field"] for row in cur.fetchall()}:
                cur.execute("ALTER TABLE `board_role_policies` ADD COLUMN `issue_categories` JSON NULL")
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
            # 台账的「答完没有」标记，见 append/finish_ai_call。
            cur.execute("SHOW COLUMNS FROM `board_ai_call_log`")
            ai_columns = {row["Field"] for row in cur.fetchall()}
            if "finished" not in ai_columns:
                cur.execute(
                    "ALTER TABLE `board_ai_call_log` ADD COLUMN `finished` TINYINT(1) NOT NULL DEFAULT 0"
                )
            # question 改名成 user_prompt：台账现在按「送给模型的两条消息」记，
            # 用 CHANGE 而不是先加后删，老行的问题正文跟着搬过去。
            if "user_prompt" not in ai_columns:
                if "question" in ai_columns:
                    cur.execute(
                        "ALTER TABLE `board_ai_call_log` "
                        "CHANGE COLUMN `question` `user_prompt` MEDIUMTEXT NULL"
                    )
                else:
                    cur.execute(
                        "ALTER TABLE `board_ai_call_log` ADD COLUMN `user_prompt` MEDIUMTEXT NULL"
                    )
            if "system_prompt" not in ai_columns:
                cur.execute(
                    "ALTER TABLE `board_ai_call_log` "
                    "ADD COLUMN `system_prompt` MEDIUMTEXT NULL AFTER `completion_tokens`"
                )
            # context_hash 没人用：上下文正文本来就不入库时它才有意义，现在正文
            # 记在 system_prompt 里，要比对两次提问是不是同一份数据直接比正文。
            if "context_hash" in ai_columns:
                cur.execute("ALTER TABLE `board_ai_call_log` DROP COLUMN `context_hash`")
            # 操作日志记下改动发生在哪个页面：底单名只在导入/导出时出现在详情里，
            # 编辑类操作光看详情看不出是在哪一页动的。老记录留 NULL，前端显示「—」。
            cur.execute("SHOW COLUMNS FROM `board_action_log`")
            log_columns = {row["Field"] for row in cur.fetchall()}
            if "page" not in log_columns:
                cur.execute(
                    "ALTER TABLE `board_action_log` ADD COLUMN `page` VARCHAR(32) NULL"
                )
            # 登录留痕要记来源 IP。45 位是 IPv6 加 IPv4 映射前缀的最长写法。
            if "ip" not in log_columns:
                cur.execute(
                    "ALTER TABLE `board_action_log` ADD COLUMN `ip` VARCHAR(45) NULL"
                )
        conn.commit()
    finally:
        conn.close()
    # 关键指标的 14 张台账表，同样幂等。
    ensure_km_schema()


def _lock_it_projects(cur):
    # get_conn 返回独立 PyMySQL 连接；关闭连接会释放这把锁。
    cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", ("pmboard_dataset_it_projects",))
    if cur.fetchone()["acquired"] != 1:
        raise RuntimeError("IT工程正在写入，请稍后重试。")


def _lock_engineering_worklist(cur):
    # 各工程部写入路径共用；独立连接关闭时释放锁。
    cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", ("pmboard_dataset_engineering_worklist",))
    if cur.fetchone()["acquired"] != 1:
        raise RuntimeError("工程部工作清单正在写入，请稍后重试。")



# ---------- 财务写入：同一连接加锁、校验并重算 ----------

def _lock_finance(cur) -> None:
    cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", ("pmboard_finance",))
    if (cur.fetchone() or {}).get("acquired") != 1:
        raise FinanceInputError("财务数据正在更新，请稍后重试。")


def _decode(value):
    return json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value


def _finance_data(cur) -> dict:
    cur.execute(
        "SELECT `dataset`, `row_key`, `payload` FROM `board_dataset_rows` "
        "WHERE `dataset` IN ('projects','monthly','meta') AND `deleted_at` IS NULL "
        "ORDER BY `dataset`, `row_key` FOR UPDATE")
    data = {name: {} for name in ("projects", "monthly", "meta")}
    for row in cur.fetchall():
        data[row["dataset"]][row["row_key"]] = _decode(row["payload"])
    cur.execute("SELECT `dataset`, `row_key`, `patch` FROM `board_row_edits` "
                "WHERE `dataset` IN ('projects','monthly','meta') FOR UPDATE")
    for row in cur.fetchall():
        current = data[row["dataset"]].get(row["row_key"])
        if current is not None:
            current.update(_decode(row["patch"]) or {})
    return data


def _check_finance_rows(cur, dataset: str, rows, *, replacing: bool = False) -> None:
    state = _finance_data(cur)
    baseline = state["meta"].get("meta", {}).get("financeBaseline")
    if dataset == "monthly":
        spend.check_monthly([row for _key, row in rows], baseline)
    elif dataset == "projects":
        protected = spend.sources(list(state["projects"].values()), list(state["monthly"].values()), baseline)
        for key, row in rows:
            before = state["projects"].get(key)
            if before is None or key not in protected:
                continue
            for field in spend.SPEND_FIELDS:
                if (replacing or field in row) and row.get(field) != before.get(field):
                    if row.get(field) in (None, "") and before.get(field) in (None, ""):
                        continue
                    raise FinanceInputError("项目%s的支出由已确认财务数据及月度投入计算，不能手填%s。" %
                                            (key, field))


def _write_finance_payload(cur, dataset: str, key: str, after: dict, actor: str) -> int:
    cur.execute("SELECT `payload` FROM `board_dataset_rows` "
                "WHERE `dataset`=%s AND `row_key`=%s AND `deleted_at` IS NULL FOR UPDATE",
                (dataset, key))
    row = cur.fetchone()
    if not row or _decode(row["payload"]) == after:
        return 0
    cur.execute("UPDATE `board_dataset_rows` SET `payload`=%s, `updated_by`=%s, "
                "`version`=`version`+1 WHERE `dataset`=%s AND `row_key`=%s",
                (json.dumps(after, ensure_ascii=False), actor, dataset, key))
    cur.execute("DELETE FROM `board_row_edits` WHERE `dataset`=%s AND `row_key`=%s", (dataset, key))
    return 1


def _refresh_finance_cur(cur, actor: str) -> dict:
    state = _finance_data(cur)
    meta = state["meta"].get("meta", {})
    outcome = spend.recompute(list(state["projects"].values()), list(state["monthly"].values()),
                              baseline=meta.get("financeBaseline"))
    written = 0
    for key, patch in outcome["updates"].items():
        written += _write_finance_payload(cur, "projects", key, {**state["projects"][key], **patch}, actor)
    _write_finance_payload(cur, "meta", "meta", {**meta, **outcome["meta"]}, actor)
    return {"year": outcome["year"], "projects": written, "meta": outcome["meta"], **outcome["report"]}


def refresh_finance(actor: str) -> dict:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            _lock_finance(cur)
            result = _refresh_finance_cur(cur, actor)
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def soft_delete_row(dataset: str, row_key: str, actor: str, actor_name: str = "",
                    version: int | None = None, year: int | None = None) -> None:
    """标记删除一行，不真删。

    留着行本身，是因为 ``board_row_history`` 的留痕、导出的历史文件都还指向它；
    真删之后这些引用就成了断线。读取一律带 ``deleted_at IS NULL``，页面上看不见。
    """
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if dataset in ("projects", "monthly", "goals"):
                _lock_finance(cur)
            if dataset == "it_projects":
                _lock_it_projects(cur)
            if dataset == "engineering_worklist":
                _lock_engineering_worklist(cur)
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
            if dataset=="goals" and (not year or not version or before.get("year")!=year):
                raise RowVersionConflict(dataset,row_key)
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
            if dataset in ("projects", "monthly"):
                _refresh_finance_cur(cur, actor)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _token_of(cur, dataset: str) -> str:
    """这张底单当前状态的指纹。内容变了它就变，内容没变它就不变。

    不另建版本表：``board_dataset_rows`` 已经有足够的信息推出来。
    * ``MAX(id)``  —— 整表导入是先删后写，一定插出更大的自增 id；
    * ``COUNT(*)`` —— 单行增删；
    * ``MAX(version)`` / ``MAX(updated_at)`` —— 行编辑与软删（不动 id、不动行数）。
    四个一起取，上面任何一种写法都会让指纹变化。软删的行也算进来，
    因为「删掉一行」本身就是一次需要被看见的改动。
    """
    if dataset == "engineering_worklist":
        cur.execute("SELECT `row_key`, `version`, `deleted_at` FROM `board_dataset_rows` "
                    "WHERE `dataset` = %s ORDER BY `row_key`", (dataset,))
        content = json.dumps(cur.fetchall(), ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha256(content.encode("utf-8")).hexdigest()
    cur.execute(
        "SELECT COUNT(*) AS `n`, COALESCE(MAX(`id`), 0) AS `max_id`, "
        "COALESCE(MAX(`version`), 0) AS `max_v`, "
        "COALESCE(MAX(`updated_at`), '1970-01-01 00:00:00') AS `max_at` "
        "FROM `board_dataset_rows` WHERE `dataset` = %s",
        (dataset,),
    )
    row = cur.fetchone() or {}
    raw = "{}|{}|{}|{}".format(row.get("n"), row.get("max_id"), row.get("max_v"), row.get("max_at"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def dataset_tokens(datasets: Iterable[str]) -> dict[str, str]:
    """各底单当前的指纹，首屏随 payload 一起下发，导入时原样带回来比对。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            return {name: _token_of(cur, name) for name in datasets}
    finally:
        conn.close()


def _last_writer(cur, dataset: str) -> tuple[str, str]:
    """这张底单最近一次是谁、什么时候写的。只用来把冲突提示说具体。"""
    cur.execute(
        "SELECT `updated_by`, `updated_at` FROM `board_dataset_rows` "
        "WHERE `dataset` = %s ORDER BY `updated_at` DESC, `id` DESC LIMIT 1",
        (dataset,),
    )
    row = cur.fetchone() or {}
    return str(row.get("updated_by") or ""), str(row.get("updated_at") or "")


def replace_dataset(
    dataset: str,
    rows: Iterable[tuple[str, dict]],
    updated_by: str | None = None,
    expect_token: str | None = None,
    year: int | None = None,
) -> int:
    """整表替换一个底单：先清空该 dataset 再按序写入，单事务提交。

    **连同该底单的编辑覆盖层一起清掉。** 整表导入是「这张表从现在起以这份为准」的声明，
    留着旧覆盖层的话，之前被编辑过的行会在合并时把导入的新值盖回去——
    页面上看起来就是「导入没生效」，而且只对改过的那几行不生效，最难查。
    覆盖前快照已经在路由层存好，需要回退走 restore_snapshot.py。

    ``expect_token`` 是调用方读到这张表时的指纹（见 ``dataset_tokens``）。传了就先比对，
    对不上抛 ``DatasetChanged``，一行都不写。比对必须和写入在同一段串行区里做，
    否则「比完 → 写入」之间照样能插进来另一次导入，等于没锁。串行靠 ``GET_LOCK``：
    它是连接级的咨询锁，两次导入同一张表只能一前一后。

    不传 ``expect_token`` 就是无条件覆盖——脚本（restore_snapshot / migrate / sync_cost）
    走这条路，那是运维自己挑时间执行的，不该被页面上的指纹挡住。
    """
    rows = list(rows)
    payload_rows = [
        (dataset, row_key, index, json.dumps(row, ensure_ascii=False), updated_by)
        for index, (row_key, row) in enumerate(rows)
    ]
    lock_name = f"pmboard_dataset_{dataset}"
    conn = get_conn()
    locked = False
    try:
        with conn.cursor() as cur:
            if dataset=="goals":
                from db import years
                _lock_finance(cur)
                if years.active(cur):
                    raise FinanceInputError("请使用指定年度的目标导入或恢复。")
            if dataset in ("projects", "monthly", "meta"):
                _lock_finance(cur)
                if dataset in ("projects","meta"):
                    from db import years
                    if years.active(cur):
                        if dataset=="meta" or not year or not expect_token:
                            raise FinanceInputError("年度管理已启用，请用年度财务入口或带年份及指纹的项目底单。")
                        rows=years.project_rows(cur,rows,year,updated_by)
                        payload_rows=[(dataset,k,i,json.dumps(r,ensure_ascii=False),updated_by)
                                      for i,(k,r) in enumerate(rows)]
                _check_finance_rows(cur, dataset, rows, replacing=True)
            if expect_token is not None or dataset == "it_projects":
                cur.execute("SELECT GET_LOCK(%s, %s) AS `ok`", (lock_name, 10))
                locked = bool((cur.fetchone() or {}).get("ok"))
                if not locked:
                    # 拿不到锁多半是另一次导入正在写。让他重来，别排队等着写。
                    raise DatasetChanged(dataset, "", "")
            if expect_token is not None:
                current = _token_of(cur, dataset)
                if current != expect_token:
                    raise DatasetChanged(dataset, *_last_writer(cur, dataset))
            # 整表导入也属于项目更新。留痕必须和替换在同一事务里，否则提醒会
            # 把导入当成“整月没动”；财务和自动重算仍不写这份历史。
            previous = {}
            previous_versions = {}
            if dataset in projects_data.UPDATE_TRACKED_DATASETS or dataset == "it_projects":
                cur.execute(
                    "SELECT `row_key`, `payload`" + (", `version`" if dataset in ("it_projects","projects") else "") +
                    " FROM `board_dataset_rows` "
                    "WHERE `dataset` = %s AND `deleted_at` IS NULL", (dataset,))
                previous_rows = cur.fetchall()
                previous = {row["row_key"]: row["payload"] for row in previous_rows}
                previous_versions = {row["row_key"]: row.get("version", 0) for row in previous_rows}
            cur.execute("DELETE FROM `board_dataset_rows` WHERE `dataset` = %s", (dataset,))
            cur.execute("DELETE FROM `board_row_edits` WHERE `dataset` = %s", (dataset,))
            if payload_rows and dataset in ("it_projects","projects"):
                cur.executemany(
                    "INSERT INTO `board_dataset_rows` "
                    "(`dataset`, `row_key`, `row_index`, `payload`, `updated_by`, `version`) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    [row + (previous_versions.get(row[1], 0) + 1,) for row in payload_rows])
            elif payload_rows:
                cur.executemany(
                    "INSERT INTO `board_dataset_rows` "
                    "(`dataset`, `row_key`, `row_index`, `payload`, `updated_by`) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    payload_rows,
                )
            if dataset in projects_data.UPDATE_TRACKED_DATASETS or dataset == "it_projects":
                incoming = {row_key: payload for _name, row_key, _index, payload, _actor in payload_rows}
                history = []
                for row_key in sorted(previous.keys() | incoming.keys()):
                    before = previous.get(row_key)
                    if isinstance(before, dict):
                        before = json.dumps(before, ensure_ascii=False)
                    history.append((dataset, row_key, before, incoming.get(row_key),
                                    updated_by or "import"))
                if history:
                    cur.executemany(
                        "INSERT INTO `board_row_history` "
                        "(`dataset`, `row_key`, `patch_before`, `patch_after`, `actor`) "
                        "VALUES (%s, %s, %s, %s, %s)", history)
            if dataset in ("projects", "monthly"):
                _refresh_finance_cur(cur, updated_by or "import")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        # 锁要在关连接之前放掉：连接是从池子里来的话，不放就带着锁回去了。
        if locked:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
            except Exception:
                pass
        conn.close()
    return len(payload_rows)


def initialize_it_projects(rows: list[dict]) -> dict:
    """一次性初装，含软删行的存在检查与写入在同一把底单锁内。"""
    conn = get_conn()
    lock_name = "pmboard_dataset_it_projects"
    locked = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", (lock_name,))
            locked = cur.fetchone()["acquired"] == 1
            if not locked:
                raise RuntimeError("IT工程底单正在写入，请稍后重试。")
            cur.execute("SELECT COUNT(*) AS n FROM `board_dataset_rows` WHERE `dataset` = 'it_projects'")
            existing = int(cur.fetchone()["n"])
            if existing:
                return {"state": "already_initialized", "rows": existing}
            for index, row in enumerate(rows):
                body = json.dumps(row, ensure_ascii=False)
                cur.execute(
                    "INSERT INTO `board_dataset_rows` "
                    "(`dataset`, `row_key`, `row_index`, `payload`, `updated_by`) "
                    "VALUES ('it_projects', %s, %s, %s, 'it-initialization')",
                    (row["id"], index, body))
                cur.execute(
                    "INSERT INTO `board_row_history` "
                    "(`dataset`, `row_key`, `patch_before`, `patch_after`, `actor`, `actor_name`) "
                    "VALUES ('it_projects', %s, NULL, %s, 'it-initialization', 'IT初装')",
                    (row["id"], body))
        conn.commit()
        return {"state": "initialized", "rows": len(rows)}
    except Exception:
        conn.rollback()
        raise
    finally:
        try:
            if locked:
                with conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
        finally:
            conn.close()


def it_project_history(row_key: str, page: int = 1) -> dict | None:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM `board_dataset_rows` WHERE `dataset` = 'it_projects' "
                        "AND `row_key` = %s", (row_key,))
            if cur.fetchone() is None:
                return None
            cur.execute("SELECT COUNT(*) AS n FROM `board_row_history` "
                        "WHERE `dataset` = 'it_projects' AND `row_key` = %s", (row_key,))
            total = int(cur.fetchone()["n"])
            cur.execute(
                "SELECT `id`, `actor`, `actor_name`, `created_at`, `patch_before`, `patch_after` "
                "FROM `board_row_history` WHERE `dataset` = 'it_projects' AND `row_key` = %s "
                "ORDER BY `created_at` DESC, `id` DESC LIMIT 50 OFFSET %s", (row_key, (page - 1) * 50))
            items = []
            for row in cur.fetchall():
                decode = lambda v: json.loads(v) if isinstance(v, str) else v
                items.append({"id": row["id"], "actor": row["actor_name"] or row["actor"],
                              "createdAt": row["created_at"].isoformat(),
                              "before": decode(row["patch_before"]), "after": decode(row["patch_after"])})
            return {"items": items, "page": page, "total": total, "pageSize": 50}
    finally:
        conn.close()


def merge_engineering_worklist(rows: list[dict], actor: str, expect_token: str,
                               actor_name: str = "") -> int:
    """按标识合并工程清单；指纹、快照、行与历史均在同一事务内。"""
    import uuid
    from data.datasets import EDITABLE_FIELDS, patch_errors

    dataset = "engineering_worklist"
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            _lock_engineering_worklist(cur)
            if not expect_token or _token_of(cur, dataset) != expect_token:
                raise DatasetChanged(dataset, *_last_writer(cur, dataset))
            cur.execute("SELECT `row_key`,`payload`,`deleted_at`,`row_index` FROM `board_dataset_rows` "
                        "WHERE `dataset` = %s ORDER BY `row_index` FOR UPDATE", (dataset,))
            stored = {r["row_key"]: r for r in cur.fetchall()}
            prepared, seen = [], set()
            for row in rows:
                values = {k: v for k, v in row.items() if k != "id"}
                if set(values) - EDITABLE_FIELDS[dataset]:
                    raise ValueError("工程部文件包含未登记字段。")
                identifier = row.get("id")
                if identifier:
                    if not isinstance(identifier, str) or len(identifier) != 32:
                        raise ValueError("记录标识无效，请使用标准导出格式。")
                    try:
                        identifier = uuid.UUID(hex=identifier).hex
                    except ValueError as exc:
                        raise ValueError("记录标识无效。") from exc
                    if identifier not in stored or stored[identifier]["deleted_at"] is not None:
                        raise ValueError("记录标识不存在或已软删，不能导入恢复。")
                else:
                    identifier = uuid.uuid4().hex
                if identifier in seen:
                    raise ValueError("文件包含重复记录标识。")
                seen.add(identifier)
                before = _decode(stored[identifier]["payload"]) if identifier in stored else None
                after = {**(before or {}), **{k: v for k, v in values.items() if v is not None and v != ""},
                         "id": identifier}
                if not str(after.get("workItem") or "").strip():
                    raise ValueError("工程部工作清单必填：项目")
                bad = patch_errors(dataset, after)
                if bad:
                    raise ValueError(f"工程部字段校验失败：{bad}")
                prepared.append((identifier, before, after))
            previous = [_decode(r["payload"]) for r in stored.values() if r["deleted_at"] is None]
            if prepared and previous:
                content = json.dumps(previous, ensure_ascii=False)
                digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
                cur.execute("SELECT `content_hash` FROM `board_files` WHERE `kind` = 'snapshot' "
                            "AND `dataset` = %s ORDER BY `id` DESC LIMIT 1", (dataset,))
                latest = cur.fetchone()
                if not latest or latest["content_hash"] != digest:
                    cur.execute("INSERT INTO `board_files` (`kind`,`dataset`,`filename`,`content_text`,"
                                "`row_count`,`created_by`,`created_by_name`,`content_hash`) "
                                "VALUES ('snapshot',%s,%s,%s,%s,%s,%s,%s)",
                                (dataset,"覆盖前快照_工程部工作清单.json",content,len(previous),actor,actor_name,digest))
            next_index = max((r["row_index"] for r in stored.values()), default=-1) + 1
            for identifier, before, after in prepared:
                content = json.dumps(after, ensure_ascii=False)
                if before is None:
                    cur.execute("INSERT INTO `board_dataset_rows` (`dataset`,`row_key`,`row_index`,`payload`,`updated_by`) "
                                "VALUES (%s,%s,%s,%s,%s)", (dataset,identifier,next_index,content,actor))
                    next_index += 1
                else:
                    cur.execute("UPDATE `board_dataset_rows` SET `payload`=%s, `updated_by`=%s, `version`=`version`+1 "
                                "WHERE `dataset`=%s AND `row_key`=%s", (content,actor,dataset,identifier))
                cur.execute("DELETE FROM `board_row_edits` WHERE `dataset`=%s AND `row_key`=%s", (dataset,identifier))
                cur.execute("INSERT INTO `board_row_history` "
                            "(`dataset`,`row_key`,`patch_before`,`patch_after`,`actor`,`actor_name`) VALUES (%s,%s,%s,%s,%s,%s)",
                            (dataset,identifier,json.dumps(before,ensure_ascii=False) if before is not None else None,
                             content,actor,actor_name))
        conn.commit()
        return len(prepared)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize_engineering_worklist(rows: list[dict], source: dict | None = None) -> dict:
    """一次性初装，含软删行的存在检查与写入在同一把底单锁内。"""
    conn = get_conn()
    lock_name = "pmboard_dataset_engineering_worklist"
    locked = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", (lock_name,))
            locked = cur.fetchone()["acquired"] == 1
            if not locked:
                raise RuntimeError("工程部工作清单底单正在写入，请稍后重试。")
            cur.execute("SELECT COUNT(*) AS n FROM `board_dataset_rows` WHERE `dataset` = 'engineering_worklist'")
            existing = int(cur.fetchone()["n"])
            if existing:
                return {"state": "already_initialized", "rows": existing}
            for index, row in enumerate(rows):
                body = json.dumps(row, ensure_ascii=False)
                cur.execute(
                    "INSERT INTO `board_dataset_rows` "
                    "(`dataset`, `row_key`, `row_index`, `payload`, `updated_by`) "
                    "VALUES ('engineering_worklist', %s, %s, %s, 'engineering-initialization')",
                    (row["id"], index, body))
                cur.execute(
                    "INSERT INTO `board_row_history` "
                    "(`dataset`, `row_key`, `patch_before`, `patch_after`, `actor`, `actor_name`) "
                    "VALUES ('engineering_worklist', %s, NULL, %s, 'engineering-initialization', '工程部初装')",
                    (row["id"], body))
            cur.execute(
                "INSERT INTO `board_action_log` (`user_id`,`actor_name`,`action`,`detail`,`page`) "
                "VALUES ('engineering-initialization','工程部初装','工程部清单初装',%s,'工程部')",
                (json.dumps({"rows": len(rows), "source": source or {
                    "sheet": "2#楼施工详细计划表", "progressHeader": "进度（10.23）"}}, ensure_ascii=False),))
        conn.commit()
        return {"state": "initialized", "rows": len(rows)}
    except Exception:
        conn.rollback()
        raise
    finally:
        try:
            if locked:
                with conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
        finally:
            conn.close()



def initialize_staff_efficiency(source: dict) -> dict:
    """两份固定底稿原子初装；已有任一底单时保留现值。"""
    from data.staff_efficiency import DEPTS, PROJECTS
    from data.datasets import DATASETS_BY_NAME, row_key_for
    conn = get_conn()
    lock_name = "pmboard_staff_efficiency_initialization"
    locked = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", (lock_name,))
            locked = cur.fetchone()["acquired"] == 1
            if not locked:
                raise RuntimeError("人效比底稿正在初始化，请稍后重试。")
            cur.execute("SELECT COUNT(*) AS n FROM `board_dataset_rows` WHERE `dataset` IN (%s, %s)", (DEPTS, PROJECTS))
            existing = int(cur.fetchone()["n"])
            if existing:
                return {"state": "already_initialized", "rows": existing}
            count = 0
            for dataset, rows in ((DEPTS, source["depts"]), (PROJECTS, source["projects"])):
                for index, row in enumerate(rows):
                    key = row_key_for(DATASETS_BY_NAME[dataset], row, index)
                    body = json.dumps(row, ensure_ascii=False)
                    cur.execute(
                        "INSERT INTO `board_dataset_rows` "
                        "(`dataset`,`row_key`,`row_index`,`payload`,`updated_by`) VALUES (%s,%s,%s,%s,%s)",
                        (dataset, key, index, body, "staff-efficiency-initialization"))
                    cur.execute(
                        "INSERT INTO `board_row_history` "
                        "(`dataset`,`row_key`,`patch_before`,`patch_after`,`actor`,`actor_name`) VALUES (%s,%s,NULL,%s,%s,%s)",
                        (dataset, key, body, "staff-efficiency-initialization", "人效比初装"))
                    count += 1
            cur.execute(
                "INSERT INTO `board_action_log` (`user_id`,`actor_name`,`action`,`detail`,`page`) VALUES (%s,%s,%s,%s,%s)",
                ("staff-efficiency-initialization", "人效比初装", "人效比底稿初装",
                 json.dumps({"rows": count, "source": source["source"]}, ensure_ascii=False), "staff"))
        conn.commit()
        return {"state": "initialized", "rows": count, "departments": len(source["depts"]) - 1,
                "projects": len(source["projects"])}
    except Exception:
        conn.rollback()
        raise
    finally:
        try:
            if locked:
                with conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
        finally:
            conn.close()


def engineering_worklist_history(row_key: str, page: int = 1) -> dict | None:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM `board_dataset_rows` WHERE `dataset` = 'engineering_worklist' "
                        "AND `row_key` = %s", (row_key,))
            if cur.fetchone() is None:
                return None
            cur.execute("SELECT COUNT(*) AS n FROM `board_row_history` "
                        "WHERE `dataset` = 'engineering_worklist' AND `row_key` = %s", (row_key,))
            total = int(cur.fetchone()["n"])
            cur.execute(
                "SELECT `id`, `actor`, `actor_name`, `created_at`, `patch_before`, `patch_after` "
                "FROM `board_row_history` WHERE `dataset` = 'engineering_worklist' AND `row_key` = %s "
                "ORDER BY `created_at` DESC, `id` DESC LIMIT 50 OFFSET %s", (row_key, (page - 1) * 50))
            items = []
            for row in cur.fetchall():
                decode = lambda v: json.loads(v) if isinstance(v, str) else v
                items.append({"id": row["id"], "actor": row["actor_name"] or row["actor"],
                              "createdAt": row["created_at"].isoformat(),
                              "before": decode(row["patch_before"]), "after": decode(row["patch_after"])})
            return {"items": items, "page": page, "total": total, "pageSize": 50}
    finally:
        conn.close()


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


def fetch_dataset_rows_with_keys(
    datasets: Iterable[str] | None = None,
) -> dict[str, list[tuple[str, dict[str, Any]]]]:
    """读回底单并保留 row_key，供服务端下发下标↔主键映射表。"""
    return {name: [(key, row) for key, row, _v in rows]
            for name, rows in fetch_dataset_rows_with_versions(datasets).items()}


def fetch_dataset_rows_with_versions(
    datasets: Iterable[str] | None = None,
) -> dict[str, list[tuple[str, dict[str, Any], int]]]:
    """同上，但把行版本号一起带出来——提交编辑时要拿它和库里的比。

    ``datasets`` 非空时只读这几张表。V8 起关键指标台账也存在同一张
    ``board_dataset_rows`` 里，首屏组装 payload 时必须把范围限死在 V6 的
    12 张底单上——否则台账会跟着被全量读出来，按需拉取就白做了。
    """
    names = [str(name) for name in datasets] if datasets is not None else None
    if names is not None and not names:
        return {}
    sql = "SELECT `dataset`, `row_key`, `payload`, `version` FROM `board_dataset_rows` WHERE `deleted_at` IS NULL"
    params: tuple = ()
    if names is not None:
        sql += " AND `dataset` IN (%s)" % ",".join(["%s"] * len(names))
        params = tuple(names)
    sql += " ORDER BY `dataset`, `row_index`, `id`"
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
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


# ---------- 关键指标台账：每个专项一张真表 ----------
#
# V8 交付时这些台账挤在 board_dataset_rows 的 payload JSON 里，靠 dataset='km_*'
# 区分，按项目代码取数要 JSON_EXTRACT 全表扫。现在每个专项一张表，列有类型、
# project_code 上有索引。表结构由 db/km_schema.py 从 data/km.py 的字段定义生成。

def ensure_km_schema() -> None:
    """可重复执行地建 14 张台账表，并给已存在的表补上后加的列。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            for module in km.MODULES:
                cur.execute(km_schema.create_statement(module))
                table = km_schema.table_name(module)
                cur.execute("SHOW COLUMNS FROM `%s`" % table)
                present = {row["Field"] for row in cur.fetchall()}
                for name, kind in km_schema.expected_columns(module).items():
                    if name not in present:
                        # 字段定义里加了一列、或进度链加了一步，这里自动补齐。
                        cur.execute(
                            "ALTER TABLE `%s` ADD COLUMN `%s` %s NULL" % (table, name, kind)
                        )
            for statement in km_schema.EXTENSION_STATEMENTS:
                cur.execute(statement)
        conn.commit()
    finally:
        conn.close()


def _km_select(module) -> str:
    names = ["row_key", "project_code"] + [n for n, _k, _f in km_schema.field_columns(module)]
    return "SELECT %s FROM `%s`" % (
        ", ".join("`%s`" % n for n in names), km_schema.table_name(module)
    )


def fetch_km_rows(
    datasets: Iterable[str],
    codes: Iterable[str] | None = None,
) -> dict[str, list[tuple[str, dict[str, Any]]]]:
    """按需读取关键指标台账。

    ``codes`` 非空时只读这些项目代码的行——关键指标页一次只看一个项目，
    整表读回来再在 Python 里筛等于白读。
    """
    modules = [km.MODULES_BY_DATASET[name] for name in datasets if name in km.MODULES_BY_DATASET]
    if not modules:
        return {}
    code_list = [str(code) for code in codes] if codes is not None else None
    if code_list is not None and not code_list:
        return {}
    grouped: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            for module in modules:
                sql = _km_select(module) + " WHERE `deleted_at` IS NULL"
                params: tuple = ()
                if code_list is not None:
                    sql += " AND `project_code` IN (%s)" % ",".join(["%s"] * len(code_list))
                    params = tuple(code_list)
                sql += " ORDER BY `id`"
                cur.execute(sql, params)
                rows = [
                    (r["row_key"], km_schema.columns_to_row(module, r)) for r in cur.fetchall()
                ]
                if rows:
                    grouped[module.dataset] = rows
    finally:
        conn.close()
    return grouped


def fetch_km_row(dataset: str, row_key: str) -> dict[str, Any] | None:
    module = km.MODULES_BY_DATASET.get(dataset)
    if module is None:
        return None
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                _km_select(module) + " WHERE `row_key` = %s AND `deleted_at` IS NULL",
                (row_key,),
            )
            record = cur.fetchone()
    finally:
        conn.close()
    return km_schema.columns_to_row(module, record) if record else None


def _lock_km_template_scopes(cur, module, rows: list[dict]) -> None:
    """普通行编辑与清单替换锁同一范围，避免生成期间插入或改动。"""
    if module.key not in ("frm", "dos", "dev", "fda"):
        return
    targets = sorted({(str(row.get("code") or ""), module.key,
                       str(row.get("market") or "") if module.key == "dos" else "")
                      for row in rows if row and row.get("code")})
    for target in targets:
        cur.execute("INSERT IGNORE INTO `board_km_template_scope` "
                    "(`project_code`, `module_key`, `scope_key`) VALUES (%s, %s, %s)", target)
        cur.execute("SELECT `revision` FROM `board_km_template_scope` WHERE "
                    "`project_code` = %s AND `module_key` = %s AND `scope_key` = %s FOR UPDATE", target)
        cur.fetchone()


def save_km_row(
    dataset: str,
    row_key: str,
    payload: dict[str, Any],
    actor: str,
    actor_name: str = "",
) -> dict[str, Any] | None:
    """写入或覆盖一行台账，并在同一事务里留痕。返回改动前的整行。"""
    module = km.MODULES_BY_DATASET.get(dataset)
    if module is None:
        raise ValueError("未知专项台账：" + str(dataset))
    values = km_schema.row_to_columns(module, payload)
    table = km_schema.table_name(module)
    names = list(values)
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            previous_scope = None
            if module.key in ("frm", "dos", "dev", "fda"):
                cur.execute(_km_select(module) + " WHERE `row_key` = %s", (row_key,))
                seen = cur.fetchone()
                previous_scope = km_schema.columns_to_row(module, seen) if seen else None
                _lock_km_template_scopes(cur, module, [previous_scope, payload])
            cur.execute(_km_select(module) + " WHERE `row_key` = %s AND `deleted_at` IS NULL FOR UPDATE", (row_key,))
            current = cur.fetchone()
            if previous_scope is not None and current is None:
                raise RowVersionConflict(dataset, row_key)
            if previous_scope is not None and current is not None and \
                    km_schema.columns_to_row(module, current) != previous_scope:
                raise RowVersionConflict(dataset, row_key)
            before = km_schema.columns_to_row(module, current) if current else None
            if current is None:
                cur.execute(
                    "INSERT INTO `%s` (`row_key`, %s, `updated_by`) VALUES (%s)"
                    % (
                        table,
                        ", ".join("`%s`" % n for n in names),
                        ", ".join(["%s"] * (len(names) + 2)),
                    ),
                    tuple([row_key] + [values[n] for n in names] + [actor]),
                )
            else:
                cur.execute(
                    "UPDATE `%s` SET %s, `updated_by` = %%s WHERE `row_key` = %%s"
                    % (table, ", ".join("`%s` = %%s" % n for n in names)),
                    tuple([values[n] for n in names] + [actor, row_key]),
                )
            # 留痕仍然共用 board_row_history，dataset 记台账名，改动前后可追溯。
            cur.execute(
                "INSERT INTO `board_row_history` "
                "(`dataset`, `row_key`, `patch_before`, `patch_after`, `actor`, `actor_name`) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    dataset,
                    row_key,
                    json.dumps(before, ensure_ascii=False) if before is not None else None,
                    json.dumps(payload, ensure_ascii=False),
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
    return before


def delete_km_row(dataset: str, row_key: str, actor: str, actor_name: str = "") -> bool:
    """软删一行台账并留痕。返回是否真的删掉了一行。

    以前这里是 ``DELETE FROM``，真删。行没了，上面那条 board_row_history 的留痕
    就指向一个不存在的行，误删无从恢复。现在与 board_dataset_rows 同一口径：
    只置 deleted_at，读路径一律带 ``deleted_at IS NULL``。
    """
    module = km.MODULES_BY_DATASET.get(dataset)
    if module is None:
        return False
    table = km_schema.table_name(module)
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if module.key in ("frm", "dos", "dev", "fda"):
                cur.execute(_km_select(module) + " WHERE `row_key` = %s AND `deleted_at` IS NULL", (row_key,))
                seen = cur.fetchone()
                _lock_km_template_scopes(cur, module,
                                         [km_schema.columns_to_row(module, seen)] if seen else [])
            cur.execute(
                _km_select(module) + " WHERE `row_key` = %s AND `deleted_at` IS NULL FOR UPDATE",
                (row_key,),
            )
            current = cur.fetchone()
            if current is None:
                conn.rollback()
                return False
            before = km_schema.columns_to_row(module, current)
            cur.execute(
                "UPDATE `%s` SET `deleted_at` = NOW(), `updated_by` = %%s WHERE `row_key` = %%s"
                % table,
                (actor, row_key),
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
    return True


def km_row_counts(datasets: Iterable[str], codes: Iterable[str] | None = None) -> dict[str, int]:
    """各台账的行数，供关键指标矩阵显示角标而不必把明细全读回来。"""
    modules = [km.MODULES_BY_DATASET[name] for name in datasets if name in km.MODULES_BY_DATASET]
    if not modules:
        return {}
    code_list = [str(code) for code in codes] if codes is not None else None
    if code_list is not None and not code_list:
        return {}
    counts: dict[str, int] = {}
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            for module in modules:
                sql = ("SELECT COUNT(*) AS `n` FROM `%s` WHERE `deleted_at` IS NULL"
                       % km_schema.table_name(module))
                params: tuple = ()
                if code_list is not None:
                    sql += " AND `project_code` IN (%s)" % ",".join(["%s"] * len(code_list))
                    params = tuple(code_list)
                cur.execute(sql, params)
                counts[module.dataset] = int(cur.fetchone()["n"])
    finally:
        conn.close()
    return counts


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
    financial = any(c["dataset"] in ("projects", "monthly") and c.get("patch") for c in changes)
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if financial or any(c["dataset"]=="goals" for c in changes):
                _lock_finance(cur)
            if any(item["dataset"] == "it_projects" for item in changes):
                _lock_it_projects(cur)
            if any(item["dataset"] == "engineering_worklist" for item in changes):
                _lock_engineering_worklist(cur)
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
                if dataset=="goals" and "year" in before and (
                        not expected or change.get("year")!=before["year"] or "year" in patch):
                    raise RowVersionConflict(dataset,row_key)
                if dataset=="projects" and {"yrB","yrBelong","yrS"}.intersection(patch):
                    from db import years,rd
                    if years.active(cur):
                        if not expected or not change.get("year"):
                            raise RowVersionConflict(dataset,row_key)
                        _check_finance_rows(cur,dataset,[(row_key,patch)])
                        rd.financial_patch(cur,change["year"],row_key,patch,change.get("financeVersion"),actor)
                        patch={k:v for k,v in patch.items() if k not in {"yrB","yrBelong","yrS"}}
                        if not patch:
                            continue
                after = {**before, **patch}
                if {"status", "fin"}.intersection(patch):
                    require_goal_completion(dataset, after)
                if dataset in ("projects", "monthly"):
                    _check_finance_rows(cur, dataset, [(row_key, after if dataset == "monthly" else patch)])
                if dataset == "projects":
                    after = projects_data.with_team(after)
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
            if financial:
                _refresh_finance_cur(cur, actor)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def merge_payload_fields(dataset: str, updates: dict[str, dict[str, Any]], actor: str) -> int:
    """把算出来的字段合并进指定行，不比版本号、不写行历史。

    给服务端自己的重算用（月度投入 → 项目支出）。不比版本号是因为这不是"某个人
    提交的一份表单"，没有"中途被别人改过"这回事：它每次都从当前底单重新算。
    不写 board_row_history 是怕把人工改动的痕迹淹掉——一次导入会刷几十行。
    """
    if not updates:
        return 0
    conn = get_conn()
    written = 0
    try:
        with conn.cursor() as cur:
            if dataset in ("projects", "monthly", "meta"):
                _lock_finance(cur)
            for row_key, patch in updates.items():
                if not patch:
                    continue
                cur.execute(
                    "SELECT `payload` FROM `board_dataset_rows` "
                    "WHERE `dataset` = %s AND `row_key` = %s AND `deleted_at` IS NULL FOR UPDATE",
                    (dataset, row_key),
                )
                found = cur.fetchone()
                if not found:
                    continue
                before = found["payload"]
                if isinstance(before, (str, bytes, bytearray)):
                    before = json.loads(before)
                after = {**before, **patch}
                if after == before:
                    continue
                cur.execute(
                    "UPDATE `board_dataset_rows` SET `payload` = %s, `updated_by` = %s, "
                    "`version` = `version` + 1 WHERE `dataset` = %s AND `row_key` = %s",
                    (json.dumps(after, ensure_ascii=False), actor, dataset, row_key),
                )
                # 这一行的历史覆盖层会盖在读取结果上面，重算完就得清掉，否则页面看到的还是旧值。
                cur.execute(
                    "DELETE FROM `board_row_edits` WHERE `dataset` = %s AND `row_key` = %s",
                    (dataset, row_key),
                )
                written += 1
            if dataset in ("projects", "monthly"):
                _refresh_finance_cur(cur, actor)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return written


def append_dataset_row(dataset: str, row_key: str, payload: dict[str, Any], actor: str) -> None:
    """在底单末尾追加一行（V6 的新增问题、批示转问题会走这里）。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if dataset in ("projects", "monthly"):
                _lock_finance(cur)
                _check_finance_rows(cur, dataset, [(row_key, payload)])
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
            if dataset in ("projects", "monthly"):
                _refresh_finance_cur(cur, actor)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def create_dataset_row(dataset: str, row_key: str, payload: dict[str, Any],
                       actor: str, actor_name: str = "", year: int | None = None) -> str:
    """新建一行底单。主键已被占用就抛 :class:`DuplicateRowKey`，曾被软删过就复活。

    复活这条路径不是锦上添花：唯一键是 ``(dataset, row_key)``，**不看 deleted_at**。
    删掉 P1 之后再建一个 P1，直接 INSERT 会撞唯一键，而调用方只能兜成「新增失败，
    请稍后重试」——重试多少次都一样，这个项目代码就此永久不可用。
    """
    conn = get_conn()
    body = json.dumps(payload, ensure_ascii=False)
    try:
        with conn.cursor() as cur:
            if dataset in ("projects", "monthly"):
                _lock_finance(cur)
                _check_finance_rows(cur, dataset, [(row_key, payload)])
                if dataset=="projects" and {"yrB","yrBelong","yrS"}.intersection(payload):
                    from db import years,rd
                    if years.active(cur):
                        rd.financial_patch(cur,year,row_key,payload,0,actor)
                        payload={k:v for k,v in payload.items() if k not in {"yrB","yrBelong","yrS"}}
                        body=json.dumps(payload,ensure_ascii=False)
            if dataset == "it_projects":
                _lock_it_projects(cur)
            if dataset == "engineering_worklist":
                _lock_engineering_worklist(cur)
            if dataset=="goals":
                from db import years
                _lock_finance(cur)
                if years.active(cur):
                    years.check_year(payload.get("year"))
                    row_key=years.goal_key(cur,payload)
            # 唯一索引上的 FOR UPDATE：命中就锁住那一行，没命中则锁住间隙，
            # 并发建同一个代码的第二个请求会等在这里，而不是双双通过检查。
            cur.execute(
                "SELECT `id`, `deleted_at` FROM `board_dataset_rows` "
                "WHERE `dataset` = %s AND `row_key` = %s FOR UPDATE",
                (dataset, row_key),
            )
            found = cur.fetchone()
            if found and found["deleted_at"] is None:
                raise DuplicateRowKey(dataset, row_key)
            if found:
                cur.execute(
                    "UPDATE `board_dataset_rows` SET `payload` = %s, `deleted_at` = NULL, "
                    "`updated_by` = %s, `version` = `version` + 1 WHERE `id` = %s",
                    (body, actor, found["id"]),
                )
                # 复活的行可能还带着它被删之前的编辑覆盖层，留着会盖在新内容上。
                cur.execute(
                    "DELETE FROM `board_row_edits` WHERE `dataset` = %s AND `row_key` = %s",
                    (dataset, row_key),
                )
            else:
                cur.execute(
                    "SELECT COALESCE(MAX(`row_index`), -1) + 1 AS `next_index` "
                    "FROM `board_dataset_rows` WHERE `dataset` = %s",
                    (dataset,),
                )
                cur.execute(
                    "INSERT INTO `board_dataset_rows` "
                    "(`dataset`, `row_key`, `row_index`, `payload`, `updated_by`) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (dataset, row_key, int(cur.fetchone()["next_index"]), body, actor),
                )
            cur.execute(
                "INSERT INTO `board_row_history` "
                "(`dataset`, `row_key`, `patch_before`, `patch_after`, `actor`, `actor_name`) "
                "VALUES (%s, %s, NULL, %s, %s, %s)",
                (dataset, row_key, body, actor, actor_name),
            )
            if dataset in ("projects", "monthly"):
                _refresh_finance_cur(cur, actor)
        conn.commit()
    except pymysql.err.IntegrityError as exc:
        # 间隙锁没拦住的那一瞬（不同隔离级别、或者已有行刚被提交）仍可能撞唯一键。
        conn.rollback()
        raise DuplicateRowKey(dataset, row_key) from exc
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return row_key


# ---------- 删除一个项目：主数据行 + 它名下的关联底单 ----------

def _collect_project_rows(cur, codes: set[str], code: str, lock: bool) -> dict[str, list[tuple]]:
    """这次删除会碰到的底单行，形如 ``{dataset: [(id, row_key), ...]}``。

    ``projects`` 只认 ``row_key == code`` 精确匹配：``codes`` 里的子代码可能是别的
    在管项目（MT002-2/3 与 MT002-3 并存），认领它等于顺手删掉另一个项目。
    其余底单按 ``payload.code`` 归属判定。
    """
    names = ("projects",) + projects_data.CASCADE_DATASETS
    sql = (
        "SELECT `id`, `dataset`, `row_key`, `payload` FROM `board_dataset_rows` "
        "WHERE `deleted_at` IS NULL AND `dataset` IN (%s)" % ",".join(["%s"] * len(names))
    )
    if lock:
        # 锁住这几张表的全部活行：级联要跨 6 张表，中途被人改一行就会出现
        # 「项目删了、它的目标还在」的半截状态。操作很短，锁住是划算的。
        sql += " FOR UPDATE"
    cur.execute(sql, names)
    found: dict[str, list[tuple]] = {}
    for record in cur.fetchall():
        dataset = record["dataset"]
        if dataset == "projects":
            if record["row_key"] != code:
                continue
        else:
            payload = record["payload"]
            if isinstance(payload, (str, bytes, bytearray)):
                payload = json.loads(payload)
            if str((payload or {}).get("code") or "").strip() not in codes:
                continue
        found.setdefault(dataset, []).append((record["id"], record["row_key"]))
    return found


def _collect_km_rows(cur, codes: set[str], lock: bool) -> dict[str, list[str]]:
    """台账里挂在这些代码下的行，形如 ``{dataset: [row_key, ...]}``。"""
    if not codes:
        return {}
    ordered = sorted(codes)
    placeholders = ",".join(["%s"] * len(ordered))
    found: dict[str, list[str]] = {}
    for module in km.MODULES:
        sql = (
            "SELECT `row_key` FROM `%s` WHERE `deleted_at` IS NULL AND `project_code` IN (%s)"
            % (km_schema.table_name(module), placeholders)
        )
        if lock:
            sql += " FOR UPDATE"
        cur.execute(sql, tuple(ordered))
        keys = [record["row_key"] for record in cur.fetchall()]
        if keys:
            found[module.dataset] = keys
    return found


def _count_kept_rows(cur, codes: set[str]) -> dict[str, int]:
    """财务底单里会留下的孤儿行数。不删它们，但要让人在确认框里看见。"""
    if not codes:
        return {}
    cur.execute(
        "SELECT `dataset`, `payload` FROM `board_dataset_rows` "
        "WHERE `deleted_at` IS NULL AND `dataset` IN (%s)"
        % ",".join(["%s"] * len(projects_data.KEEP_DATASETS)),
        projects_data.KEEP_DATASETS,
    )
    counts: dict[str, int] = {}
    for record in cur.fetchall():
        payload = record["payload"]
        if isinstance(payload, (str, bytes, bytearray)):
            payload = json.loads(payload)
        if str((payload or {}).get("code") or "").strip() in codes:
            counts[record["dataset"]] = counts.get(record["dataset"], 0) + 1
    return counts


def project_impact(code: str, codes: set[str]) -> dict[str, Any]:
    """删除预演：只读，返回会删哪些、会留哪些。确认框靠它给出具体数字。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            rows = _collect_project_rows(cur, codes, code, lock=False)
            km_rows = _collect_km_rows(cur, codes, lock=False)
            kept = _count_kept_rows(cur, codes)
    finally:
        conn.close()
    return {
        "code": code,
        "codes": sorted(codes),
        "exists": bool(rows.get("projects")),
        "delete": {name: len(items) for name, items in rows.items() if name != "projects"},
        "km": {name: len(keys) for name, keys in km_rows.items()},
        "keep": kept,
    }


def delete_project_cascade(code: str, codes: set[str], actor: str,
                           actor_name: str = "") -> dict[str, Any]:
    """软删项目主数据行及其名下的关联底单与台账，单事务。

    财务底单（cost / monthly）不动：它们是财务的账，看板不替财务销账。
    board_row_history 不动，每一行删除都往里补一条 patch_before，误删要靠它捞。
    """
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            _lock_finance(cur)
            state = _finance_data(cur)
            codes = projects_data.related_codes(code, state["projects"])
            rows = _collect_project_rows(cur, codes, code, lock=True)
            if not rows.get("projects"):
                conn.rollback()
                raise ValueError("项目 %s 不存在或已被删除。" % code)
            km_rows = _collect_km_rows(cur, codes, lock=True)
            kept = _count_kept_rows(cur, codes)

            history: list[tuple] = []
            for dataset, items in rows.items():
                ids = [row_id for row_id, _key in items]
                cur.execute(
                    "SELECT `id`, `payload` FROM `board_dataset_rows` WHERE `id` IN (%s)"
                    % ",".join(["%s"] * len(ids)),
                    tuple(ids),
                )
                before = {record["id"]: record["payload"] for record in cur.fetchall()}
                cur.execute(
                    "UPDATE `board_dataset_rows` SET `deleted_at` = NOW(), `updated_by` = %s, "
                    "`version` = `version` + 1 WHERE `id` IN (%s)"
                    % ("%s", ",".join(["%s"] * len(ids))),
                    tuple([actor] + ids),
                )
                cur.execute(
                    "DELETE FROM `board_row_edits` WHERE `dataset` = %s AND `row_key` IN (%s)"
                    % ("%s", ",".join(["%s"] * len(items))),
                    tuple([dataset] + [key for _id, key in items]),
                )
                for row_id, row_key in items:
                    payload = before.get(row_id)
                    if not isinstance(payload, str):
                        payload = json.dumps(payload, ensure_ascii=False)
                    history.append((dataset, row_key, payload, actor, actor_name))

            for dataset, keys in km_rows.items():
                module = km.MODULES_BY_DATASET[dataset]
                table = km_schema.table_name(module)
                cur.execute(
                    _km_select(module) + " WHERE `row_key` IN (%s)"
                    % ",".join(["%s"] * len(keys)),
                    tuple(keys),
                )
                for record in cur.fetchall():
                    history.append((
                        dataset, record["row_key"],
                        json.dumps(km_schema.columns_to_row(module, record), ensure_ascii=False),
                        actor, actor_name,
                    ))
                cur.execute(
                    "UPDATE `%s` SET `deleted_at` = NOW(), `updated_by` = %%s "
                    "WHERE `row_key` IN (%s)" % (table, ",".join(["%s"] * len(keys))),
                    tuple([actor] + keys),
                )

            if history:
                cur.executemany(
                    "INSERT INTO `board_row_history` "
                    "(`dataset`, `row_key`, `patch_before`, `patch_after`, `actor`, `actor_name`) "
                    "VALUES (%s, %s, %s, NULL, %s, %s)",
                    history,
                )
            _refresh_finance_cur(cur, actor)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {
        "code": code,
        "codes": sorted(codes),
        "delete": {name: len(items) for name, items in rows.items() if name != "projects"},
        "km": {name: len(keys) for name, keys in km_rows.items()},
        "keep": kept,
    }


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


def fetch_action_log(
    user_id: str,
    limit: int = 800,
    actor_names: list[str] | None = None,
    everyone: bool = False,
) -> list[dict[str, Any]]:
    """按可见范围读操作日志，顺序与 V6 一致（旧在前）。

    - ``everyone``：有「查看全部项目」的人看全所；
    - ``actor_names``：科室主任看本科室的人（按 actor_name 匹配，日志里存的就是姓名），
      再并上自己——名册里查不到自己时不至于连自己的记录都看不见；
    - 两者都不给：只看自己，也就是原来的行为。

    误导入这类事故要靠日志倒查是谁在什么时候动了哪张底单，只能看自己等于查不了。
    """
    where = "`user_id` = %s"
    params: list[Any] = [user_id]
    if everyone:
        where = "1 = 1"
        params = []
    elif actor_names:
        names = [str(n) for n in actor_names if n]
        if names:
            where = "(`actor_name` IN (%s) OR `user_id` = %%s)" % ",".join(["%s"] * len(names))
            params = names + [user_id]
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `acted_at`, `actor_name`, `action`, `detail`, `page`, `ip` "
                "FROM `board_action_log` "
                "WHERE " + where + " ORDER BY `id` DESC LIMIT %s",
                tuple(params + [int(limit)]),
            )
            records = cur.fetchall()
    finally:
        conn.close()
    return [
        {"t": row["acted_at"] or "", "who": row["actor_name"] or "", "act": row["action"],
         "det": row["detail"] or "", "pg": row["page"] or "", "ip": row["ip"] or ""}
        for row in reversed(records)
    ]


def _action_log_time_sql() -> str:
    """旧时间是本地文本；先检查整日合法性，再转换，避免坏历史值使整次查询失败。"""
    raw = "REPLACE(TRIM(COALESCE(`acted_at`, '')), '-', '/')"
    day_text = f"SUBSTRING_INDEX({raw}, ' ', 1)"
    month_text = f"SUBSTRING_INDEX({day_text}, '/', 2)"
    day_number = f"CAST(SUBSTRING_INDEX({day_text}, '/', -1) AS UNSIGNED)"
    clock = f"SUBSTRING_INDEX({raw}, ' ', -1)"
    pattern = (r"^[1-9][0-9]{3}/(0?[1-9]|1[0-2])/(0?[1-9]|[12][0-9]|3[01])"
               r"( ([01]?[0-9]|2[0-3]):[0-5][0-9](:[0-5][0-9])?)?$")
    # 外层 CASE 保证月日均为数字且月份合法；内层只把有效日期交给 STR_TO_DATE。
    return (
        f"CASE WHEN {raw} REGEXP '{pattern}' THEN CASE WHEN {day_number} <= "
        f"DAY(LAST_DAY(STR_TO_DATE(CONCAT({month_text}, '/1'), '%%Y/%%m/%%d'))) "
        f"THEN STR_TO_DATE(CONCAT({day_text}, ' ', CASE "
        f"WHEN LOCATE(' ', {raw}) = 0 THEN '00:00:00' "
        f"WHEN LENGTH({clock}) - LENGTH(REPLACE({clock}, ':', '')) = 1 "
        f"THEN CONCAT({clock}, ':00') ELSE {clock} END), '%%Y/%%m/%%d %%H:%%i:%%s') "
        "END END"
    )


def query_action_log(
    user_id: str,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    actor: str = "",
    page: int = 1,
    sort: str = "id",
    direction: str = "desc",
    actor_names: list[str] | None = None,
    everyone: bool = False,
) -> dict[str, Any]:
    """权限范围内的全历史检索；与首屏 800 条缓存和日志写回相互独立。"""
    columns = {"id": "id", "t": "log_time", "who": "actor_name", "ip": "ip",
               "pg": "page", "act": "action", "det": "detail"}
    if sort not in columns or direction not in {"asc", "desc"}:
        raise ValueError("无效的日志排序")
    conditions = ["`user_id` = %s"]
    params: list[Any] = [user_id]
    if everyone:
        conditions, params = ["1 = 1"], []
    elif actor_names:
        names = [str(n) for n in actor_names if n]
        if names:
            conditions = ["(`actor_name` IN (%s) OR `user_id` = %%s)" % ",".join(["%s"] * len(names))]
            params = names + [user_id]
    source = "`board_action_log`"
    if start_date or end_date or sort == "t":
        source = ("(SELECT `board_action_log`.*, " + _action_log_time_sql() +
                  " AS `log_time` FROM `board_action_log`) AS `logs`")
    if start_date:
        conditions.append("DATE(`log_time`) >= %s")
        params.append(start_date)
    if end_date:
        conditions.append("DATE(`log_time`) <= %s")
        params.append(end_date)
    actor = actor.strip()
    if actor:
        conditions.append("LOCATE(%s, COALESCE(`actor_name`, '')) > 0")
        params.append(actor)
    where = " AND ".join(conditions)
    order = f"`{columns[sort]}` {direction.upper()}"
    if sort == "t":
        order = "`log_time` IS NULL, " + order
    if sort != "id":
        order += ", `id` DESC"
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS total FROM " + source + " WHERE " + where, tuple(params))
            total = int(cur.fetchone()["total"])
            page = min(page, max(1, (total + 19) // 20))
            cur.execute(
                "SELECT `acted_at`, `actor_name`, `action`, `detail`, `page`, `ip` FROM " + source +
                " WHERE " + where + " ORDER BY " + order + " LIMIT %s OFFSET %s",
                tuple(params + [20, (page - 1) * 20]),
            )
            records = cur.fetchall()
    finally:
        conn.close()
    return {"items": [
        {"t": row["acted_at"] or "", "who": row["actor_name"] or "", "act": row["action"],
         "det": row["detail"] or "", "pg": row["page"] or "", "ip": row["ip"] or ""}
        for row in records
    ], "total": total, "page": page, "pageSize": 20}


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
            str(entry.get("pg") or "")[:32] or None,
            str(entry.get("ip") or "")[:45] or None,
        )
        for entry in entries
    ]
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO `board_action_log` "
                "(`user_id`, `actor_name`, `acted_at`, `action`, `detail`, `page`, `ip`) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                rows,
            )
        conn.commit()
    finally:
        conn.close()
    return len(rows)


def start_ai_call(
    kind: str,
    *,
    user_id: str,
    actor_name: str = "",
    page: str | None = None,
    as_of: str | None = None,
    model: str = "",
    system_prompt: str = "",
    user_prompt: str = "",
    context_chars: int = 0,
) -> int:
    """模型调用开始前先落一行（``finished=0``），答完由 ``finish_ai_call`` 回填。

    **为什么不等奖完再一次性写入**：对话是流式的，代码跑在 SSE 生成器里；客户端
    半路关掉页面时 Starlette 把生成器直接丢掉、不会 ``close()``，生成器里的
    ``finally`` 根本不执行（实测，长短回答都一样）。事后补记没有机会跑，那次调用
    就彻底不留痕了。所以行先写下来，断线的停在 ``finished=0`` 上，至少看得出
    「这次调用发生过、没答完」。

    ``system_prompt`` / ``user_prompt`` 就是这次送给模型的两条消息，都存全文——
    对话那条含 60KB 看板上下文。面板分析没有 system 消息，那一列留空。
    """
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO `board_ai_call_log` "
                "(`kind`, `user_id`, `actor_name`, `page`, `as_of`, `model`, "
                "`system_prompt`, `user_prompt`, `context_chars`) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    kind[:16],
                    user_id[:64],
                    (actor_name or "")[:64],
                    (page or "")[:32] or None,
                    (as_of or "")[:16] or None,
                    (model or "")[:64] or None,
                    system_prompt or None,
                    user_prompt,
                    max(0, int(context_chars)),
                ),
            )
            call_id = int(cur.lastrowid)
        conn.commit()
    finally:
        conn.close()
    return call_id


def finish_ai_call(
    call_id: int,
    *,
    ok: bool,
    error_type: str = "",
    duration_ms: int = 0,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    answer: str = "",
) -> None:
    """回填收尾字段并置 ``finished=1``。断线的调用永远走不到这里，停在 0 上。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE `board_ai_call_log` SET "
                "`finished` = 1, `ok` = %s, `error_type` = %s, `duration_ms` = %s, "
                "`prompt_tokens` = %s, `completion_tokens` = %s, `answer` = %s "
                "WHERE `id` = %s",
                (
                    1 if ok else 0,
                    (error_type or "")[:32] or None,
                    max(0, int(duration_ms)),
                    prompt_tokens,
                    completion_tokens,
                    answer,
                    int(call_id),
                ),
            )
        conn.commit()
    finally:
        conn.close()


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


def _file_visibility(owner: str | None, it_access: bool, engineering_access: bool = False) -> tuple[str, list]:
    ordinary = "(`dataset` IS NULL OR `dataset` NOT IN ('it_projects','engineering_worklist'))"
    params = []
    if owner:
        ordinary += " AND `created_by` = %s"
        params.append(owner)
    special = []
    if it_access:
        special.append("`dataset` = 'it_projects'")
    if engineering_access:
        special.append("`dataset` = 'engineering_worklist'")
    return "(" + " OR ".join(special + ["(" + ordinary + ")"]) + ")", params


def list_files(limit: int = 100, owner: str | None = None, *,
               it_access: bool = False, engineering_access: bool = False) -> list[dict[str, Any]]:
    """只返回元数据，不带文件内容。``owner`` 非空时只列该人自己的留档。"""
    columns = (
        "SELECT `id`, `kind`, `dataset`, `filename`, `row_count`, `created_by_name`, "
        "`created_at`, LENGTH(`content_xlsx`) AS `xlsx_bytes` FROM `board_files`"
    )
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            where, params = _file_visibility(owner, it_access, engineering_access)
            cur.execute(f"{columns} WHERE {where} ORDER BY `id` DESC LIMIT %s", (*params, int(limit)))
            return list(cur.fetchall())
    finally:
        conn.close()


def fetch_file(file_id: int, owner: str | None = None, *,
               it_access: bool = False, engineering_access: bool = False) -> dict[str, Any] | None:
    """``owner`` 非空时，别人创建的留档一律当作不存在。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            where, params = _file_visibility(owner, it_access, engineering_access)
            cur.execute(
                "SELECT `id`, `kind`, `dataset`, `filename`, `content_text`, `content_xlsx`, `content_hash` "
                f"FROM `board_files` WHERE `id` = %s AND ({where})", (int(file_id), *params))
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


# ---------- 一次性年度财务覆盖及同批整体恢复 ----------

def _finance_json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _finance_snapshot(cur) -> dict:
    cur.execute("SELECT `id`, `dataset`, `row_key`, `row_index`, `payload`, `version`, "
                "`deleted_at`, `updated_by`, `updated_at` FROM `board_dataset_rows` "
                "WHERE `dataset` IN ('projects','monthly','meta') ORDER BY `id` FOR UPDATE")
    rows = cur.fetchall()
    for row in rows:
        row["payload"] = _decode(row["payload"])
    cur.execute("SELECT `dataset`, `row_key`, `patch`, `edited_by`, `edited_by_name`, `edited_at` "
                "FROM `board_row_edits` WHERE `dataset` IN ('projects','monthly','meta') "
                "ORDER BY `dataset`, `row_key` FOR UPDATE")
    overlays = cur.fetchall()
    for row in overlays:
        row["patch"] = _decode(row["patch"])
    return json.loads(_finance_json({"rows": rows, "overlays": overlays}))


def _finance_fingerprint(snapshot: dict) -> str:
    return hashlib.sha256(_finance_json(snapshot).encode("utf-8")).hexdigest()


def _finance_file(cur, kind: str, filename: str, text: str, actor: str, *,
                  content_xlsx: bytes | None = None, row_count: int = 0,
                  content_hash: str | None = None) -> int:
    cur.execute(
        "INSERT INTO `board_files` (`kind`,`dataset`,`filename`,`content_text`,`content_xlsx`,"
        "`row_count`,`content_hash`,`created_by`,`created_by_name`) VALUES (%s,'meta',%s,%s,%s,%s,%s,%s,%s)",
        (kind, filename, text, content_xlsx, row_count, content_hash, actor, actor))
    return int(cur.lastrowid)


def _finance_history(cur, dataset: str, key: str, before, after, actor: str) -> None:
    cur.execute("INSERT INTO `board_row_history` "
                "(`dataset`,`row_key`,`patch_before`,`patch_after`,`actor`,`actor_name`) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (dataset, key, None if before is None else _finance_json(before),
                 None if after is None else _finance_json(after), actor, actor))


def _finance_log(cur, action: str, detail: str, actor: str) -> None:
    when = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("INSERT INTO `board_action_log` "
                "(`user_id`,`actor_name`,`acted_at`,`action`,`detail`,`page`) VALUES (%s,%s,%s,%s,%s,'data')",
                (actor, actor, when, action, detail))


def _clear_finance_monthly(cur, before: dict, actor: str) -> None:
    overlays = {(r["dataset"], r["row_key"]): r["patch"] for r in before["overlays"]}
    for row in before["rows"]:
        if row["dataset"] == "monthly" and row["deleted_at"] is None:
            payload = {**row["payload"], **overlays.get(("monthly", row["row_key"]), {})}
            _finance_history(cur, "monthly", row["row_key"], payload, None, actor)
    cur.execute("UPDATE `board_dataset_rows` SET `deleted_at`=NOW(), `updated_by`=%s, "
                "`version`=`version`+1 WHERE `dataset`='monthly' AND `deleted_at` IS NULL", (actor,))
    cur.execute("DELETE FROM `board_row_edits` WHERE `dataset`='monthly'")


def refresh_annual_finance(source: dict, *, source_bytes: bytes | None = None,
                           expected_fingerprint: str | None = None, apply: bool = False,
                           actor: str = "annual-finance") -> dict:
    from data.annual_finance import prepare
    from uuid import uuid4

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            _lock_finance(cur)
            before = _finance_snapshot(cur)
            state = _finance_data(cur)
            meta = state["meta"].get("meta")
            if meta is None:
                raise FinanceInputError("缺少全所meta数据，不能覆盖年度财务。")
            existing = meta.get("financeBaseline")
            if existing:
                if (existing.get("sourceHash"), existing.get("asOf")) == (source["sourceHash"], source["asOf"]):
                    return {"state": "already_applied", "snapshotId": existing.get("snapshotId"),
                            "batchId": existing.get("batchId")}
                raise FinanceInputError("已存在其他已确认财务基数，不能再次清空月度数据。")
            if meta.get("rdFirstYear"):
                raise FinanceInputError("已启用年度管理，禁止旧财务整批覆盖。")
            fingerprint = _finance_fingerprint(before)
            if expected_fingerprint is not None and expected_fingerprint != fingerprint:
                raise FinanceInputError("预检后数据已发生变化，请重新预检。")
            for row in state["monthly"].values():
                ym = str(row.get("ym") or "")[:7]
                if not source["asOf"][:4] + "-01" <= ym <= source["asOf"]:
                    raise FinanceInputError("月度数据范围已变化，%s不在本次基数覆盖范围内。" % row.get("ym"))
            projects = list(state["projects"].values())
            plan = prepare(projects, source)
            result = {"state": "preview", "fingerprint": fingerprint, "plan": plan,
                      "beforeProjects": state["projects"], "monthlyCount": len(state["monthly"])}
            if not apply:
                return result
            if expected_fingerprint is None:
                raise FinanceInputError("实际覆盖必须先预检并提供数据指纹。")
            if source_bytes is None or hashlib.sha256(source_bytes).hexdigest() != source["sourceHash"]:
                raise FinanceInputError("源文件内容校验失败，已取消覆盖。")

            batch = uuid4().hex
            bundle = {"kind": "annual-finance-v1", "batchId": batch, "before": before, "source": source,
                      "mapping": [{"row": row["row"], "code": row["code"],
                                   "project": spend.owner_of(row["code"], set(state["projects"]))}
                                  for row in source["rows"]]}
            snapshot_id = _finance_file(cur, "snapshot", "年度财务覆盖前快照_" + batch + ".json", "", actor,
                                        row_count=len(before["rows"]))
            source_id = _finance_file(cur, "import", source["filename"], _finance_json(source), actor,
                                      content_xlsx=source_bytes, row_count=len(source["rows"]),
                                      content_hash=source["sourceHash"])
            details = []
            for key, patch in plan["updates"].items():
                old = state["projects"][key]
                fresh = {**old, **patch}
                if _write_finance_payload(cur, "projects", key, fresh, actor):
                    _finance_history(cur, "projects", key, old, fresh, actor)
                details.append("%s：年度预算%s→%s，年度支出%s→%s，累计支出%s→%s" %
                               (key, old.get("yrB"), patch["yrB"], old.get("yrS"), patch["yrS"],
                                old.get("totS"), patch["totS"]))
            baseline = {**plan["baseline"], "batchId": batch, "snapshotId": snapshot_id}
            fresh_meta = {**meta, **plan["meta"], "financeBaseline": baseline}
            _write_finance_payload(cur, "meta", "meta", fresh_meta, actor)
            _finance_history(cur, "meta", "meta", meta, fresh_meta, actor)
            _clear_finance_monthly(cur, before, actor)
            bundle["afterFingerprint"] = _finance_fingerprint(_finance_snapshot(cur))
            text = _finance_json(bundle)
            cur.execute("UPDATE `board_files` SET `content_text`=%s,`content_hash`=%s WHERE `id`=%s",
                        (text, hashlib.sha256(text.encode("utf-8")).hexdigest(), snapshot_id))
            detail = "批次%s；来源%s/%s；源SHA256 %s；快照#%s；清空月度%s行；%s；月度主键：%s" % (
                batch, source["filename"], source["sheet"], source["sourceHash"], snapshot_id,
                len(state["monthly"]), "；".join(details), "、".join(state["monthly"]))
            _finance_log(cur, "年度财务覆盖", detail, actor)
            result.update(state="applied", snapshotId=snapshot_id, sourceFileId=source_id, batchId=batch,
                          fingerprint=bundle["afterFingerprint"])
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _restore_finance_row(cur, old: dict, current: dict, actor: str) -> None:
    restored = old["payload"]
    if all(old[key] == current[key] for key in ("payload", "row_index", "deleted_at")):
        return
    cur.execute("UPDATE `board_dataset_rows` SET `payload`=%s, `row_index`=%s, `deleted_at`=%s, "
                "`updated_by`=%s, `version`=`version`+1 WHERE `id`=%s",
                (_finance_json(restored), old["row_index"], old["deleted_at"], actor, old["id"]))
    _finance_history(cur, old["dataset"], old["row_key"],
                     None if current["deleted_at"] else current["payload"],
                     None if old["deleted_at"] else restored, actor)


def restore_annual_finance(snapshot_id: int, *, expected_fingerprint: str | None = None,
                           apply: bool = False, actor: str = "annual-finance") -> dict:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            _lock_finance(cur)
            cur.execute("SELECT `kind`,`content_text`,`content_hash` FROM `board_files` WHERE `id`=%s",
                        (snapshot_id,))
            archive = cur.fetchone()
            if (not archive or archive["kind"] != "snapshot" or
                    hashlib.sha256((archive["content_text"] or "").encode("utf-8")).hexdigest() != archive["content_hash"]):
                raise FinanceInputError("年度财务快照不存在或内容校验失败。")
            bundle = _decode(archive["content_text"])
            if bundle.get("kind") != "annual-finance-v1":
                raise FinanceInputError("这不是年度财务整体快照，不能用于本次恢复。")
            from db import years
            if years.active(cur):
                raise FinanceInputError("已启用年度管理，禁止旧财务整批恢复。")
            current = _finance_snapshot(cur)
            fingerprint = _finance_fingerprint(current)
            if (fingerprint != bundle["afterFingerprint"] or
                    expected_fingerprint is not None and fingerprint != expected_fingerprint):
                raise FinanceInputError("覆盖后数据已有变化，不能直接回退并覆盖后续业务数据。")
            before = bundle["before"]
            result = {"state": "restore_preview", "snapshotId": snapshot_id, "fingerprint": fingerprint,
                      "monthlyCount": sum(r["dataset"] == "monthly" and r["deleted_at"] is None
                                          for r in before["rows"])}
            if not apply:
                return result
            if expected_fingerprint is None:
                raise FinanceInputError("实际恢复必须先预检并提供数据指纹。")
            current_rows = {r["id"]: r for r in current["rows"]}
            for old in before["rows"]:
                _restore_finance_row(cur, old, current_rows[old["id"]], actor)
            cur.execute("DELETE FROM `board_row_edits` WHERE `dataset` IN ('projects','monthly','meta')")
            for row in before["overlays"]:
                cur.execute("INSERT INTO `board_row_edits` "
                            "(`dataset`,`row_key`,`patch`,`edited_by`,`edited_by_name`,`edited_at`) "
                            "VALUES (%s,%s,%s,%s,%s,%s)",
                            (row["dataset"], row["row_key"], _finance_json(row["patch"]),
                             row["edited_by"], row["edited_by_name"], row["edited_at"]))
            _finance_log(cur, "年度财务恢复", "恢复批次%s，快照#%s，恢复月度%s行；项目及meta原值、编辑覆盖层整体恢复。" %
                         (bundle["batchId"], snapshot_id, result["monthlyCount"]), actor)
            result["state"] = "restored"
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
