# -*- coding: utf-8 -*-
"""仅在隔离 MySQL 上运行，验证花名册表与替换事务。"""
import os

import pymysql
import pytest
from pymysql.cursors import DictCursor

from db import engine
from dingtalk import roster


@pytest.mark.skipif(not os.environ.get("PM_ROSTER_TEST_PORT"), reason="未配置隔离 MySQL")
def test_真实MySQL结构化花名册写入失败可回滚(monkeypatch):
    def connect():
        return pymysql.connect(
            host=os.environ.get("PM_ROSTER_TEST_HOST", "127.0.0.1"),
            port=int(os.environ["PM_ROSTER_TEST_PORT"]),
            user="root",
            password=os.environ["PM_ROSTER_TEST_PASSWORD"],
            database="pm_roster_test",
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=False,
        )

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(next(statement for statement in engine.SCHEMA_STATEMENTS
                             if "CREATE TABLE IF NOT EXISTS `board_roster_members`" in statement))
            cur.execute("DELETE FROM `board_roster_members`")
        conn.commit()
    finally:
        conn.close()

    monkeypatch.setattr(engine, "get_conn", connect)
    roster.save_snapshot(roster.Roster({}, 1.0, [("u1", "张三", 1, "研究所", True)]))
    assert roster.load_snapshot(ttl=-1).resolve("张三")[1] == "u1"

    with pytest.raises(pymysql.MySQLError):
        roster.save_snapshot(roster.Roster({}, 2.0, [
            ("u2", "李四", 2, "生产部", False),
            ("u3", "王五", 3, "部门名" * 100, False),
        ]))
    assert roster.load_snapshot(ttl=-1).resolve("张三")[1] == "u1"
    assert roster.load_snapshot(ttl=-1).resolve("李四")[0] == roster.UNKNOWN

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SHOW COLUMNS FROM `board_roster_members`")
            assert all("json" not in col["Type"].lower() for col in cur.fetchall())
    finally:
        conn.close()
