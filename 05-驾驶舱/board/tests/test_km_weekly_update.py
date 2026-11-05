# -*- coding: utf-8 -*-
"""关键指标周通知：真实预警规则，假数据库和假钉钉发送器。"""
import datetime as dt

import pytest


@pytest.mark.parametrize("instant,week,checked,deadline", [
    ("2026-11-09T10:30:00+08:00", "2026-W46", "2026-W45", "2026-11-15T23:59:00+08:00"),
    ("2026-11-05T14:00:00+08:00", "2026-W45", "2026-W44", "2026-11-08T23:59:00+08:00"),
    ("2027-01-06T10:00:00+08:00", "2027-W01", "2026-W53", "2027-01-10T23:59:00+08:00"),
    ("2026-11-08T16:00:00+00:00", "2026-W46", "2026-W45", "2026-11-15T23:59:00+08:00"),
])
def test_period_uses_beijing_week_and_sunday_deadline(instant, week, checked, deadline):
    from scripts import push_km_weekly_update as push

    result = push.period(dt.datetime.fromisoformat(instant))
    assert result["week"] == week
    assert result["checked_week"] == checked
    assert result["deadline"] == deadline
    assert result["week_start"] - result["check_start"] == dt.timedelta(days=7)


from scripts import push_km_weekly_update as push


NOW = dt.datetime(2026, 11, 9, 10, 30, tzinfo=dt.timezone(dt.timedelta(hours=8)))


def project(code="P1", owner="甲"):
    return {"code": code, "name": "项目" + code, "owner": owner}


def test_candidates_keep_only_active_alert_rows_and_match_each_history_identity():
    rows = {"km_formula": [
        ("a", {"code": "P1", "name": "已更新", "status": "进行中", "finish": "2020-01-01"}),
        ("b", {"code": "P1", "name": "待补日期", "status": "进行中"}),
        ("done", {"code": "P1", "name": "完成", "status": "已完成", "finish": "2020-01-01"}),
        ("na", {"code": "P1", "name": "不适用", "status": "不适用"}),
        ("quiet", {"code": "P1", "name": "远期", "finish": "2030-01-01"}),
    ], "km_dossier": [("b", {"code": "P1", "section": "资料", "due": "2020-01-01"})]}
    history = [{"dataset": "km_formula", "row_key": "a"},
               {"dataset": "km_dossier", "row_key": "b"},
               {"dataset": "goals", "row_key": "b"},
               {"dataset": "km_attachment", "row_key": "b"}]
    items, orphan = push.candidates([project(), project("EMPTY")], rows, history, NOW.date())
    assert [x["identity"] for x in items] == ["km_formula|b"]
    assert items[0]["level"] == "gray"
    assert orphan == []


@pytest.mark.parametrize("dataset,row", [
    ("km_dossier", {"section": "资料", "status": "已定稿", "due": "2020-01-01"}),
    ("km_device", {"file": "验证", "actual": "2026-11-01", "plan": "2020-01-01"}),
    ("km_pv", {"batch_no": "批次", "finish": "2026-11-01", "start": "2020-01-01"}),
    ("km_bottleneck", {"title": "瓶颈", "status": "已解决", "deadline": "2020-01-01"}),
])
def test_completed_execution_items_do_not_notify(dataset, row):
    items, orphan = push.candidates([project()], {dataset: [("k", {"code": "P1", **row})]}, [], NOW.date())
    assert items == orphan == []


def test_fulfilled_delivery_keeps_independent_stall_and_reference_expiry():
    rows = {
        "km_equipment": [("eq", {"code": "P1", "name": "设备", "need_date": "2020-01-01",
                                  "steps": ["2026-01-01"] * 10 + ["", ""]})],
        "km_ref": [("ref", {"code": "P1", "batch_no": "批次", "sug_arrival": "2020-01-01",
                              "exp_date": "2020-01-01", "steps": ["2026-01-01"] * 10})],
    }
    items, _ = push.candidates([project()], rows, [], NOW.date())
    assert len(items) == 2
    titles = "；".join(r["title"] for x in items for r in x["reasons"])
    assert "停滞" in titles and "有效期" in titles
    assert "已过需求" not in titles and "已过建议到货" not in titles


