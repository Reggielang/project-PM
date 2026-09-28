# -*- coding: utf-8 -*-
"""问题闭环周提醒的推送逻辑。

这些用例**一律不碰钉钉接口**：花名册用手造的 Roster，发送用假 transport。
漏打桩的话会真的往人手机上发工作通知——那是收不回来的，比"用例变慢"严重得多。
"""
from __future__ import annotations

import datetime as dt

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


def test_三种进兜底的原因各自说得清():
    r = make_roster(重名=(["a", "b"], True), 所外=(["c"], False))
    _direct, fallback = push.route(
        {"重名": [("k1", {})], "所外": [("k2", {})],
         "查无": [("k3", {})], push.NO_OWNER: [("k4", {})]}, r)
    why = {n: w for n, w, _ in fallback}
    assert "同名" in why["重名"]
    assert "研究所" in why["所外"]
    assert "查不到" in why["查无"]
    assert "没填" in why[push.NO_OWNER]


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

def test_一条失败不中断其余():
    n = WorkNotifier(agent_id="1", transport=lambda url, body: {"errcode": 0, "task_id": "t"})
    out = send_many(n, [(["u1"], "a", "b"), ([], "c", "d"), (["u2"], "e", "f")])
    assert [r["ok"] for r in out] == [True, False, True]


def test_钉钉拒绝时带上它给的说明():
    n = WorkNotifier(agent_id="1",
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
