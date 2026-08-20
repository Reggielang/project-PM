# -*- coding: utf-8 -*-
"""公司数据库访问（MySQL）：连接、建表、upsert
未配置 MYSQL 时（config.mysql_configured()=False）所有函数给出明确报错提示，不影响 dump 模式
"""
import sys
from pathlib import Path

import pandas as pd

from config import MYSQL, mysql_configured
from db.columns import DB_COLUMN_MAP

SCHEMA_SQL = Path(__file__).parent / "schema.sql"
DASHBOARD_TABLES = (
    "kpi_overview", "v1_stage_dist", "v2_yearly_target", "v2_lag_list",
    "v3_dept", "v4_cost", "v4_cost_yearly", "v_alert",
)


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


def get_conn():
    if not mysql_configured():
        raise RuntimeError(
            "MySQL 未配置：请设置环境变量 PM_MYSQL_HOST/USER/PASS/DB（或修改 config.MYSQL）")
    try:
        import pymysql
    except ImportError:
        raise RuntimeError("缺少依赖 pymysql，请先 pip install pymysql")
    return pymysql.connect(**MYSQL, autocommit=True, cursorclass=pymysql.cursors.DictCursor)


def init_db(verbose=True):
    """执行 db/schema.sql（CREATE TABLE IF NOT EXISTS，幂等）"""
    conn = get_conn()
    try:
        # PyMySQL 默认不允许在一次 execute 中发送多条语句；按分号拆分后
        # 逐条执行，避免依赖 CLIENT.MULTI_STATEMENTS 连接选项。
        statements = [
            statement.strip()
            for statement in SCHEMA_SQL.read_text(encoding="utf-8").split(";")
            if statement.strip()
        ]
        with conn.cursor() as cur:
            for statement in statements:
                cur.execute(statement)
            # 先确保新库建表，再对历史库执行无损的列名和审计字段迁移。
            migrated = _migrate_column_names(cur) + _ensure_ai_report_columns(cur)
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


def fetch_dashboard_tables(table_names=DASHBOARD_TABLES):
    """只读 AI 报告所需的指标白名单，避免把明细或敏感数据发送到模型。"""
    names = tuple(table_names)
    unknown = set(names) - set(DASHBOARD_TABLES)
    if unknown:
        raise ValueError(f"Unsupported dashboard tables: {sorted(unknown)}")
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            result = {}
            for name in names:
                cur.execute(f"SELECT * FROM `{name}`")
                result[name] = cur.fetchall()
            return result
    finally:
        conn.close()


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
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, values)
            return cur.lastrowid
    finally:
        conn.close()
