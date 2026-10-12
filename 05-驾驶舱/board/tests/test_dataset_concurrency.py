# -*- coding: utf-8 -*-
"""整表导入的并发保护。

行编辑有 version 乐观锁挡着，整表导入一直没有：两个人各自开着页面，后提交的那份
整表覆盖先提交的，不报错也不提示。2026-09-18 就这么丢了 17 行问题——15:49 罗洪浪导入
50 行，15:50 另一个人的浏览器拿着 68 行的旧状态又推了一次，那 17 行只剩快照里还有。

这一层要盯的是三件事：指纹认得出变化、比对和写入在同一段串行区里、脚本不受影响。
"""
from __future__ import annotations

import pytest

from db import engine


class FakeCursor:
    """够用的假游标：按 SQL 关键字派发，并记下执行顺序。"""

    def __init__(self, state):
        self.state = state

    def execute(self, sql, params=None):
        self.state["sql"].append((sql, params))
        if "GET_LOCK" in sql:
            self.state["rows"] = [{"ok": 1 if self.state["lock_ok"] else 0}]
        elif "COUNT(*)" in sql:
            # 每次算指纹都可能拿到不同的结果——用来模拟「比对那一刻库里已经变了」。
            self.state["rows"] = [self.state["fingerprints"].pop(0)]
        elif "updated_by" in sql and "ORDER BY" in sql:
            self.state["rows"] = [{"updated_by": "uid-9", "updated_at": "2026-09-18 15:49:12"}]
        elif "SELECT `row_key`, `payload`" in sql:
            self.state["rows"] = self.state.get("previous", [])
        else:
            self.state["rows"] = []

    def executemany(self, sql, rows):
        self.state["sql"].append((sql, list(rows)))
        if "board_row_history" in sql and self.state.get("fail_history"):
            raise RuntimeError("history insert failed")

    def fetchone(self):
        return self.state["rows"][0] if self.state["rows"] else None

    def fetchall(self):
        return self.state["rows"]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeConn:
    def __init__(self, state):
        self.state = state

    def cursor(self):
        return FakeCursor(self.state)

    def commit(self):
        self.state["committed"] = True

    def rollback(self):
        self.state["rolled_back"] = True

    def close(self):
        self.state["closed"] = True


def _state(fingerprints, lock_ok=True):
    return {"sql": [], "rows": [], "fingerprints": list(fingerprints),
            "lock_ok": lock_ok, "committed": False, "rolled_back": False, "closed": False}


FP_A = {"n": 66, "max_id": 500, "max_v": 1, "max_at": "2026-09-18 14:00:00"}
FP_B = {"n": 68, "max_id": 620, "max_v": 3, "max_at": "2026-09-18 15:49:12"}


def _token(monkeypatch, fingerprint) -> str:
    state = _state([fingerprint])
    monkeypatch.setattr(engine, "get_conn", lambda: FakeConn(state))
    return engine.dataset_tokens(("issues",))["issues"]


def _writes(state) -> list[str]:
    return [sql for sql, _p in state["sql"] if "DELETE" in sql or "INSERT" in sql]


# ---- 指纹 ----

def test_fingerprint_is_stable_for_unchanged_data(monkeypatch):
    assert _token(monkeypatch, FP_A) == _token(monkeypatch, FP_A)


@pytest.mark.parametrize("field, value", [
    ("n", 67),                              # 单行增删
    ("max_id", 501),                        # 整表导入：先删后写，自增 id 一定变大
    ("max_v", 2),                           # 行编辑
    ("max_at", "2026-09-18 15:49:12"),      # 软删：不动 id、不动行数
])
def test_fingerprint_notices_every_kind_of_write(monkeypatch, field, value):
    """四种写法各动一个字段，指纹都得跟着变——漏认一种就等于这种改动能被静默覆盖。"""
    changed = dict(FP_A, **{field: value})
    assert _token(monkeypatch, changed) != _token(monkeypatch, FP_A)


# ---- 比对 ----

def test_writes_through_when_the_token_still_matches(monkeypatch):
    token = _token(monkeypatch, FP_A)
    state = _state([FP_A])
    monkeypatch.setattr(engine, "get_conn", lambda: FakeConn(state))
    written = engine.replace_dataset("issues", [("k1", {"a": 1})], "uid-1", expect_token=token)

    assert written == 1
    assert state["committed"] is True
    assert len(_writes(state)) == 4, "两条 DELETE、底单 INSERT 和导入历史 INSERT"
    assert "board_row_history" in _writes(state)[-1]


