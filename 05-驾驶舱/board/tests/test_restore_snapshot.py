# -*- coding: utf-8 -*-
"""误导入之后的退路：从「覆盖前快照」恢复一张底单。

这是整套系统里唯一一条把底单恢复到导入前的路，页面上没有入口。用到它的时候人已经在
一次事故里了，所以它自己出错的代价和别处不一样：

* 预检要是偷偷写了库，「先看看会变成什么样」这个动作本身就成了第二次事故；
* 恢复同样是整表替换，执行前不先给当前数据留一份快照，判断错了就再也翻不回来；
* 回读核对要是只打印不判断，「已恢复 214 行」印在屏幕上、库里实际 3 行，没人会去数。

还有一道入口校验值得单独盯：误导入那一刻 ``board_files`` 里会留下**一对**同时间戳的记录，
``kind=import`` 是导进去的那份脏数据，``kind=snapshot`` 才是覆盖前的原样。挑错 id 而脚本
不拦，恢复出来的就是刚刚导错的那份——屏幕上还报「已恢复 N 行，一致」。
"""
from __future__ import annotations

import json

import pytest

from data.datasets import DATASETS_BY_NAME
from db import engine
from scripts import restore_snapshot


SNAPSHOT_ROWS = [
    {"code": "P1", "name": "甲"},
    {"code": "P2", "name": "乙"},
    {"code": "P3", "name": "丙"},
]

CURRENT_ROWS = [("P1", {"code": "P1", "name": "被导入改过的甲"})]


@pytest.fixture
def calls(monkeypatch):
    """把写库的两个出口换掉，按调用顺序记下来。

    顺序本身是被测行为：先存当前数据的快照，再整表替换。反过来的话，
    留下的「恢复前快照」里装的已经是恢复后的数据，等于没留。
    """
    log: list[tuple] = []

    def fake_save_file(kind, filename, **kw):
        log.append(("save_file", kind, filename, kw.get("dataset"), kw.get("content_text")))
        return 99

    def fake_replace_dataset(name, rows, updated_by=None, expect_token=None):
        prepared = list(rows)
        log.append(("replace_dataset", name, prepared))
        return len(prepared)

    monkeypatch.setattr(restore_snapshot.engine, "save_file", fake_save_file)
    monkeypatch.setattr(restore_snapshot.engine, "replace_dataset", fake_replace_dataset)
    return log


def _snapshot(dataset="projects", rows=None, kind="snapshot"):
    return {
        "id": 25,
        "kind": kind,
        "dataset": dataset,
        "filename": f"覆盖前快照_{dataset}.csv",
        "content_text": json.dumps(SNAPSHOT_ROWS if rows is None else rows, ensure_ascii=False),
    }


def _run(monkeypatch, *argv, record=None, current=None, live_counts=None, after=None):
    """跑一次脚本。``current`` 是库里现有的行，``after`` 是写库之后的回读行数。"""
    monkeypatch.setattr(restore_snapshot.engine, "fetch_file", lambda _id: record)
    monkeypatch.setattr(
        restore_snapshot.engine,
        "fetch_dataset_rows_with_keys",
        lambda: {"projects": CURRENT_ROWS if current is None else current},
    )
    counts = iter([
        {"projects": 1} if live_counts is None else live_counts,
        {"projects": len(SNAPSHOT_ROWS)} if after is None else after,
    ])
    monkeypatch.setattr(restore_snapshot.engine, "dataset_counts", lambda: next(counts))
    monkeypatch.setattr("sys.argv", ["restore_snapshot.py", *argv])
    restore_snapshot.main()


# ---------------------------------------------------------------------------
# 预检
# ---------------------------------------------------------------------------
def test_precheck_writes_nothing(monkeypatch, calls):
    """不加 --apply 就是「只看不动」。这条破了，预检本身就是第二次事故。"""
    _run(monkeypatch, "--id", "25", record=_snapshot())
    assert calls == []


def test_precheck_says_what_it_would_become(monkeypatch, calls, capsys):
    """「恢复后将变成 N 行」是人唯一能据以判断挑没挑对快照的数字。"""
    _run(monkeypatch, "--id", "25", record=_snapshot(), live_counts={"projects": 217})
    out = capsys.readouterr().out
    assert "快照 #25：projects，3 行" in out
    assert "当前库中 projects 有 217 行，恢复后将变成 3 行" in out
    assert "未写库" in out