def test_aliases_keep_child_code_and_orphan_is_not_assigned():
    rows = {"km_formula": [("a", {"code": "CA288", "name": "研究"}),
                            ("b", {"code": "UNKNOWN", "name": "未知"})]}
    items, orphan = push.candidates([project("CR287/CA288", "甲、乙")], rows, [], NOW.date())
    assert items[0]["code"] == "CA288"
    assert items[0]["projects"][0]["code"] == "CR287/CA288"
    assert [x["code"] for x in orphan] == ["UNKNOWN"]


def test_same_row_merges_date_and_chain_reasons_once():
    rows = {"km_equipment": [("eq", {"code": "P1", "name": "设备", "need_date": "2020-01-01",
                                     "promise_date": "2020-01-01", "steps": ["2026-01-01"] + [""] * 11})]}
    items, _ = push.candidates([project()], rows, [], NOW.date())
    assert len(items) == 1
    assert len(items[0]["reasons"]) >= 3


@pytest.mark.parametrize("fail", [False, True])
def test_read_snapshot_is_read_only_uses_physical_project_code_and_closes(monkeypatch, fail):
    import json
    from types import SimpleNamespace

    state = SimpleNamespace(sql=[], rolled_back=False, closed=False)
    history = [
        ("km_formula", "old", dt.datetime(2026, 11, 1, 23, 59, 59)),
        ("km_formula", "start", dt.datetime(2026, 11, 2)),
        ("km_formula", "week_start", dt.datetime(2026, 11, 9)),
        ("km_formula", "now", dt.datetime(2026, 11, 9, 10, 30)),
        ("km_formula", "future", dt.datetime(2026, 11, 9, 10, 31)),
        ("goals", "excluded", dt.datetime(2026, 11, 8)),
    ]

    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def execute(self, sql, params=()):
            state.sql.append((sql, params))
            if sql.startswith("START TRANSACTION"):
                self.rows = []
            elif "board_dataset_rows" in sql:
                if fail: raise RuntimeError("read failed")
                assert "deleted_at IS NULL" in sql.replace("`", "")
                self.rows = [{"payload": json.dumps(project())}]
            elif "board_row_history" in sql:
                start, end, *datasets = params
                start = dt.datetime.combine(start, dt.time())
                self.rows = [{"dataset": d, "row_key": k} for d, k, when in history
                             if start <= when <= end and d in datasets]
            elif "board_km_mat`" in sql:
                self.rows = [{"row_key": "mat", "project_code": "P1", "code": "SM1", "name": "物料"}]
            else:
                assert "deleted_at IS NULL" in sql.replace("`", "")
                self.rows = []
        def fetchall(self): return self.rows

    class Connection:
        def cursor(self): return Cursor()
        def rollback(self): state.rolled_back = True
        def close(self): state.closed = True

    monkeypatch.setattr(push.engine, "get_conn", Connection)
    if fail:
        with pytest.raises(RuntimeError, match="read failed"):
            push.read_snapshot(push.period(NOW))
    else:
        projects, rows, records = push.read_snapshot(push.period(NOW))
        assert projects == [project()]
        assert rows["km_material"][0][1]["code"] == "P1"
        assert {r["row_key"] for r in records} == {"start", "week_start", "now"}
        assert len([q for q, _ in state.sql if "FROM `board_km_" in q]) == 14
    assert "READ ONLY" in state.sql[0][0] and "CONSISTENT SNAPSHOT" in state.sql[0][0]
    assert not any(q.startswith(("INSERT", "UPDATE", "DELETE", "ALTER")) for q, _ in state.sql)
    assert state.rolled_back and state.closed



def roster(**people):
    from dingtalk.roster import Roster
    return Roster({name: {"ids": ids, "depts": ["研究所"], "inside": True}
                   for name, ids in people.items()}, 1.0)


