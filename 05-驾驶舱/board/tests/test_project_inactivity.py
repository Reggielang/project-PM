# -*- coding: utf-8 -*-
"""周度未更新提醒：所有发送都用假钉钉客户端。"""
from __future__ import annotations

import datetime as dt

import pytest

from dingtalk.roster import Roster
from scripts import push_project_inactivity as push


def _roster(**people):
    return Roster({name: {"ids": ids, "depts": ["部门"], "inside": True}
                   for name, ids in people.items()}, 1.0)


@pytest.mark.parametrize(("today", "expected"), [
    (dt.date(2026, 10, 19), "2026-W42"),
    (dt.date(2026, 10, 21), "2026-W42"),
    (dt.date(2027, 1, 4), "2026-W53"),
    (dt.date(2027, 1, 1), "2026-W52"),
])
def test_默认上一自然周与跨年(today, expected):
    assert push.previous_week(today) == expected


def test_默认日期使用北京时间而非UTC(monkeypatch):
    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            assert tz == dt.timezone(dt.timedelta(hours=8))
            return cls(2026, 10, 18, 16, 30, tzinfo=dt.timezone.utc).astimezone(tz)

    monkeypatch.setattr(push.dt, "datetime", Clock)
    assert push.previous_week() == "2026-W42"


@pytest.mark.parametrize(("week", "start", "end"), [
    ("2026-W42", dt.date(2026, 10, 12), dt.date(2026, 10, 19)),
    ("2026-W53", dt.date(2026, 12, 28), dt.date(2027, 1, 4)),
    ("2027-W01", dt.date(2027, 1, 4), dt.date(2027, 1, 11)),
])
def test_周界为周一至下周一(week, start, end):
    assert push.week_bounds(week) == (start, end)


@pytest.mark.parametrize("week", ["2026-W00", "2026-W54", "2025-W53",
                                  "2026-W1", "2026-09", "", "0000-W01"])
def test_非法周拒绝执行(week):
    with pytest.raises(ValueError, match="YYYY-Www"):
        push.week_bounds(week)


def test_历史查询周界与业务范围_本周补填不算上周(monkeypatch):
    cases = [
        ("before", "issues", dt.datetime(2026, 10, 11, 23, 59, 59)),
        ("start", "issues", dt.datetime(2026, 10, 12)),
        ("sunday", "km_formula", dt.datetime(2026, 10, 18, 23, 59, 59)),
        ("end", "issues", dt.datetime(2026, 10, 19)),
        ("current", "issues", dt.datetime(2026, 10, 19, 9)),
        ("finance", "weekly", dt.datetime(2026, 10, 14)),
        ("profile", "km_formula_profile", dt.datetime(2026, 10, 14)),
        ("attachment", "km_attachment", dt.datetime(2026, 10, 14)),
    ]
    closed = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, sql, params):
            plain = sql.replace(chr(96), "")
            assert "WHERE created_at >= %s AND created_at < %s" in plain
            assert "AND dataset IN (" in plain
            start, end, *datasets = params
            assert (start, end) == (dt.date(2026, 10, 12), dt.date(2026, 10, 19))
            assert set(datasets) == push.project_rules.UPDATE_TRACKED_DATASETS
            self.rows = [
                {"dataset": dataset, "patch_before": {"code": key}, "patch_after": {"code": key}}
                for key, dataset, created in cases
                if start <= created.date() < end and dataset in datasets
            ]

        def fetchall(self):
            return self.rows

    class Conn:
        def cursor(self):
            return Cursor()

        def close(self):
            closed.append(True)

    monkeypatch.setattr(push.engine, "get_conn", Conn)
    history = push.history_in_week("2026-W42")
    projects = [(key, {"code": key}) for key, _dataset, _created in cases]
    assert {key for key, _row in push.inactive_projects(projects, history)} == {
        "before", "end", "current", "finance", "profile", "attachment"}
    assert closed == [True]


def test_业务范围保持且重复内容写入仍排除项目():
    assert push.project_rules.UPDATE_TRACKED_DATASETS == {
        "projects", "tasks", "goals", "nodes", "issues", "risks", "deviation",
        *push.project_rules.KM_DATASETS,
    }
    for dataset in ["km_formula_profile", "km_stability_limit", "km_stability_point",
                    "km_stability_analysis", "km_fda_info", "km_attachment", "weekly", "cost"]:
        assert dataset not in push.project_rules.UPDATE_TRACKED_DATASETS
    row = {"code": "P1", "status": "same"}
    assert push.inactive_projects([("P1", row)], [
        {"dataset": "issues", "patch_before": row, "patch_after": row},
    ]) == []


