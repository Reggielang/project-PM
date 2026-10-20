# -*- coding: utf-8 -*-
"""仅使用 PM_ACCESS_TEST_PORT 指定的本机隔离库；测试数据最终回滚。"""
import os
import time
from datetime import date

import pymysql
import pytest
from pymysql.cursors import DictCursor

from db import engine

pytestmark = pytest.mark.skipif(not os.environ.get("PM_ACCESS_TEST_PORT"), reason="未配置隔离 MySQL")


@pytest.fixture
def log_db(monkeypatch):
    host = os.environ.get("PM_ACCESS_TEST_HOST", "127.0.0.1")
    assert host in {"127.0.0.1", "localhost"}, "历史查询测试只能使用本机隔离库"
    conn = pymysql.connect(host=host, port=int(os.environ["PM_ACCESS_TEST_PORT"]), user="root",
                           password=os.environ["PM_ACCESS_TEST_PASSWORD"], database="pm_access_test",
                           charset="utf8mb4", cursorclass=DictCursor, autocommit=False)
    with conn.cursor() as cur:
        cur.execute(next(s for s in engine.SCHEMA_STATEMENTS
                         if "CREATE TABLE IF NOT EXISTS `board_action_log`" in s))

    class ReadConnection:
        def cursor(self):
            return conn.cursor()

        def close(self):
            pass  # 生产函数关闭连接；隔离测试保留同一事务，退出 fixture 时整体回滚。

    monkeypatch.setattr(engine, "get_conn", ReadConnection)
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


def seed(conn, rows):
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO `board_action_log` "
                        "(`user_id`, `actor_name`, `acted_at`, `action`, `detail`) VALUES (%s,%s,%s,'登录',%s)",
                        [(uid, who, at, detail) for uid, who, at, detail in rows])


def test_dates_are_calendar_dates_not_strings_and_bad_history_is_safe(log_db):
    values = ["2026/1/9 00:00:00", "2026/01/09 23:59:59", "2026-01-09 9:30",
              "2026/1/8 23:59:59", "2026/1/10 00:00:00", "2026/10/1 10:00:00",
              "", None, "bad", "2026/2/30 12:00:00", "2026/13/1", "0000/1/1",
              "2026/1/9 25:00:00", "2026/1/9 12:99:00", "2026/1/9 junk"]
    seed(log_db, [("u1", "张三", value, str(i)) for i, value in enumerate(values)])
    same_day = engine.query_action_log("u1", start_date=date(2026,1,9), end_date=date(2026,1,9),
                                       sort="t", direction="asc")
    assert [r["det"] for r in same_day["items"]] == ["0", "2", "1"]
    assert engine.query_action_log("u1")["total"] == len(values)
    assert engine.query_action_log("u1", start_date=date(2026,1,10))["total"] == 2
    assert engine.query_action_log("u1", end_date=date(2026,1,8))["total"] == 1
    ordered = engine.query_action_log("u1", sort="t", direction="desc")["items"]
    assert [r["det"] for r in ordered[:6]] == ["5", "4", "1", "2", "0", "3"]


@pytest.mark.parametrize("keyword, expected", [(" 张 ", {"张三", "张四"}),
    ("%", {"百分%人"}), ("_", {"下划_人"}), ("'", {"O'Reilly"}), ("   ", None)])
def test_names_are_literal_substrings(log_db, keyword, expected):
    names = ["张三", "张四", "李三", "百分%人", "下划_人", "O'Reilly"]
    seed(log_db, [("u1", name, "2026/1/9", "") for name in names])
    result = engine.query_action_log("u1", actor=keyword)
    assert {r["who"] for r in result["items"]} == (expected if expected is not None else set(names))


def test_old_match_is_found_beyond_800_and_paging_sorts_globally(log_db):
    seed(log_db, [("u1", "历史操作人", "2026/1/9 08:00:00", "old-match")])
    seed(log_db, [("u2", "当前操作人", "2026/10/20 10:00:00", str(i)) for i in range(850)])
    started = time.perf_counter()
    for filters in [{"actor": "历史"}, {"start_date": date(2026,1,9), "end_date": date(2026,1,9)},
                    {"actor": "历史", "start_date": date(2026,1,9), "end_date": date(2026,1,9)}]:
        result = engine.query_action_log("u1", everyone=True, **filters)
        assert result["total"] == 1 and result["items"][0]["det"] == "old-match"
    asc = engine.query_action_log("u1", everyone=True, sort="t", direction="asc")
    assert asc["total"] == 851 and asc["items"][0]["det"] == "old-match"
    print(f"851 rows: three historical searches and global sort in {time.perf_counter()-started:.3f}s")
    # 稳定的 id 次级排序让相同时间的记录在各页不重不漏。
    seen = []
    for page in range(1, 4):
        part = engine.query_action_log("u2", page=page, sort="t", direction="asc")
        seen += [r["det"] for r in part["items"]]
    assert len(seen) == len(set(seen)) == 60


def test_scope_counts_and_page_sizes_match(log_db):
    seed(log_db, [("u1", "自己", "2026/1/9", str(i)) for i in range(45)])
    seed(log_db, [("u2", "本科室", "2026/1/9", "dept"), ("u3", "其他科室", "2026/1/9", "other")])
    pages = [engine.query_action_log("u1", page=i) for i in [1,2,3,99]]
    assert [len(p["items"]) for p in pages] == [20,20,5,5]
    assert all(p["total"] == 45 for p in pages)
    assert pages[-1]["page"] == 3
    assert engine.query_action_log("u1", actor_names=["本科室"])["total"] == 46
    assert engine.query_action_log("u1", actor_names=["本科室"], actor="其他科室")["total"] == 0
    assert engine.query_action_log("u1", everyone=True)["total"] == 47