def test_refuses_and_writes_nothing_when_someone_else_changed_it(monkeypatch):
    """15:50 那次导入应该停在这儿：一行都不写，也不 commit。"""
    stale = _token(monkeypatch, FP_A)

    state = _state([FP_B])                  # 库里已经是别人写过之后的样子
    monkeypatch.setattr(engine, "get_conn", lambda: FakeConn(state))
    with pytest.raises(engine.DatasetChanged) as caught:
        engine.replace_dataset("issues", [("k1", {"a": 1})], "uid-1", expect_token=stale)

    assert caught.value.dataset == "issues"
    assert caught.value.changed_at == "2026-09-18 15:49:12", "要能说出最近一次改动是什么时候"
    assert _writes(state) == [], "拒绝之后一条写语句都不该发出去"
    assert state["committed"] is False


def test_the_check_happens_inside_the_lock_not_before_it(monkeypatch):
    """顺序是承重的：先拿锁、再算指纹、最后才写。

    如果先比对再拿锁，「比完」和「写入」之间照样能插进来另一次导入，等于没锁。
    """
    token = _token(monkeypatch, FP_A)       # 先算：它会把 get_conn 换成自己那份桩
    state = _state([FP_A])
    monkeypatch.setattr(engine, "get_conn", lambda: FakeConn(state))
    engine.replace_dataset("issues", [("k1", {"a": 1})], "uid-1", expect_token=token)

    steps = []
    for sql, _p in state["sql"]:
        if "GET_LOCK" in sql:
            steps.append("lock")
        elif "COUNT(*)" in sql:
            steps.append("check")
        elif "DELETE" in sql:
            steps.append("write")
        elif "RELEASE_LOCK" in sql:
            steps.append("unlock")
    assert steps[:3] == ["lock", "check", "write"]
    assert steps[-1] == "unlock", "锁必须在关连接之前放掉"


def test_gives_up_instead_of_queueing_when_the_lock_is_taken(monkeypatch):
    """另一次导入正在写就让他重来，不要排队等——排到了库里也早不是他看到的样子了。"""
    state = _state([FP_A], lock_ok=False)
    monkeypatch.setattr(engine, "get_conn", lambda: FakeConn(state))
    with pytest.raises(engine.DatasetChanged):
        engine.replace_dataset("issues", [("k1", {"a": 1})], "uid-1", expect_token="whatever")
    assert _writes(state) == []


# ---- 脚本不受影响 ----

def test_scripts_without_a_token_still_overwrite_unconditionally(monkeypatch):
    """restore_snapshot / migrate / sync_cost 不带指纹，是运维自己挑时间执行的。"""
    state = _state([])                      # 一个指纹都不给：取了就会 IndexError
    monkeypatch.setattr(engine, "get_conn", lambda: FakeConn(state))
    written = engine.replace_dataset("issues", [("k1", {"a": 1})], "restore-script")

    assert written == 1
    assert state["committed"] is True
    assert not any("GET_LOCK" in sql for sql, _p in state["sql"]), "不带指纹就不该去拿锁"


def test_整表导入在同一事务留每个受影响项目的历史(monkeypatch):
    state = _state([])
    state["previous"] = [{"row_key": "k0", "payload": {"code": "P0"}},
                         {"row_key": "k1", "payload": {"code": "P1"}}]
    monkeypatch.setattr(engine, "get_conn", lambda: FakeConn(state))
    engine.replace_dataset("issues", [("k1", {"code": "P1"}), ("k2", {"code": "P2"})], "uid-1")
    history = [rows for sql, rows in state["sql"] if "INSERT INTO `board_row_history`" in sql][0]
    assert {row[1] for row in history} == {"k0", "k1", "k2"}
    assert next(row for row in history if row[1] == "k0")[3] is None
    assert next(row for row in history if row[1] == "k2")[2] is None
    assert state["committed"]


def test_导入历史写不进去时整次替换回滚(monkeypatch):
    state = _state([])
    state["fail_history"] = True
    monkeypatch.setattr(engine, "get_conn", lambda: FakeConn(state))
    with pytest.raises(RuntimeError, match="history insert failed"):
        engine.replace_dataset("issues", [("k1", {"code": "P1"})], "uid-1")
    assert state["rolled_back"] and not state["committed"]