def test_项目任一业务台账写入即不提醒_财务不在查询范围():
    projects = [("P1", {"code": "P1", "owner": "甲"}),
                ("P2", {"code": "P2", "owner": "甲"}),
                ("P3", {"code": "P3", "owner": "乙"})]
    history = [
        {"dataset": "issues", "patch_before": None, "patch_after": '{"code":"P1"}'},
        {"dataset": "km_formula", "patch_before": {"code": "P3"}, "patch_after": None},
    ]
    assert [key for key, _row in push.inactive_projects(projects, history)] == ["P2"]
    assert "weekly" not in push.project_rules.UPDATE_TRACKED_DATASETS
    assert "cost" not in push.project_rules.UPDATE_TRACKED_DATASETS


def test_合并项目子代码的更新归到主项目():
    projects = [("CR287/CA288", {"code": "CR287/CA288"})]
    history = [{"patch_before": None, "patch_after": {"code": "CA288"}}]
    assert push.inactive_projects(projects, history) == []


def test_逐项目判断再按负责人汇总_同账号只发一条():
    rows = [("P1", {"code": "P1", "name": "一号", "owner": "甲"}),
            ("P2", {"code": "P2", "name": "二号", "owner": "甲、乙"})]
    owners, missing = push.group_by_owner(rows)
    batches, unresolved = push.batches_for(owners, _roster(甲=["u1"], 乙=["u2"]), "2026-W42")
    assert not missing and not unresolved
    assert len(batches) == 2
    assert batches[0][0] == "u1" and batches[0][4] == ["P1", "P2"]
    assert "P1" in batches[0][2] and "P2" in batches[0][2]
    assert batches[1][0] == "u2" and batches[1][4] == ["P2"]


def test_同名多人不猜账号_交给代转收件人(monkeypatch):
    monkeypatch.setattr(push.config, "PUSH_FALLBACK_USER_IDS", ("pmo",))
    owners = {"重名": [("P1", {"code": "P1", "owner": "重名"})]}
    batches, unresolved = push.batches_for(owners, _roster(重名=["u1", "u2"]), "2026-W42")
    assert batches[0][0] == "pmo"
    assert "负责人：重名" in batches[0][2]
    assert unresolved[0][1] == "同名多人"


def test_代转收件人也是项目负责人时仍只收一条(monkeypatch):
    monkeypatch.setattr(push.config, "PUSH_FALLBACK_USER_IDS", ("pmo",))
    owners = {"甲": [("P1", {"code": "P1"})], "重名": [("P2", {"code": "P2"})]}
    batches, _unresolved = push.batches_for(owners, _roster(甲=["pmo"], 重名=["u1", "u2"]), "2026-W42")
    assert len(batches) == 1
    assert batches[0][4] == ["P1", "P2"]
    assert "负责人：重名" in batches[0][2]


def test_默认预演不构造钉钉发送器_成功过的周次不重发(monkeypatch, capsys):
    monkeypatch.setattr(push.engine, "fetch_dataset_rows_with_keys",
                        lambda _names: {"projects": [("P1", {"code": "P1", "owner": "甲"})]})
    monkeypatch.setattr(push, "history_in_week", lambda _week: [])
    monkeypatch.setattr(push.roster_http, "fetch", lambda: _roster(甲=["u1"]))
    monkeypatch.setattr(push, "already_sent", lambda _week, _kind: {"u1"})
    monkeypatch.setattr(push, "WorkNotifier", lambda: pytest.fail("预演不得发送钉钉通知"))
    monkeypatch.setattr(push, "record", lambda *_args: pytest.fail("预演不得写推送台账"))
    push.run("2026-W42")
    output = capsys.readouterr().out
    assert "已成功发送 1 条" in output
    assert "预演结束，一条都没发" in output