def test_batches_merge_accounts_and_forward_unresolved_without_duplicate_rows(monkeypatch):
    monkeypatch.setattr(push.config, "PUSH_FALLBACK_USER_IDS", ["forward"])
    monkeypatch.setattr(push.config, "PUSH_BOARD_URL", "https://board.example.test")
    rows = {"km_formula": [("a", {"code": "P1", "name": "研究"}),
                            ("b", {"code": "P2", "name": "第二项"}),
                            ("c", {"code": "P3", "name": "未填负责人"})]}
    items, _ = push.candidates([project("P1", "甲、别名、未知"), project("P2", "甲"), project("P3", "")],
                               rows, [], NOW.date())
    batches, missing, unresolved = push.batches_for(items, roster(甲=["u1"], 别名=["u1"]), push.period(NOW))
    by_id = {b["user_id"]: b for b in batches}
    assert set(by_id) == {"u1", "forward"}
    assert by_id["u1"]["keys"] == ["km_formula|a", "km_formula|b"]
    assert by_id["forward"]["keys"] == ["km_formula|a"]
    assert missing == ["P3"]
    assert unresolved == [("未知", "花名册未找到")]
    body = by_id["u1"]["text"]
    assert "2026-W45" in body and "2026-W46" in body
    assert "2026-11-15" in body and "23:59" in body and "必须" in body
    assert "https://board.example.test" in body and "P1" in body and "P2" in body
    assert "未知" in by_id["forward"]["text"]
    assert "兜底" not in by_id["forward"]["text"]


def test_joint_owners_receive_same_item_and_missing_fallback_stops(monkeypatch):
    rows = {"km_formula": [("a", {"code": "P1", "name": "研究"})]}
    items, _ = push.candidates([project(owner="甲、乙")], rows, [], NOW.date())
    batches, _, _ = push.batches_for(items, roster(甲=["u1"], 乙=["u2"]), push.period(NOW))
    assert [b["keys"] for b in batches] == [["km_formula|a"], ["km_formula|a"]]
    monkeypatch.setattr(push.config, "PUSH_FALLBACK_USER_IDS", [])
    with pytest.raises(ValueError, match="代转"):
        push.batches_for(items, roster(甲=["u1"], 乙=["a", "b"]), push.period(NOW))


@pytest.fixture
def runtime(monkeypatch):
    from types import SimpleNamespace

    state = SimpleNamespace(logs=[], sent=[], locks=set(), history=[], reads=0, notifiers=0,
                            failing=set(), fail_record=False, events=[])
    state.projects = [project("P1", "甲"), project("P2", "乙")]
    state.rows = {"km_formula": [("a", {"code": "P1", "name": "研究甲"}),
                                 ("b", {"code": "P2", "name": "研究乙"})]}

    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def execute(self, sql, params):
            plain = sql.replace("`", "")
            if "GET_LOCK" in plain:
                acquired = params[0] not in state.locks
                if acquired: state.locks.add(params[0])
                self.one = {"ok": int(acquired)}
            elif "RELEASE_LOCK" in plain:
                state.locks.remove(params[0])
            elif plain.startswith("SELECT user_id FROM board_push_log"):
                week, kind = params
                state.events.append(("already_sent", bool(state.locks)))
                self.rows = [{"user_id": r[2]} for r in state.logs if r[0] == week and r[1] == kind and r[5]]
            elif plain.startswith("INSERT INTO board_push_log"):
                if state.fail_record: raise RuntimeError("database unavailable")
                state.logs.append(params)
            else:
                pytest.fail("Unexpected SQL: " + plain)
        def fetchone(self): return self.one
        def fetchall(self): return self.rows

    class Connection:
        def cursor(self): return Cursor()
        def commit(self): pass
        def rollback(self): pass
        def close(self): pass

    class Notifier:
        configured = True
        def __init__(self): state.notifiers += 1
        def send_markdown(self, users, title, text):
            assert state.locks
            state.sent.append((users, title, text))
            if users[0] in state.failing: raise RuntimeError("模拟拒绝")

    def snapshot(_window):
        state.reads += 1
        return state.projects, state.rows, state.history

    monkeypatch.setattr(push, "read_snapshot", snapshot)
    monkeypatch.setattr(push.engine, "get_conn", Connection)
    monkeypatch.setattr(push, "WorkNotifier", Notifier)
    monkeypatch.setattr(push.roster_http, "fetch", lambda: roster(甲=["u1"], 乙=["u2"]))
    monkeypatch.setattr(push, "period", lambda: period_for_test(NOW))
    monkeypatch.setattr(push.config, "PUSH_BOARD_URL", "https://board.example.test")
    return state


period_for_test = push.period


