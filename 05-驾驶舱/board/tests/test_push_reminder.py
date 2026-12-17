# -*- coding: utf-8 -*-
"""问题闭环周提醒的推送逻辑。

这些用例**一律不碰钉钉接口**：花名册用手造的 Roster，发送用假 transport。
漏打桩的话会真的往人手机上发工作通知——那是收不回来的，比"用例变慢"严重得多。
"""
from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import pytest

from dingtalk import roster as roster_mod
from dingtalk.robot import RobotError, WorkNotifier, send_many
from dingtalk.roster import Roster, subtree_ids
from scripts import push_issue_reminder as push


def make_roster(**people) -> Roster:
    """people: 姓名=(ids, inside)"""
    return Roster({n: {"ids": list(ids), "depts": ["某部门"], "inside": inside}
                   for n, (ids, inside) in people.items()}, built_at=0.0)


# ---------- 部门子树 ----------

def test_子树取到全部后代():
    depts = {1: {"parent": None}, 10: {"parent": 1}, 20: {"parent": 10},
             30: {"parent": 20}, 40: {"parent": 1}}
    assert subtree_ids(depts, 10) == {10, 20, 30}


def test_研究所部门id配错时回空集():
    """回空集是让调用方能报错停下。悄悄当成"所内没人"会把全部问题冲进兜底。"""
    assert subtree_ids({1: {"parent": None}}, 999) == set()


# ---------- 姓名解析 ----------

def test_同名多人不猜也不选第一个():
    r = make_roster(张三=(["u1", "u2"], True))
    status, user_id, _ = r.resolve("张三")
    assert status == roster_mod.AMBIGUOUS
    assert user_id is None, "宁可让兜底多收一条，也不能推错人"


def test_查不到的名字回unknown():
    assert make_roster().resolve("查无此人")[0] == roster_mod.UNKNOWN


def test_姓名两侧空格不影响解析():
    r = make_roster(李四=(["u9"], True))
    assert r.resolve("  李四 ") == (roster_mod.RESOLVED, "u9", "某部门")


# ---------- 选问题与分组 ----------

def test_状态为空的问题算未闭环():
    """状态没填正是最该催的。按"有状态才推"会把这 20 条静默漏掉。"""
    rows = [("k1", {"status": "已闭环"}), ("k2", {"status": "进行中"}), ("k3", {})]
    kept = [k for k, r in rows if push.text_of(r.get("status")) != push.CLOSED]
    assert kept == ["k2", "k3"]


def test_进度到100的问题不推送():
    """活干完了只是没改状态，再催反而冤枉人。数字 100 和 '100%' 都算完，没填进度不算完。"""
    assert push.prog_done(100) and push.prog_done("100%")
    for v in (0, 95, "95%", None, ""):
        assert not push.prog_done(v)


def test_多个责任人各自收到同一条问题():
    got = push.group_by_owner([("k1", {"resp": "甲、乙、丙"})])
    assert sorted(got) == ["丙", "乙", "甲"]
    assert all(len(v) == 1 for v in got.values())


def test_没填责任人不会被丢掉():
    got = push.group_by_owner([("k1", {"resp": ""}), ("k2", {})])
    assert list(got) == [push.NO_OWNER]
    assert len(got[push.NO_OWNER]) == 2


# ---------- 分流 ----------

def test_所内推本人所外进兜底():
    r = make_roster(所内人=(["u1"], True), 所外人=(["u2"], False))
    direct, fallback = push.route(
        {"所内人": [("k1", {})], "所外人": [("k2", {})]}, r)
    assert list(direct) == ["所内人"] and direct["所内人"][0] == "u1"
    assert [n for n, _, _ in fallback] == ["所外人"]


def test_代转的三种原因各自说得清():
    r = make_roster(重名=(["a", "b"], True), 所外=(["c"], False))
    _direct, fallback = push.route(
        {"重名": [("k1", {})], "所外": [("k2", {})],
         "查无": [("k3", {})]}, r)
    why = {n: w for n, w, _ in fallback}
    assert "同名" in why["重名"]
    assert "研究所" in why["所外"]
    assert "查不到" in why["查无"]