def test_失败逐条记录并使任务失败_成功可重跑去重(monkeypatch):
    monkeypatch.setattr(push.engine, "fetch_dataset_rows_with_keys",
                        lambda _names: {"projects": [("P1", {"code": "P1", "owner": "甲"}),
                                                        ("P2", {"code": "P2", "owner": "乙"})]})
    monkeypatch.setattr(push, "history_in_week", lambda _week: [])
    monkeypatch.setattr(push.roster_http, "fetch", lambda: _roster(甲=["u1"], 乙=["u2"]))
    monkeypatch.setattr(push, "already_sent", lambda _week, _kind: set())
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
        push.run("2026-W42", commit=True)
    assert exc.value.code == 1
    assert [row[5] for row in results] == [False, True]
    assert all(row[:2] == ("2026-W42", push.KIND) for row in results)
    assert [(row[7], row[8]) for row in results] == [(item[1], item[2]) for item in sent]

    monkeypatch.setattr(push, "already_sent", lambda _week, _kind: {"u2"})
    retry_sent = []

    class RetryingNotifier:
        configured = True

        def send_markdown(self, users, title, body):
            retry_sent.append((users, title, body))

    monkeypatch.setattr(push, "WorkNotifier", RetryingNotifier)
    push.run("2026-W42", commit=True)
    assert [item[0] for item in retry_sent] == [["u1"]]
    assert results[-1][5] is True
    assert results[-1][7:] == retry_sent[0][1:]


@pytest.fixture
def runtime(monkeypatch):
    from types import SimpleNamespace

    state = SimpleNamespace(logs=[], sent=[], locks=set(), events=[], notifier_count=0)

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, sql, params):
            plain = sql.replace(chr(96), "")
            if "GET_LOCK" in plain:
                name = params[0]
                acquired = name not in state.locks
                if acquired:
                    state.locks.add(name)
                state.events.append(("acquire", name, acquired))
                self.one = {"ok": int(acquired)}
            elif "RELEASE_LOCK" in plain:
                state.locks.remove(params[0])
                state.events.append(("release", params[0]))
            elif plain.startswith("SELECT user_id FROM board_push_log"):
                assert "WHERE week = %s AND kind = %s AND ok = 1" in plain
                week, kind = params
                state.events.append(("sent_query", week, bool(state.locks)))
                self.rows = [{"user_id": row[2]} for row in state.logs
                             if row[0] == week and row[1] == kind and row[5] == 1]
            elif plain.startswith("INSERT INTO board_push_log"):
                state.logs.append(params)
            else:
                pytest.fail("Unexpected SQL: " + plain)

        def fetchone(self):
            return self.one

        def fetchall(self):
            return self.rows

    class Conn:
        def cursor(self):
            return Cursor()

        def commit(self):
            pass

        def rollback(self):
            pytest.fail("Unexpected rollback")

        def close(self):
            pass

    class Notifier:
        configured = True

        def __init__(self):
            state.notifier_count += 1

        def send_markdown(self, users, title, body):
            state.events.append(("send", bool(state.locks)))
            state.sent.append((users, title, body))

    monkeypatch.setattr(push.engine, "get_conn", Conn)
    monkeypatch.setattr(push.engine, "fetch_dataset_rows_with_keys",
                        lambda _names: {"projects": [("P1", {"code": "P1", "name": "一号", "owner": "甲"}),
                                                    ("P2", {"code": "P2", "owner": ""})]})
    monkeypatch.setattr(push, "history_in_week", lambda _week: [])
    monkeypatch.setattr(push.roster_http, "fetch", lambda: _roster(甲=["u1"]))
    monkeypatch.setattr(push, "WorkNotifier", Notifier)
    monkeypatch.setattr(push.config, "PUSH_BOARD_URL", "https://board.example.test")
    monkeypatch.setattr(push, "previous_week", lambda: "2026-W42")
    return state