# ---------------------------------------------------------------------------
# 入口校验：别把快照当成它不是的东西
# ---------------------------------------------------------------------------
def test_an_unknown_id_is_refused(monkeypatch, calls):
    with pytest.raises(SystemExit) as caught:
        _run(monkeypatch, "--id", "25", "--apply", record=None)
    assert "不存在" in str(caught.value)
    assert calls == []


def test_the_import_half_of_the_pair_is_not_a_snapshot(monkeypatch, calls):
    """误导入会留下一对同时间戳的记录，kind=import 那份装的正是刚导错的数据。

    挑错 id 而脚本放行的话，恢复出来的就是事故本身，屏幕上还报「一致」。
    """
    with pytest.raises(SystemExit) as caught:
        _run(monkeypatch, "--id", "25", "--apply", record=_snapshot(kind="import"))
    assert "不存在" in str(caught.value)
    assert calls == [], "被拒了就一行都不能动"


def test_a_dataset_that_is_no_longer_registered_is_refused(monkeypatch, calls):
    """底单下架之后，它的老快照不能再往库里灌——row_key 规则可能早就变了。"""
    assert "cost_v1" not in DATASETS_BY_NAME
    with pytest.raises(SystemExit) as caught:
        _run(monkeypatch, "--id", "25", "--apply", record=_snapshot(dataset="cost_v1"))
    assert "cost_v1" in str(caught.value)
    assert calls == []


# ---------------------------------------------------------------------------
# 恢复前先给当前数据留一份快照
# ---------------------------------------------------------------------------
def test_the_current_rows_are_snapshotted_before_they_are_replaced(monkeypatch, calls):
    """顺序是承重的：反过来存的话，「恢复前快照」里装的是恢复后的数据。"""
    _run(monkeypatch, "--id", "25", "--apply", record=_snapshot())
    assert [c[0] for c in calls] == ["save_file", "replace_dataset"]


def test_that_snapshot_holds_what_is_about_to_be_overwritten(monkeypatch, calls):
    """判断错了还要能再翻回来，所以留的必须是当前这份、不是快照里那份。"""
    _run(monkeypatch, "--id", "25", "--apply", record=_snapshot())
    _tag, kind, filename, dataset, text = calls[0]
    assert kind == "snapshot"
    assert dataset == "projects"
    assert "恢复前快照" in filename
    assert json.loads(text) == [row for _key, row in CURRENT_ROWS]


def test_an_empty_table_does_not_get_an_empty_snapshot(monkeypatch, calls):
    """库里本来就没有行，存一份空快照只会让 --list 里多一条看着能用、其实是空的记录。"""
    _run(monkeypatch, "--id", "25", "--apply", record=_snapshot(), current=[])
    assert [c[0] for c in calls] == ["replace_dataset"]


# ---------------------------------------------------------------------------
# 回读核对
# ---------------------------------------------------------------------------
def test_a_matching_readback_says_so(monkeypatch, calls, capsys):
    _run(monkeypatch, "--id", "25", "--apply", record=_snapshot())
    assert "已恢复 3 行，回读 3 行：一致" in capsys.readouterr().out


def test_a_mismatching_readback_fails_loudly(monkeypatch, calls, capsys):
    """写了 3 行、回读 1 行，只打印不判断的话没人会去数那个数。"""
    with pytest.raises(SystemExit) as caught:
        _run(monkeypatch, "--id", "25", "--apply", record=_snapshot(), after={"projects": 1})
    assert caught.value.code == 1
    assert "已恢复 3 行，回读 1 行：不一致" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 行主键
# ---------------------------------------------------------------------------
def test_rows_go_back_under_their_natural_key(monkeypatch, calls):
    _run(monkeypatch, "--id", "25", "--apply", record=_snapshot())
    _tag, _name, prepared = calls[1]
    assert [key for key, _row in prepared] == ["P1", "P2", "P3"]
    assert [row for _key, row in prepared] == SNAPSHOT_ROWS