def test_没填责任人的问题不进代转():
    """2026-09-28 口径：只有「有负责人且不在所内」才代转。没填的连代转都不进——
    让邓敏每周替一堆连责任人都没有的问题背锅没有意义。预演单独报数，不算静默丢。"""
    direct, fallback = push.route(
        {push.NO_OWNER: [("k1", {}), ("k2", {})]}, make_roster())
    assert not direct and not fallback


def test_所内但同名照样进兜底():
    """inside 为真不能盖过歧义——推错人比少推一个人严重。"""
    r = make_roster(双胞胎=(["x", "y"], True))
    direct, fallback = push.route({"双胞胎": [("k1", {})]}, r)
    assert not direct and len(fallback) == 1


# ---------- 周标识 ----------

def test_跨年那几天用ISO年而不是日历年():
    """2026-12-28 属于 2026-W53；按日历年拼会和 2027-01-01 算成两周，等于重发一次。"""
    assert push.week_id(dt.date(2026, 12, 28)) == push.week_id(dt.date(2027, 1, 1))


# ---------- 发送 ----------

def test_一条失败不中断其余(monkeypatch):
    monkeypatch.setattr("dingtalk.robot.DingTalkDirectoryClient.access_token", lambda self: "test-token")
    n = WorkNotifier(agent_id="1", app_key="test", app_secret="test", transport=lambda url, body: {"errcode": 0, "task_id": "t"})
    out = send_many(n, [(["u1"], "a", "b"), ([], "c", "d"), (["u2"], "e", "f")])
    assert [r["ok"] for r in out] == [True, False, True]


def test_钉钉拒绝时带上它给的说明(monkeypatch):
    monkeypatch.setattr("dingtalk.robot.DingTalkDirectoryClient.access_token", lambda self: "test-token")
    n = WorkNotifier(agent_id="1", app_key="test", app_secret="test",
                     transport=lambda url, body: {"errcode": 60011, "errmsg": "应用尚未开通权限"})
    with pytest.raises(RobotError, match="应用尚未开通权限"):
        n.send_markdown(["u1"], "t", "x")


def test_没配agentid就不发():
    n = WorkNotifier(agent_id="", transport=lambda url, body: pytest.fail("不该走到这里"))
    assert not n.configured
    with pytest.raises(RobotError):
        n.send_markdown(["u1"], "t", "x")


def test_超过一百个接收人不发():
    """钉钉单次上限 100。截断会静默漏人，所以直接拒绝。"""
    n = WorkNotifier(agent_id="1", transport=lambda url, body: pytest.fail("不该走到这里"))
    with pytest.raises(RobotError, match="100"):
        n.send_markdown([f"u{i}" for i in range(101)], "t", "x")


# ---------- 消息正文 ----------

def test_正文列出每条问题且长描述截断():
    _title, text = push.compose("标题", "开头", [
        ("k1", {"prio": "高", "desc": "描" * 200, "targetYm": "2026-10", "status": "进行中"}),
        ("k2", {"desc": "短的"}),
    ])
    assert "**1. [高]" in text and "**2. [—]" in text
    assert "描" * 61 not in text, "超长描述该截断，否则一条消息刷屏"
    assert "未定" in text and "未填状态" in text, "空字段要有占位，不能显示成空白"


def test_消息里的问题按高中低排序():
    """责任人先看到最急的。没填优先级的殿后，同级的保持原顺序。"""
    _t, text = push.compose("标题", "开头", [
        ("k1", {"prio": "低", "desc": "甲事"}),
        ("k2", {"prio": "高", "desc": "乙事"}),
        ("k3", {"desc": "丁事"}),
        ("k4", {"prio": "中", "desc": "丙事"}),
    ])
    assert "**1. [高] 乙事**" in text
    assert "**2. [中] 丙事**" in text
    assert "**3. [低] 甲事**" in text
    assert "**4. [—] 丁事**" in text


# ---------- 去重的 kind 隔离 ----------

