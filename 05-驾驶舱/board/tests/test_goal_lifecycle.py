"""年度目标完成日期、取消计划数与事务原子性。"""
import pytest

from data.datasets import GoalCompletionError, require_goal_completion
from data.visibility import recount_achieve
from db import engine
from tests.test_project_team_edits import FakeConn


@pytest.mark.parametrize("status", ["已完成", "滞后完成"])
@pytest.mark.parametrize("fin", [None, "", "2026-02-30", "完成"])
def test_completed_goal_requires_valid_date(status, fin):
    with pytest.raises(GoalCompletionError, match="实际完成日期"):
        require_goal_completion("goals", {"status": status, "fin": fin})


def test_cancelled_plan_counts_and_restore():
    active = {"goal": "申报", "big": "制剂", "inKpi": "是"}
    cancelled = {**active, "status": "已取消", "fin": "2026-11-01"}
    data = {"goals": [active, cancelled, {**active, "inKpi": "否"}],
            "achieve": [{"goal": "申报", "big": "制剂", "planN": 99}]}
    recount_achieve(data)
    assert data["achieve"][0]["planN"] == 1
    assert len(data["goals"]) == 3 and cancelled["fin"] == "2026-11-01"
    cancelled["status"] = "已完成"
    recount_achieve(data)
    assert data["achieve"][0]["planN"] == 2
    active["status"] = cancelled["status"] = "已取消"
    recount_achieve(data)
    assert data["achieve"][0]["planN"] == 0


def test_partial_update_uses_locked_current_date(monkeypatch):
    conn = FakeConn({("goals", "P1|G"): ({"status": "进行中", "fin": "2026-11-20"}, 3)})
    monkeypatch.setattr(engine, "get_conn", lambda: conn)
    engine.apply_row_edits([{"dataset": "goals", "rowKey": "P1|G", "version": 3,
                             "patch": {"status": "已完成"}}], "tester")
    assert conn.committed
    assert conn.persisted_rows[("goals", "P1|G")] == ({"status": "已完成", "fin": "2026-11-20"}, 4)


def test_invalid_completion_rolls_back_whole_batch_and_history(monkeypatch):
    original = {("goals", "P1|G"): ({"status": "进行中", "fin": ""}, 1),
                ("goals", "P2|G"): ({"status": "已完成", "fin": "2026-11-20"}, 2)}
    conn = FakeConn(original)
    monkeypatch.setattr(engine, "get_conn", lambda: conn)
    with pytest.raises(GoalCompletionError):
        engine.apply_row_edits([
            {"dataset": "goals", "rowKey": "P1|G", "version": 1, "patch": {"status": "已取消"}},
            {"dataset": "goals", "rowKey": "P2|G", "version": 2, "patch": {"fin": ""}},
        ], "tester")
    assert conn.rolled_back and not conn.committed
    assert conn.rows == conn.persisted_rows == original
    assert conn.history == conn.persisted_history == []


def test_reopening_allows_clearing_date_and_stale_version_still_conflicts(monkeypatch):
    conn = FakeConn({("goals", "P1|G"): ({"status": "已完成", "fin": "2026-11-20"}, 2)})
    monkeypatch.setattr(engine, "get_conn", lambda: conn)
    change = {"dataset": "goals", "rowKey": "P1|G", "version": 1, "patch": {"fin": ""}}
    with pytest.raises(engine.RowVersionConflict):
        engine.apply_row_edits([change], "tester")
    engine.apply_row_edits([{**change, "version": 2, "patch": {"status": "进行中", "fin": ""}}], "tester")
    assert conn.persisted_rows[("goals", "P1|G")] == ({"status": "进行中", "fin": ""}, 3)


def test_legacy_invalid_record_not_rewritten_for_unrelated_edit(monkeypatch):
    conn = FakeConn({("goals", "P1|G"): ({"status": "已完成", "fin": ""}, 1)})
    monkeypatch.setattr(engine, "get_conn", lambda: conn)
    engine.apply_row_edits([{"dataset": "goals", "rowKey": "P1|G", "version": 1,
                             "patch": {"planLast": "2026-12-31"}}], "tester")
    assert conn.persisted_rows[("goals", "P1|G")][0]["fin"] == ""