def test_按检查周成功去重_跨周补跑与新周_旧月和问题记录不干扰(monkeypatch, runtime):
    runtime.logs.extend([
        ("2026-09", push.KIND, "u1", "甲", '["P1"]', 1, None, "旧月标题", "旧月正文"),
        ("2026-W42", "issue-reminder", "u1", "甲", '["I1"]', 1, None, "问题标题", "问题正文"),
    ])
    old = list(runtime.logs)
    monkeypatch.setattr(push.sys, "argv", ["push_project_inactivity.py", "--commit"])
    push.main()
    push.main()
    assert len(runtime.sent) == 1

    monkeypatch.setattr(push, "previous_week", lambda: "2026-W43")
    monkeypatch.setattr(push.sys, "argv",
                        ["push_project_inactivity.py", "--commit", "--week", "2026-W42"])
    push.main()
    assert len(runtime.sent) == 1

    monkeypatch.setattr(push.sys, "argv", ["push_project_inactivity.py", "--commit"])
    push.main()
    assert len(runtime.sent) == 2
    assert runtime.logs[:2] == old
    assert [row[0] for row in runtime.logs[2:]] == ["2026-W42", "2026-W43"]
    for log, (users, title, body) in zip(runtime.logs[2:], runtime.sent):
        assert log[1:3] == (push.KIND, users[0])
        assert log[7:] == (title, body)
        assert "P1" in body and "一号" in body and "P2" not in body
        assert "https://board.example.test" in body
    assert "2026-W42（2026-10-12 至 2026-10-18）" in runtime.sent[0][1]
    assert "2026-W43（2026-10-19 至 2026-10-25）" in runtime.sent[1][2]
    assert all(event[2] for event in runtime.events if event[0] == "sent_query")
    assert all(event[1] for event in runtime.events if event[0] == "send")
    assert not runtime.locks


def test_CLI默认预演显示检查日期且不发送不写日志(monkeypatch, capsys, runtime):
    monkeypatch.setattr(push.sys, "argv", ["push_project_inactivity.py", "--show-text"])
    push.main()
    output = capsys.readouterr().out
    assert "2026-W42（2026-10-12 至 2026-10-18）" in output
    assert "消息正文样例" in output
    assert "未填负责人项目：P2" in output
    assert runtime.notifier_count == 0
    assert not runtime.sent and not runtime.logs
    assert not any(event[0] == "acquire" for event in runtime.events)


def test_CLI指定历史周_问题锁与项目锁隔离_异常释放锁(monkeypatch, runtime):
    from scripts import push_issue_reminder as issue_push

    monkeypatch.setattr(push.sys, "argv",
                        ["push_project_inactivity.py", "--week", "2026-W42", "--commit"])
    with issue_push.push_lock("2026-W42"):
        push.main()
    names = [event[1] for event in runtime.events if event[0] == "acquire"]
    assert names == ["pm_board_issue_reminder:2026-W42",
                     "pm_board_issue_reminder:project-inactivity:2026-W42"]
    assert len(runtime.sent) == 1
    assert not runtime.locks

    def fail(*_args):
        raise RuntimeError("模拟任务异常")

    monkeypatch.setattr(push, "run", fail)
    with pytest.raises(RuntimeError, match="模拟任务异常"):
        push.main()
    assert not runtime.locks


def test_项目同周任务占用不查名单不发送(monkeypatch, runtime):
    runtime.locks.add("pm_board_issue_reminder:project-inactivity:2026-W42")
    monkeypatch.setattr(push.sys, "argv", ["push_project_inactivity.py", "--commit"])
    monkeypatch.setattr(push, "run", lambda *_args: pytest.fail("占用时不得执行任务"))
    with pytest.raises(push.PushBusy):
        push.main()
    assert not runtime.sent and not runtime.logs
    assert len(runtime.events) == 1 and runtime.events[0][2] is False


@pytest.mark.parametrize("args", [
    ["--week", "2025-W53"], ["--week", "2026-W00"], ["--week", ""],
    ["--month", "2026-09"], ["--month", "2026-09", "--week", "2026-W42"],
])
def test_CLI非法周期在查库前报错(monkeypatch, args):
    monkeypatch.setattr(push.sys, "argv", ["push_project_inactivity.py", "--commit", *args])
    monkeypatch.setattr(push.engine, "get_conn", lambda: pytest.fail("非法参数不得查库"))
    monkeypatch.setattr(push, "run", lambda *_args: pytest.fail("非法参数不得执行"))
    with pytest.raises(SystemExit) as exc:
        push.main()
    assert exc.value.code == 2


def test_CLI任务占用退出码为75():
    import subprocess
    import sys
    from pathlib import Path

    board = Path(__file__).resolve().parents[1]
    code = """
import runpy
import sys
from scripts import push_issue_reminder as issue

def busy(week):
    assert week == "project-inactivity:2026-W42"
    raise issue.PushBusy("task busy")

issue.push_lock = busy
sys.argv = ["scripts/push_project_inactivity.py", "--week", "2026-W42", "--commit"]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
    result = subprocess.run([sys.executable, "-c", code], cwd=board,
                            capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert result.returncode == 75
    assert "task busy" in result.stderr
