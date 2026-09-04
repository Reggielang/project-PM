# -*- coding: utf-8 -*-
"""公司数据库访问（MySQL）：连接、建表迁移与通用 upsert
未配置 MYSQL 时（config.mysql_configured()=False）所有函数给出明确报错提示，不影响 dump 模式
"""
from pathlib import Path

import pandas as pd

from config import MYSQL, mysql_configured
from db.columns import DB_COLUMN_MAP

SCHEMA_SQL = Path(__file__).parent.parent / "schema.sql"


def _migrate_column_names(cur):
    """Rename legacy Chinese columns in-place without losing table data."""
    migrated = 0
    for table, mapping in DB_COLUMN_MAP.items():
        cur.execute(f"SHOW COLUMNS FROM `{table}`")
        existing = {row["Field"] for row in cur.fetchall()}
        for old_name, new_name in mapping.items():
            if old_name == new_name or old_name not in existing:
                continue
            if new_name in existing:
                raise RuntimeError(
                    f"Cannot migrate {table}.{old_name}: {new_name} already exists"
                )
            cur.execute(
                f"ALTER TABLE `{table}` RENAME COLUMN `{old_name}` TO `{new_name}`"
            )
            existing.remove(old_name)
            existing.add(new_name)
            migrated += 1
    return migrated


def _ensure_ai_report_columns(cur):
    """补齐 AI 审计表的新增字段，且不改写任何历史报告数据。"""
    cur.execute("SHOW COLUMNS FROM `ai_report_runs`")
    existing = {row["Field"] for row in cur.fetchall()}
    migrated = 0
    if "report_markdown" not in existing:
        # CREATE TABLE IF NOT EXISTS 不会为已存在的表增加列，因此显式做可重复执行的加列迁移。
        cur.execute(
            "ALTER TABLE `ai_report_runs` "
            "ADD COLUMN `report_markdown` LONGTEXT NULL AFTER `report_json`"
        )
        migrated += 1
    return migrated


def _ensure_dashboard_columns(cur):
    """Add stage-domain fields without rewriting existing derived metrics."""
    required = {
        "kpi_overview": {
            "formulation_project_count": "INT NULL AFTER `stage_completion_rate`",
            "formulation_completed_project_count": "INT NULL AFTER `formulation_project_count`",
        },
        "v4_cost": {
            "stage_domain": "VARCHAR(30) NULL AFTER `project_stage`",
        },
    }
    migrated = 0
    for table, columns in required.items():
        cur.execute(f"SHOW COLUMNS FROM `{table}`")
        existing = {row["Field"] for row in cur.fetchall()}
        for column, definition in columns.items():
            if column not in existing:
                cur.execute(f"ALTER TABLE `{table}` ADD COLUMN `{column}` {definition}")
                migrated += 1
    return migrated


def _ensure_pipeline_columns(cur):
    """Add newer read-model columns without rewriting historic snapshots."""
    required = {
        "pipeline_sync_runs": {
            "f4_row_count": "INT NOT NULL DEFAULT 0 AFTER `f3_row_count`",
            "f8_row_count": "INT NOT NULL DEFAULT 0 AFTER `f5_row_count`",
            "f9_row_count": "INT NOT NULL DEFAULT 0 AFTER `f8_row_count`",
        },
        "pipeline_project_snapshots": {
            "owner_user_id": "VARCHAR(200) NULL AFTER `owner_name`",
            "owner_department_name": "VARCHAR(200) NULL AFTER `owner_user_id`",
            "team_member_user_ids_json": "TEXT NULL AFTER `team_member_names`",
        },
        "pipeline_issue_snapshots": {
            "priority_order": "DECIMAL(12,4) NULL AFTER `issue_type`",
        },
        "pipeline_milestone_snapshots": {
            "stage_domain": "VARCHAR(30) NOT NULL DEFAULT '制剂' AFTER `is_current`",
        },
    }
    migrated = 0
    for table, columns in required.items():
        cur.execute(f"SHOW COLUMNS FROM `{table}`")
        existing = {row["Field"] for row in cur.fetchall()}
        for column, definition in columns.items():
            if column not in existing:
                cur.execute(f"ALTER TABLE `{table}` ADD COLUMN `{column}` {definition}")
                migrated += 1
    return migrated


