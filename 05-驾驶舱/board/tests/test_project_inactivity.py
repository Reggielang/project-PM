# -*- coding: utf-8 -*-
"""月度未更新提醒：所有发送都用假钉钉客户端。"""
from __future__ import annotations

import datetime as dt

import pytest

from dingtalk.roster import Roster
from scripts import push_project_inactivity as push


def _roster(**people):
    return Roster({name: {"ids": ids, "depts": ["部门"], "inside": True}
                   for name, ids in people.items()}, 1.0)


def test_月初检查上月且跨年正确():
    assert push.previous_month(dt.date(2027, 1, 1)) == "2026-12"
    assert push.month_bounds("2026-12") == (dt.date(2026, 12, 1), dt.date(2027, 1, 1))
    with pytest.raises(ValueError):
        push.month_bounds("2026-13")


def test_项目任一业务台账写入即不提醒_财务不在查询范围():
    projects = [("P1", {"code": "P1", "owner": "甲"}),
                ("P2", {"code": "P2", "owner": "甲"}),
                ("P3", {"code": "P3", "owner": "乙"})]
    history = [
        {"dataset": "issues", "patch_before": None, "patch_after": '{"code":"P1"}'},
        {"dataset": "km_formula", "patch_before": {"code": "P3"}, "patch_after": None},
    ]
    assert [key for key, _row in push.inactive_projects(projects, history)] == ["P2"]
    assert "monthly" not in push.project_rules.UPDATE_TRACKED_DATASETS
    assert "cost" not in push.project_rules.UPDATE_TRACKED_DATASETS


def test_合并项目子代码的更新归到主项目():
    projects = [("CR287/CA288", {"code": "CR287/CA288"})]
    history = [{"patch_before": None, "patch_after": {"code": "CA288"}}]
    assert push.inactive_projects(projects, history) == []


def test_逐项目判断再按负责人汇总_同账号只发一条():
    rows = [("P1", {"code": "P1", "name": "一号", "owner": "甲"}),
            ("P2", {"code": "P2", "name": "二号", "owner": "甲、乙"})]
    owners, missing = push.group_by_owner(rows)
    batches, unresolved = push.batches_for(owners, _roster(甲=["u1"], 乙=["u2"]), "2026-09")
    assert not missing and not unresolved
    assert len(batches) == 2
    assert batches[0][0] == "u1" and batches[0][4] == ["P1", "P2"]
    assert "P1" in batches[0][2] and "P2" in batches[0][2]
    assert batches[1][0] == "u2" and batches[1][4] == ["P2"]


def test_同名多人不猜账号_交给代转收件人(monkeypatch):
    monkeypatch.setattr(push.config, "PUSH_FALLBACK_USER_IDS", ("pmo",))
    owners = {"重名": [("P1", {"code": "P1", "owner": "重名"})]}
    batches, unresolved = push.batches_for(owners, _roster(重名=["u1", "u2"]), "2026-09")
    assert batches[0][0] == "pmo"
    assert "负责人：重名" in batches[0][2]
    assert unresolved[0][1] == "同名多人"


def test_代转收件人也是项目负责人时仍只收一条(monkeypatch):
    monkeypatch.setattr(push.config, "PUSH_FALLBACK_USER_IDS", ("pmo",))
    owners = {"甲": [("P1", {"code": "P1"})], "重名": [("P2", {"code": "P2"})]}
    batches, _unresolved = push.batches_for(owners, _roster(甲=["pmo"], 重名=["u1", "u2"]), "2026-09")
    assert len(batches) == 1
    assert batches[0][4] == ["P1", "P2"]
    assert "负责人：重名" in batches[0][2]


def test_默认预演不构造钉钉发送器_成功过的月份不重发(monkeypatch, capsys):
    monkeypatch.setattr(push.engine, "fetch_dataset_rows_with_keys",
                        lambda _names: {"projects": [("P1", {"code": "P1", "owner": "甲"})]})
    monkeypatch.setattr(push, "history_in_month", lambda _month: [])
    monkeypatch.setattr(push.roster_http, "fetch", lambda: _roster(甲=["u1"]))
    monkeypatch.setattr(push, "already_sent", lambda _month, _kind: {"u1"})
    monkeypatch.setattr(push, "WorkNotifier", lambda: pytest.fail("预演不得发送钉钉通知"))
    monkeypatch.setattr(push, "record", lambda *_args: pytest.fail("预演不得写推送台账"))
    push.run("2026-09")
    output = capsys.readouterr().out
    assert "已成功发送 1 条" in output
    assert "预演结束，一条都没发" in output


def test_失败逐条记录并使任务失败_成功可重跑去重(monkeypatch):
    monkeypatch.setattr(push.engine, "fetch_dataset_rows_with_keys",
                        lambda _names: {"projects": [("P1", {"code": "P1", "owner": "甲"}),
                                                        ("P2", {"code": "P2", "owner": "乙"})]})
    monkeypatch.setattr(push, "history_in_month", lambda _month: [])
    monkeypatch.setattr(push.roster_http, "fetch", lambda: _roster(甲=["u1"], 乙=["u2"]))
    monkeypatch.setattr(push, "already_sent", lambda _month, _kind: set())
    results, sent = [], []
    monkeypatch.setattr(push, "record", lambda *args: results.append(args))

    class Notifier:
        configured = True

        def send_markdown(self, users, title, body):
            sent.append((users, title, body))
            if users == ["u1"]:
                raise RuntimeError("钉钉拒绝")

    monkeypatch.setattr(push, "WorkNotifier", Notifier)
    with pytest.raises(SystemExit) as exc:
        push.run("2026-09", commit=True)
    assert exc.value.code == 1
    assert [row[5] for row in results] == [False, True]
    assert [(row[7], row[8]) for row in results] == [(item[1], item[2]) for item in sent]

    monkeypatch.setattr(push, "already_sent", lambda _month, _kind: {"u2"})
    retry_sent = []

    class RetryingNotifier:
        configured = True

        def send_markdown(self, users, title, body):
            retry_sent.append((users, title, body))

    monkeypatch.setattr(push, "WorkNotifier", RetryingNotifier)
    push.run("2026-09", commit=True)
    assert [item[0] for item in retry_sent] == [["u1"]]
    assert results[-1][5] is True
    assert results[-1][7:] == retry_sent[0][1:]
