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


@pytest.mark.parametrize(("body", "expected"), [
    ({}, "2026-W42"),
    ({"week": "2026-W41"}, "2026-W41"),
    ({"week": "2026-W53"}, "2026-W53"),
])
def test_项目周提醒默认预演且需内部凭证(monkeypatch, body, expected):
    commands = []

    def fake_run(command, **kwargs):
        commands.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, "预演结束，一条都没发。", "")

    monkeypatch.setattr(routes_reminder.subprocess, "run", fake_run)
    monkeypatch.setattr(routes_reminder, "previous_week", lambda: "2026-W42")
    client = TestClient(app)
    assert client.post("/internal/project-inactivity-reminders", json={}).status_code == 403
    assert not commands
    response = client.post("/internal/project-inactivity-reminders", json=body, headers=_headers())
    assert response.status_code == 200
    assert response.json() == {"week": expected, "committed": False, "output": "预演结束，一条都没发。"}
    assert response.headers["Cache-Control"] == "no-store"
    assert commands[0][0][-2:] == ["--week", expected]
    assert commands[0][1]["cwd"] == routes_reminder.BOARD_ROOT
    assert "--commit" not in commands[0][0]


@pytest.mark.parametrize("body", [
    {"week": "2026-W00"}, {"week": "2026-W54"}, {"week": "2025-W53"},
    {"week": "2026-W1"}, {"week": ""}, {"week": "2026-09"},
    {"month": "2026-09"}, {"month": None},
    {"month": "2026-09", "week": "2026-W42"},
])
def test_项目周提醒拒绝非法周与旧月份且不执行(monkeypatch, body):
    monkeypatch.setattr(routes_reminder.subprocess, "run",
                        lambda *_args, **_kwargs: pytest.fail("非法参数不应启动子进程"))
    response = TestClient(app).post("/internal/project-inactivity-reminders",
                                    json=dict(body, commit=True), headers=_headers())
    assert response.status_code == 422
    if "month" in body:
        assert "month" in response.text and "week" in response.text


@pytest.mark.parametrize("body", [{"commit": True}, {"week": "2026-W41", "commit": True}])
def test_项目周提醒显式commit发送(monkeypatch, body):
    commands = []

    def fake_run(command, **_kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "发送完成", "")

    monkeypatch.setattr(routes_reminder.subprocess, "run", fake_run)
    monkeypatch.setattr(routes_reminder, "previous_week", lambda: "2026-W42")
    response = TestClient(app).post("/internal/project-inactivity-reminders",
                                    json=body, headers=_headers())
    assert response.status_code == 200
    assert response.json()["committed"] is True
    assert response.json()["week"] == body.get("week", "2026-W42")
    assert commands[0][-3:] == ["--week", body.get("week", "2026-W42"), "--commit"]


def test_项目周提醒任务占用返回409(monkeypatch):
    monkeypatch.setattr(routes_reminder.subprocess, "run",
                        lambda command, **_kwargs: subprocess.CompletedProcess(command, 75, "", "占用"))
    response = TestClient(app).post("/internal/project-inactivity-reminders",
                                    json={"week": "2026-W42", "commit": True}, headers=_headers())
    assert response.status_code == 409


def test_问题提醒默认仍使用当前周(monkeypatch):
    commands = []

    def fake_run(command, **_kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "预演", "")

    monkeypatch.setattr(routes_reminder.subprocess, "run", fake_run)
    monkeypatch.setattr(routes_reminder, "week_id", lambda: "2026-W43")
    monkeypatch.setattr(routes_reminder, "previous_week", lambda: "2026-W42")
    response = TestClient(app).post("/internal/issue-reminders", json={}, headers=_headers())
    assert response.json()["week"] == "2026-W43"
    assert commands[0][-2:] == ["--week", "2026-W43"]



@pytest.mark.parametrize("body", [{}, {"commit": True}])
def test_km_weekly_notification_auth_default_preview_and_child_period(monkeypatch, body):
    import json
    calls = []
    payload = {"week": "2026-W46", "checked_week": "2026-W45",
               "deadline": "2026-11-15T23:59:00+08:00", "committed": body.get("commit", False),
               "output": "项目 P1：必须本周内更新"}

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, json.dumps(payload, ensure_ascii=False), "")

    monkeypatch.setattr(routes_reminder.subprocess, "run", fake_run)
    client = TestClient(app)
    url = "/internal/km-weekly-update-reminders"
    denied = client.post(url, json=body)
    assert denied.status_code == 403 and "P1" not in denied.text and not calls
    response = client.post(url, json=body, headers=_headers())
    assert response.status_code == 200 and response.json() == payload
    assert response.headers["Cache-Control"] == "no-store"
    command, kwargs = calls[0]
    assert command[1] == "scripts/push_km_weekly_update.py"
    assert ("--commit" in command) == body.get("commit", False)
    assert kwargs["cwd"] == routes_reminder.BOARD_ROOT and kwargs["timeout"] == 900


def test_km_weekly_notification_no_internal_key_does_not_execute(monkeypatch):
    monkeypatch.setattr(config, "PM_API_KEY", "")
    monkeypatch.setattr(routes_reminder.subprocess, "run", lambda *_a, **_k: pytest.fail("不应启动任务"))
    response = TestClient(app).post("/internal/km-weekly-update-reminders", json={"commit": True}, headers={"X-API-Key": "x"})
    assert response.status_code == 503


@pytest.mark.parametrize("body", [{"week": "2026-W45"}, {"month": "2026-09"},
                                  {"deadline": "2030-01-01"}, {"commit": "true"}, {"commit": 1}])
def test_km_weekly_notification_rejects_overrides_and_non_boolean_commit(monkeypatch, body):
    monkeypatch.setattr(routes_reminder.subprocess, "run", lambda *_a, **_k: pytest.fail("不应启动任务"))
    response = TestClient(app).post("/internal/km-weekly-update-reminders", json=body, headers=_headers())
    assert response.status_code == 422


@pytest.mark.parametrize("exit_code,output,status", [(75, "", 409), (1, "发送失败", 500),
                                                     (0, "not-json", 500), (0, "[]", 500), (0, "{}", 500)])
def test_km_weekly_notification_maps_failure_busy_and_bad_results(monkeypatch, exit_code, output, status):
    monkeypatch.setattr(routes_reminder.subprocess, "run",
                        lambda command, **_k: subprocess.CompletedProcess(command, exit_code, output, "失败详情"))
    response = TestClient(app).post("/internal/km-weekly-update-reminders", json={"commit": True}, headers=_headers())
    assert response.status_code == status


def test_km_weekly_notification_timeout(monkeypatch):
    def fail(command, **_kwargs): raise subprocess.TimeoutExpired(command, 900)
    monkeypatch.setattr(routes_reminder.subprocess, "run", fail)
    response = TestClient(app).post("/internal/km-weekly-update-reminders", json={}, headers=_headers())
    assert response.status_code == 504
