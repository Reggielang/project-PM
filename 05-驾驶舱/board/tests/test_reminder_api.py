# -*- coding: utf-8 -*-
"""内部推送接口默认预演，正式发送需显式 commit。"""
import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import config
from api import routes_reminder
from api.main import app
from dingtalk.roster import Roster
from scripts import push_issue_reminder as push


def _headers():
    return {"X-API-Key": config.PM_API_KEY}


def test_推送接口需要内部凭证且默认预演(monkeypatch):
    commands = []

    def fake_run(command, **kwargs):
        commands.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, "预演结束，一条都没发。", "")

    monkeypatch.setattr(routes_reminder.subprocess, "run", fake_run)
    client = TestClient(app)
    assert client.post("/internal/issue-reminders", json={}).status_code == 403
    response = client.post("/internal/issue-reminders", json={"week": "2026-W41"}, headers=_headers())
    assert response.status_code == 200
    assert response.json() == {"week": "2026-W41", "committed": False,
                               "output": "预演结束，一条都没发。"}
    assert len(commands) == 1
    assert commands[0][0][-2:] == ["--week", "2026-W41"]
    assert "--commit" not in commands[0][0]
    assert commands[0][1]["cwd"] == routes_reminder.BOARD_ROOT


def test_明确指定commit才发送_同周任务占用返回409(monkeypatch):
    commands = []

    def fake_run(command, **_kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 75, "", "正在推送")

    monkeypatch.setattr(routes_reminder.subprocess, "run", fake_run)
    response = TestClient(app).post("/internal/issue-reminders",
                                    json={"commit": True, "week": "2026-W41"}, headers=_headers())
    assert response.status_code == 409
    assert commands[0][-1] == "--commit"


def test_推送接口拒绝无效周次(monkeypatch):
    monkeypatch.setattr(routes_reminder.subprocess, "run",
                        lambda *_args, **_kwargs: pytest.fail("无效周次不应执行任务"))
    response = TestClient(app).post("/internal/issue-reminders",
                                    json={"week": "2026-W99"}, headers=_headers())
    assert response.status_code == 422


def test_同周推送使用数据库锁且退出释放(monkeypatch):
    sql = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, query, params):
            sql.append((query, params))

        def fetchone(self):
            return {"ok": 1}

    class Conn:
        def cursor(self):
            return Cursor()

        def close(self):
            sql.append(("CLOSE", ()))

    monkeypatch.setattr(push.engine, "get_conn", lambda: Conn())
    with push.push_lock("2026-W41"):
        assert len(sql) == 1
    assert "GET_LOCK" in sql[0][0]
    assert "RELEASE_LOCK" in sql[1][0]
    assert sql[2][0] == "CLOSE"


def test_同周第二次推送拿不到锁就不发送(monkeypatch):
    closed = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, *_args):
            pass

        def fetchone(self):
            return {"ok": 0}

    class Conn:
        def cursor(self):
            return Cursor()

        def close(self):
            closed.append(True)

    monkeypatch.setattr(push.engine, "get_conn", lambda: Conn())
    with pytest.raises(push.PushBusy):
        with push.push_lock("2026-W41"):
            pytest.fail("未获得锁不应执行推送")
    assert closed == [True]


def test_有发送失败时任务以非零状态退出(monkeypatch):
    monkeypatch.setattr(push, "open_issues", lambda: [("k1", {"resp": "甲", "status": "进行中"})])
    monkeypatch.setattr(push.roster_http, "fetch", lambda: Roster(
        {"甲": {"ids": ["u1"], "depts": ["研究所"], "inside": True}}, 1.0))
    monkeypatch.setattr(push, "already_sent", lambda _week, _kind: set())
    monkeypatch.setattr(push, "record", lambda *_args: None)

    class FailingNotifier:
        configured = True

        def send_markdown(self, *_args):
            raise RuntimeError("钉钉拒绝")

    monkeypatch.setattr(push, "WorkNotifier", FailingNotifier)
    args = SimpleNamespace(refresh_roster=False, show_text=False, redirect=None, limit=0,
                           commit=True)
    with pytest.raises(SystemExit) as exc:
        push._run(args, "2026-W41")
    assert exc.value.code == 1


def test_月度提醒接口默认预演且需内部凭证(monkeypatch):
    commands = []

    def fake_run(command, **kwargs):
        commands.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, "预演结束，一条都没发。", "")

    monkeypatch.setattr(routes_reminder.subprocess, "run", fake_run)
    client = TestClient(app)
    assert client.post("/internal/project-inactivity-reminders", json={}).status_code == 403
    response = client.post("/internal/project-inactivity-reminders",
                           json={"month": "2026-09"}, headers=_headers())
    assert response.status_code == 200
    assert response.json()["committed"] is False
    assert commands[0][0][-2:] == ["--month", "2026-09"]
    assert "--commit" not in commands[0][0]


def test_月度提醒仅显式commit发送_拒绝无效月份(monkeypatch):
    commands = []

    def fake_run(command, **_kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "发送完成", "")

    monkeypatch.setattr(routes_reminder.subprocess, "run", fake_run)
    client = TestClient(app)
    assert client.post("/internal/project-inactivity-reminders",
                       json={"month": "2026-13"}, headers=_headers()).status_code == 422
    response = client.post("/internal/project-inactivity-reminders",
                           json={"month": "2026-09", "commit": True}, headers=_headers())
    assert response.status_code == 200
    assert commands[0][-1] == "--commit"