def _ensure_api_job_columns(cur):
    """Add backward-compatible queue metadata after the first API deployment."""
    cur.execute("SHOW COLUMNS FROM `api_jobs`")
    existing = {row["Field"] for row in cur.fetchall()}
    migrated = 0
    if "project_code" not in existing:
        cur.execute(
            "ALTER TABLE `api_jobs` ADD COLUMN `project_code` VARCHAR(100) NULL "
            "AFTER `dry_run`"
        )
        migrated += 1
    if "worker_id" not in existing:
        cur.execute(
            "ALTER TABLE `api_jobs` ADD COLUMN `worker_id` VARCHAR(100) NULL "
            "AFTER `idempotency_key`"
        )
        migrated += 1
    if "source_job_id" not in existing:
        cur.execute(
            "ALTER TABLE `api_jobs` ADD COLUMN `source_job_id` CHAR(36) NULL "
            "AFTER `project_code`"
        )
        migrated += 1
    if "source_instance_id" not in existing:
        cur.execute(
            "ALTER TABLE `api_jobs` ADD COLUMN `source_instance_id` VARCHAR(200) NULL "
            "AFTER `source_job_id`"
        )
        migrated += 1
    if "source_event" not in existing:
        cur.execute(
            "ALTER TABLE `api_jobs` ADD COLUMN `source_event` VARCHAR(20) NULL "
            "AFTER `source_instance_id`"
        )
        migrated += 1
    if "requested_by_user_id" not in existing:
        cur.execute(
            "ALTER TABLE `api_jobs` ADD COLUMN `requested_by_user_id` VARCHAR(200) NULL "
            "AFTER `source_event`"
        )
        migrated += 1
    return migrated


def get_conn():
    if not mysql_configured():
        raise RuntimeError(
            "MySQL 未配置：请设置环境变量 PM_MYSQL_HOST/USER/PASS/DB（或修改 config.MYSQL）")
    try:
        import pymysql
    except ImportError:
        raise RuntimeError("缺少依赖 pymysql，请先 pip install pymysql")
    return pymysql.connect(**MYSQL, autocommit=True, cursorclass=pymysql.cursors.DictCursor)


def _schema_statements(schema_text):
    """Split this DDL-only schema after removing full-line SQL comments.

    ``schema.sql`` uses only ordinary CREATE TABLE statements.  Removing its
    full-line ``--`` comments before splitting prevents a prose semicolon in a
    comment from becoming a standalone statement sent to MySQL.
    """
    executable_text = "\n".join(
        line for line in schema_text.splitlines()
        if not line.lstrip().startswith("--")
    )
    return [
        statement.strip()
        for statement in executable_text.split(";")
        if statement.strip()
    ]


def init_db(verbose=True):
    """执行 db/schema.sql（CREATE TABLE IF NOT EXISTS，幂等）"""
    conn = get_conn()
    try:
        # PyMySQL 默认不允许在一次 execute 中发送多条语句；按分号拆分后
        # 逐条执行，避免依赖 CLIENT.MULTI_STATEMENTS 连接选项。
        statements = _schema_statements(SCHEMA_SQL.read_text(encoding="utf-8"))
        with conn.cursor() as cur:
            for statement in statements:
                cur.execute(statement)
            # 先确保新库建表，再对历史库执行无损的列名和审计字段迁移。
            migrated = (
                _migrate_column_names(cur)
                + _ensure_ai_report_columns(cur)
                + _ensure_api_job_columns(cur)
                + _ensure_dashboard_columns(cur)
                + _ensure_pipeline_columns(cur)
            )
    finally:
        conn.close()
    if verbose:
        print(f"[init-db] 表结构就绪（{len(statements)} 条语句，迁移列 {migrated} 个）")


def _to_native(v):
    """pandas/numpy 值 → MySQL 可绑定类型；NaN/NaT → NULL"""
    if v is None:
        return None
    if pd.isna(v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    if hasattr(v, "item"):  # numpy 标量
        return v.item()
    return v


def upsert_many(table, rows):
    """rows: [{col: val, ...}] → INSERT ... ON DUPLICATE KEY UPDATE（表主键冲突时更新）"""
    if not rows:
        return 0
    cols = list(rows[0].keys())
    placeholders = ",".join(["%s"] * len(cols))
    update = ",".join([f"`{c}`=VALUES(`{c}`)" for c in cols])
    sql = f"INSERT INTO `{table}` (`{'`,`'.join(cols)}`) VALUES ({placeholders}) " \
          f"ON DUPLICATE KEY UPDATE {update}"
    conn = get_conn()
    n = 0
    with conn.cursor() as cur:
        for row in rows:
            n += cur.execute(sql, [_to_native(row[c]) for c in cols])
    conn.close()
    return n
