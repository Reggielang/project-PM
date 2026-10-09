# -*- coding: utf-8 -*-
"""项目团队存量校正：默认不写、只改派生列、版本冲突停下。"""
from __future__ import annotations

import json

from db import engine
from scripts import repair_project_team as repair


STALE = {
    "code": "FD242", "owner": "颜凤", "tech": ["刘云龙"],
    "qa": [], "pharm": [], "team": ["颜凤", "刘云龙", "杨琳"], "teamN": 3,
}


def test_find_differences_deduplicates_and_handles_blanks_and_overlay():
    rows = [
        ("P1", {"owner": "颜凤", "tech": ["颜凤"], "qa": [], "pharm": [],
                "team": ["颜凤", "颜凤"], "teamN": 2}, 1),
        ("P2", {"owner": "", "tech": None, "qa": [], "pharm": "",
                "team": ["旧人"], "teamN": 1}, 2),
        ("FD242", {**STALE, "tech": ["刘云龙", "杨琳"]}, 3),
    ]
    differences = repair.find_differences(rows, {"FD242": {"tech": ["刘云龙"]}})
    assert differences[0][2] == {"team": ["颜凤"], "teamN": 1}
    assert differences[1][2] == {"team": [], "teamN": 0}
    assert differences[2][2] == {"team": ["颜凤", "刘云龙"], "teamN": 2}


def test_default_run_only_reports_differences(monkeypatch, capsys):
    monkeypatch.setattr(repair, "current_rows", lambda: ([("FD242", STALE, 4)], {}))
    monkeypatch.setattr(engine, "save_file", lambda *_a, **_kw: 1 / 0)
    monkeypatch.setattr(engine, "apply_row_edits", lambda *_a, **_kw: 1 / 0)

    assert repair.main([]) == 0
    output = capsys.readouterr().out
    assert "不一致 1 行" in output
    assert "杨琳" in output
    assert "只看不写" in output


def test_commit_snapshots_and_updates_only_derived_fields(monkeypatch):
    state = {"row": dict(STALE), "version": 4, "snapshots": [], "edits": []}
    original_people = {field: STALE[field] for field in ("owner", "tech", "qa", "pharm")}

    def rows():
        return [(
            "FD242", dict(state["row"]), state["version"]
        )], {}

    def save_file(kind, filename, **kwargs):
        state["snapshots"].append((kind, filename, kwargs))

    def apply(changes, actor, actor_name=""):
        state["edits"].extend(changes)
        assert changes == [{"dataset": "projects", "rowKey": "FD242", "version": 4,
                            "patch": {"team": ["颜凤", "刘云龙"], "teamN": 2}}]
        state["row"].update(changes[0]["patch"])
        state["version"] += 1

    monkeypatch.setattr(repair, "current_rows", rows)
    monkeypatch.setattr(engine, "save_file", save_file)
    monkeypatch.setattr(engine, "apply_row_edits", apply)

    assert repair.main(["--commit"]) == 0
    assert len(state["snapshots"]) == 1
    kind, filename, kwargs = state["snapshots"][0]
    assert kind == "snapshot" and "项目团队" in filename
    assert json.loads(kwargs["content_text"]) == [STALE]
    assert {field: state["row"][field] for field in original_people} == original_people
    assert state["row"]["teamN"] == 2


def test_version_conflict_leaves_data_unchanged(monkeypatch, capsys):
    state = {"row": dict(STALE), "version": 4}
    monkeypatch.setattr(repair, "current_rows", lambda: ([("FD242", state["row"], 4)], {}))
    monkeypatch.setattr(engine, "save_file", lambda *_a, **_kw: None)

    def conflict(changes, actor, actor_name=""):
        assert changes[0]["version"] == 4
        raise engine.RowVersionConflict("projects", "FD242")

    monkeypatch.setattr(engine, "apply_row_edits", conflict)
    assert repair.main(["--commit"]) == 1
    assert state["row"] == STALE
    assert "本轮全部未写入" in capsys.readouterr().out