@pytest.mark.parametrize("ok,error", [(True, None), (False, "RuntimeError: 钉钉拒绝")])
def test_推送台账保存完整消息原文(monkeypatch, ok, error):
    calls = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, query, params):
            calls.append((query, params))

    class Conn:
        def cursor(self):
            return Cursor()

        def commit(self):
            calls.append(("COMMIT", None))

        def rollback(self):
            pytest.fail("正常写入不应回滚")

        def close(self):
            pass

    monkeypatch.setattr(push.engine, "get_conn", Conn)
    title = "问题提醒"
    body = "### 问题提醒\n\n请更新进度\n[打开驾驶舱](https://example.test/board)"
    push.record("2026-W41", push.KIND, "u1", "甲", ["问题一"], ok, error, title, body)

    query, params = calls[0]
    assert "`message_title`,`message_text`" in query
    assert params == ("2026-W41", push.KIND, "u1", "甲", '["问题一"]',
                      1 if ok else 0, error, title, body)
    assert calls[1] == ("COMMIT", None)


def test_问题提醒发送成功失败均记录实际消息(monkeypatch):
    monkeypatch.setattr(push, "open_issues", lambda: [
        ("k1", {"resp": "甲", "status": "进行中"}),
        ("k2", {"resp": "乙", "status": "进行中"}),
    ])
    monkeypatch.setattr(push.roster_http, "fetch", lambda: make_roster(
        甲=(["u1"], True), 乙=(["u2"], True)))
    monkeypatch.setattr(push, "already_sent", lambda _week, _kind: set())
    sent, recorded = [], []
    monkeypatch.setattr(push, "record", lambda *args: recorded.append(args))

    class Notifier:
        configured = True

        def send_markdown(self, users, title, body):
            sent.append((users, title, body))
            if users == ["u1"]:
                raise RuntimeError("钉钉拒绝")

    monkeypatch.setattr(push, "WorkNotifier", Notifier)
    args = SimpleNamespace(refresh_roster=False, show_text=False, redirect=None,
                           limit=0, commit=True)
    with pytest.raises(SystemExit) as exc:
        push._run(args, "2026-W41")

    assert exc.value.code == 1
    assert {(row[2], row[5]) for row in recorded} == {("u1", False), ("u2", True)}
    assert [(row[7], row[8]) for row in recorded] == [(item[1], item[2]) for item in sent]
    assert all("### 问题闭环待办提醒" in row[8] for row in recorded)


def test_问题提醒预演与重定向不写台账(monkeypatch):
    monkeypatch.setattr(push, "open_issues", lambda: [
        ("k1", {"resp": "甲", "status": "进行中"}),
    ])
    monkeypatch.setattr(push.roster_http, "fetch", lambda: make_roster(甲=(["u1"], True)))
    monkeypatch.setattr(push, "already_sent", lambda _week, _kind: set())
    monkeypatch.setattr(push, "record", lambda *_args: pytest.fail("测试不应写推送台账"))
    calls = []

    class Notifier:
        configured = True

        def send_markdown(self, users, title, body):
            calls.append((users, title, body))

    monkeypatch.setattr(push, "WorkNotifier", Notifier)
    args = SimpleNamespace(refresh_roster=False, show_text=False, redirect=None,
                           limit=0, commit=False)
    push._run(args, "2026-W41")
    assert calls == []

    args.redirect = "test-user"
    args.commit = True
    push._run(args, "2026-W41")
    assert len(calls) == 1 and calls[0][0] == ["test-user"]


def test_测试kind不会挡住正式推送():
    """重定向测试写的是 issue-reminder-test。要是 already_sent 不按 kind 过滤，
    自己试一遍之后，正式那一轮会把真正该收的人当成「本周已发过」全跳掉。"""
    engine = pytest.importorskip("db.engine", reason="需要数据库")
    import json as _json
    week = "9999-W99"          # week 列是 VARCHAR(8)，和真实 ISO 周同宽
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO `board_push_log`(`week`,`kind`,`user_id`,`row_keys`,`ok`) "
                "VALUES(%s,%s,%s,%s,1)", (week, push.KIND_TEST, "u-x", _json.dumps([])))
        conn.commit()
        assert push.already_sent(week, push.KIND) == set(), "测试记录不该算进正式推送"
        assert push.already_sent(week, push.KIND_TEST) == {"u-x"}
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_push_log` WHERE `week` = %s", (week,))
        conn.commit()
        conn.close()