def test_duplicate_keys_in_an_old_snapshot_do_not_collapse_into_one_row(monkeypatch, calls):
    """快照是事故当时的原样，里面完全可能有重复主键。

    不去重的话 replace_dataset 按 (dataset, row_key) 写，后一行盖前一行——
    恢复完行数对不上，而人以为「恢复了就是原样」。
    """
    rows = [
        {"code": "P1", "name": "甲"},
        {"code": "P1", "name": "甲的另一行"},
        {"code": "P1", "name": "甲的第三行"},
    ]
    _run(monkeypatch, "--id", "25", "--apply", record=_snapshot(rows=rows),
         after={"projects": 3})
    _tag, _name, prepared = calls[1]
    assert [key for key, _row in prepared] == ["P1", "P1#1", "P1#2"]
    assert len({key for key, _row in prepared}) == 3


def test_rows_without_a_key_field_fall_back_to_row_order(monkeypatch, calls):
    """主键字段缺失时退回行序号，保持快照里的顺序——不能让这些行互相盖掉。"""
    rows = [{"name": "无代码一"}, {"name": "无代码二"}]
    _run(monkeypatch, "--id", "25", "--apply", record=_snapshot(rows=rows),
         after={"projects": 2})
    _tag, _name, prepared = calls[1]
    assert [key for key, _row in prepared] == ["#0", "#1"]


# ---------------------------------------------------------------------------
# --list
# ---------------------------------------------------------------------------
class _FakeCursor:
    def __init__(self, rows, queries):
        self._rows = rows
        self._queries = queries

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def execute(self, sql, *_args):
        self._queries.append(sql)

    def fetchall(self):
        return self._rows


class _FakeConn:
    def __init__(self, rows, queries):
        self._rows = rows
        self._queries = queries
        self.closed = False

    def cursor(self):
        return _FakeCursor(self._rows, self._queries)

    def close(self):
        self.closed = True


@pytest.fixture
def listing(monkeypatch):
    """``--list`` 直接走 SQL，给它一个假连接，并把执行过的语句留下来。"""
    state: dict = {"rows": [], "queries": [], "conn": None}

    def fake_get_conn():
        state["conn"] = _FakeConn(state["rows"], state["queries"])
        return state["conn"]

    monkeypatch.setattr(engine, "get_conn", fake_get_conn)
    return state


def test_an_empty_listing_says_so_in_words(monkeypatch, listing, capsys):
    monkeypatch.setattr("sys.argv", ["restore_snapshot.py", "--list"])
    restore_snapshot.main()
    assert "没有任何快照。" in capsys.readouterr().out


def test_the_listing_only_offers_snapshots_newest_first(monkeypatch, listing, capsys):
    """只列 kind=snapshot：把 import 那一半也列出来，等于把事故数据摆上货架。"""
    listing["rows"] = [
        {"id": 26, "dataset": "projects", "filename": "a", "row_count": 76,
         "created_by_name": "张三", "created_at": "2026-09-17 14:03:00"},
        {"id": 25, "dataset": "monthly", "filename": "b", "row_count": 214,
         "created_by_name": None, "created_at": "2026-09-17 14:02:00"},
    ]
    monkeypatch.setattr("sys.argv", ["restore_snapshot.py", "--list"])
    restore_snapshot.main()

    sql = " ".join(listing["queries"])
    assert "'snapshot'" in sql
    assert "ORDER BY `id` DESC" in sql

    out = capsys.readouterr().out
    assert out.index("26") < out.index("25"), "最近的快照要排在前面"
    assert "-" in out, "没有创建人时给个占位符，不印 None"


def test_the_listing_closes_its_connection(monkeypatch, listing):
    """脚本是一次性进程，但连接泄漏在反复 --list 时会把连接数吃满。"""
    monkeypatch.setattr("sys.argv", ["restore_snapshot.py", "--list"])
    restore_snapshot.main()
    assert listing["conn"].closed is True


def test_no_arguments_lists_instead_of_doing_anything(monkeypatch, listing, calls, capsys):
    """不带参数跑一次不该有任何副作用——这是人摸索这个脚本的第一个动作。"""
    monkeypatch.setattr("sys.argv", ["restore_snapshot.py"])
    restore_snapshot.main()
    assert calls == []
    assert "没有任何快照。" in capsys.readouterr().out