def test_preview_formal_send_and_rerun_keep_original_messages_and_independent_week(runtime, monkeypatch):
    runtime.logs.append(("2026-W46", "project-inactivity", "u1", "旧记录", '[]', 1, None, "旧标题", "旧正文"))
    result, code = push.execute(show_text=True)
    assert code == 0 and result["committed"] is False
    assert "km_formula|a" in result["output"] and "研究甲" in result["output"]
    assert "预演结束" in result["output"] and "消息正文" in result["output"]
    assert runtime.notifiers == 0 and not runtime.sent and len(runtime.logs) == 1
    runtime.events.clear()
    result, code = push.execute(commit=True)
    assert code == 0 and result["week"] == "2026-W46"
    assert len(runtime.sent) == 2 and len(runtime.logs) == 3
    for record, (users, title, text) in zip(runtime.logs[1:], runtime.sent):
        assert record[:3] == ("2026-W46", push.KIND, users[0])
        assert record[7:] == (title, text)
        assert "2026-11-15" in text and "23:59" in text
    push.execute(commit=True)
    assert len(runtime.sent) == 2 and runtime.notifiers == 1
    monkeypatch.setattr(push, "period", lambda: period_for_test(NOW + dt.timedelta(days=7)))
    result, code = push.execute(commit=True)
    assert len(runtime.sent) == 4 and result["week"] == "2026-W47"
    assert "2026-11-22" in result["output"]
    assert not runtime.locks
    assert all(held for event, held in runtime.events if event == "already_sent")


def test_partial_failure_retries_only_pending_and_stops_after_new_update(runtime):
    runtime.failing.add("u1")
    result, code = push.execute(commit=True)
    assert code == 1 and len(runtime.sent) == 2
    assert [r[5] for r in runtime.logs] == [0, 1]
    assert runtime.logs[0][7:] == runtime.sent[0][1:]
    runtime.failing.clear()
    runtime.history = [{"dataset": "km_formula", "row_key": "a"}]
    result, code = push.execute(commit=True)
    assert code == 0 and len(runtime.sent) == 2
    runtime.history = []
    result, code = push.execute(commit=True)
    assert code == 0 and len(runtime.sent) == 3
    assert runtime.sent[-1][0] == ["u1"]
    assert runtime.logs[-1][5] == 1


def test_empty_and_unowned_candidates_do_not_construct_notifier(runtime, monkeypatch):
    def unexpected_roster(): pytest.fail("无收件人不应读取花名册")
    monkeypatch.setattr(push.roster_http, "fetch", unexpected_roster)
    runtime.rows = {}
    result, code = push.execute(commit=True)
    assert code == 0 and "待发 0" in result["output"]
    runtime.rows = {"km_formula": [("a", {"code": "P1", "name": "研究"})]}
    runtime.projects = [project(owner="")]
    result, code = push.execute(commit=True)
    assert code == 0 and "未填负责人" in result["output"] and "P1" in result["output"]
    assert not runtime.sent and not runtime.logs and runtime.notifiers == 0


def test_busy_and_read_failure_release_lock_without_sending(runtime, monkeypatch):
    lock = "pm_board_issue_reminder:km-weekly-update:2026-W46"
    runtime.locks.add(lock)
    with pytest.raises(push.PushBusy): push.execute(commit=True)
    assert runtime.reads == 0 and not runtime.sent
    runtime.locks.clear()
    def fail(_window): raise RuntimeError("snapshot failed")
    monkeypatch.setattr(push, "read_snapshot", fail)
    with pytest.raises(RuntimeError, match="snapshot failed"): push.execute(commit=True)
    assert not runtime.locks and not runtime.sent


@pytest.mark.parametrize("commit,fail", [(False, False), (True, False), (True, True)])
def test_cli_emits_one_json_result_and_failure_exit(runtime, monkeypatch, capsys, commit, fail):
    import json,sys
    if fail: runtime.failing.add("u1")
    monkeypatch.setattr(sys, "argv", ["push_km_weekly_update.py", "--show-text"] + (["--commit"] if commit else []))
    if fail:
        with pytest.raises(SystemExit) as exc: push.main()
        assert exc.value.code == 1
    else:
        push.main()
    result = json.loads(capsys.readouterr().out)
    assert result["week"] == "2026-W46" and result["checked_week"] == "2026-W45"
    assert result["committed"] is commit
    assert "2026-11-15T23:59:00+08:00" == result["deadline"]
    assert "消息正文" in result["output"]


def test_record_warning_stays_inside_json_output(runtime, monkeypatch, capsys):
    import json,sys
    runtime.fail_record = True
    monkeypatch.setattr(sys, "argv", ["push_km_weekly_update.py", "--commit"])
    push.main()
    result = json.loads(capsys.readouterr().out)
    assert "结果没记进库" in result["output"]
    assert not runtime.locks
