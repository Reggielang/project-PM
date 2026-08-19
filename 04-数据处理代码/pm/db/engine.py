# -*- coding: utf-8 -*-
"""公司数据库访问（MySQL）：连接、建表、upsert
未配置 MYSQL 时（config.mysql_configured()=False）所有函数给出明确报错提示，不影响 dump 模式
"""
import sys
from pathlib import Path

import pandas as pd

from config import MYSQL, mysql_configured

SCHEMA_SQL = Path(__file__).parent / "schema.sql"


def get_conn():
    if not mysql_configured():
        raise RuntimeError(
            "MySQL 未配置：请设置环境变量 PM_MYSQL_HOST/USER/PASS/DB（或修改 config.MYSQL）")
    try:
        import pymysql
    except ImportError:
        raise RuntimeError("缺少依赖 pymysql，请先 pip install pymysql")
    return pymysql.connect(**MYSQL, autocommit=True, cursorclass=pymysql.cursors.DictCursor)


def init_db():
    """执行 db/schema.sql（CREATE TABLE IF NOT EXISTS，幂等）"""
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
    conn.close()
    print("[init-db] 表结构就绪")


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
