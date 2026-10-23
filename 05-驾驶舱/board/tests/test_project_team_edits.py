# -*- coding: utf-8 -*-
"""项目逐行编辑后的团队派生列与可见范围。"""
from __future__ import annotations

from copy import deepcopy
import json

import pytest

from auth.permissions import SCOPE_ALL, SCOPE_OWN
from data.payload import build_board_payload
from data.visibility import filter_datasets
from db import engine


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self.result = None

    def execute(self, sql, params=()):
        if "GET_LOCK" in sql:
            self.result = {"acquired": 1}
        elif sql.startswith("SELECT `dataset`, `row_key`, `payload`"):
            self.result = [{"dataset": ds, "row_key": key, "payload": deepcopy(row)}
                           for (ds, key), (row, _v) in self.conn.rows.items()
                           if ds in ("projects", "monthly", "meta")]
        elif sql.startswith("SELECT `dataset`, `row_key`, `patch`"):
            self.result = [{"dataset": ds, "row_key": key, "patch": deepcopy(row)}
                           for (ds, key), row in self.conn.overlays.items()]
        elif sql.startswith("SELECT `payload` FROM"):
            row = self.conn.rows.get(tuple(params))
            self.result = {"payload": deepcopy(row[0])} if row else None
        elif sql.startswith("SELECT `payload`, `version`"):
            dataset, key = params
            row = self.conn.rows.get((dataset, key))
            self.result = {"payload": deepcopy(row[0]), "version": row[1]} if row else None
        elif sql.startswith("SELECT `patch` FROM `board_row_edits`"):
            dataset, key = params
            patch = self.conn.overlays.get((dataset, key))
            self.result = {"patch": deepcopy(patch)} if patch else None
        elif sql.startswith("UPDATE `board_dataset_rows`"):
            payload, _actor, dataset, key = params
            _old, version = self.conn.rows[(dataset, key)]
            self.conn.rows[(dataset, key)] = (json.loads(payload), version + 1)
        elif sql.startswith("DELETE FROM `board_row_edits`"):
            self.conn.overlays.pop(tuple(params), None)
        elif sql.startswith("INSERT INTO `board_row_history`"):
            dataset, key, before, after, actor, actor_name = params
            self.conn.history.append((dataset, key, json.loads(before), json.loads(after), actor, actor_name))
        else:
            raise AssertionError(sql)

    def fetchone(self):
        return (self.result[0] if self.result else None) if isinstance(self.result, list) else self.result

    def fetchall(self):
        return self.result

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class FakeConn:
    def __init__(self, rows, overlays=None):
        self.persisted_rows = deepcopy(rows)
        self.persisted_overlays = deepcopy(overlays or {})
        self.persisted_history = []
        self.rows = deepcopy(rows)
        self.overlays = deepcopy(overlays or {})
        self.history = []
        self.committed = False
        self.rolled_back = False

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.persisted_rows = deepcopy(self.rows)
        self.persisted_overlays = deepcopy(self.overlays)
        self.persisted_history = deepcopy(self.history)
        self.committed = True

    def rollback(self):
        self.rows = deepcopy(self.persisted_rows)
        self.overlays = deepcopy(self.persisted_overlays)
        self.history = deepcopy(self.persisted_history)
        self.rolled_back = True

    def close(self):
        pass


FD242 = {
    "code": "FD242", "name": "项目", "dept": "化学研究一室", "owner": "颜凤",
    "tech": ["刘云龙", "杨琳"], "qa": ["刘丹"], "pharm": ["傅光翊"],
    "team": ["颜凤", "刘云龙", "杨琳", "刘丹", "傅光翊"], "teamN": 5,
}


def test_partial_grid_edit_recomputes_team_and_own_visibility(monkeypatch):
    conn = FakeConn({("projects", "FD242"): (FD242, 1)})
    monkeypatch.setattr(engine, "get_conn", lambda: conn)

    engine.apply_row_edits([
        {"dataset": "projects", "rowKey": "FD242", "version": 1,
         "patch": {"tech": ["刘云龙"]}},
    ], actor="uid-1", actor_name="管静")

    row, version = conn.persisted_rows[("projects", "FD242")]
    assert row["team"] == ["颜凤", "刘云龙", "刘丹", "傅光翊"]
    assert row["teamN"] == 4 and version == 2
    assert conn.persisted_history[0][2]["teamN"] == 5
    assert conn.persisted_history[0][3] == row
    datasets = {"projects": [row], "goals": [{"code": "FD242"}], "people": []}
    assert filter_datasets(datasets, SCOPE_OWN, None, "杨琳")["projects"] == []
    assert filter_datasets(datasets, SCOPE_OWN, None, "杨琳")["goals"] == []
    assert filter_datasets(datasets, SCOPE_ALL, None, None)["projects"] == [row]


def test_old_client_team_values_are_overridden(monkeypatch):
    conn = FakeConn({("projects", "FD242"): (FD242, 1)})
    monkeypatch.setattr(engine, "get_conn", lambda: conn)

    engine.apply_row_edits([
        {"dataset": "projects", "rowKey": "FD242", "version": 1,
         "patch": {"tech": ["刘云龙"], "team": ["杨琳"], "teamN": 99}},
    ], actor="uid-1")

    row = conn.persisted_rows[("projects", "FD242")][0]
    assert row["team"] == ["颜凤", "刘云龙", "刘丹", "傅光翊"]
    assert row["teamN"] == 4


def test_residual_overlay_is_merged_before_team_recalculation(monkeypatch):
    conn = FakeConn(
        {("projects", "FD242"): (FD242, 1)},
        {("projects", "FD242"): {"tech": ["刘云龙"]}},
    )
    monkeypatch.setattr(engine, "get_conn", lambda: conn)

    engine.apply_row_edits([
        {"dataset": "projects", "rowKey": "FD242", "version": 1,
         "patch": {"name": "改名"}},
    ], actor="uid-1")

    row = conn.persisted_rows[("projects", "FD242")][0]
    assert row["tech"] == ["刘云龙"]
    assert row["team"] == ["颜凤", "刘云龙", "刘丹", "傅光翊"]
    assert conn.persisted_history[0][2]["tech"] == ["刘云龙"]
    assert conn.persisted_overlays == {}


def test_version_conflict_rolls_back_the_whole_batch(monkeypatch):
    conn = FakeConn({
        ("projects", "FD242"): (FD242, 1),
        ("projects", "P2"): ({"code": "P2", "owner": "张三", "tech": []}, 2),
    })
    monkeypatch.setattr(engine, "get_conn", lambda: conn)

    with pytest.raises(engine.RowVersionConflict):
        engine.apply_row_edits([
            {"dataset": "projects", "rowKey": "FD242", "version": 1,
             "patch": {"tech": ["刘云龙"]}},
            {"dataset": "projects", "rowKey": "P2", "version": 1,
             "patch": {"tech": ["杨琳"]}},
        ], actor="uid-1")

    assert conn.rolled_back and not conn.committed
    assert conn.persisted_rows[("projects", "FD242")] == (FD242, 1)
    assert conn.persisted_history == []


def test_non_project_edits_do_not_add_team_fields(monkeypatch):
    conn = FakeConn({("issues", "I1"): ({"code": "FD242", "desc": "旧"}, 1)})
    monkeypatch.setattr(engine, "get_conn", lambda: conn)

    engine.apply_row_edits([
        {"dataset": "issues", "rowKey": "I1", "version": 1,
         "patch": {"desc": "新"}},
    ], actor="uid-1")

    assert conn.persisted_rows[("issues", "I1")][0] == {"code": "FD242", "desc": "新"}


def test_payload_filters_removed_member_after_save(monkeypatch):
    conn = FakeConn({("projects", "FD242"): (FD242, 1)})
    monkeypatch.setattr(engine, "get_conn", lambda: conn)
    engine.apply_row_edits([
        {"dataset": "projects", "rowKey": "FD242", "version": 1,
         "patch": {"tech": ["刘云龙"]}},
    ], actor="uid-1")

    def fetch_rows(_datasets):
        row, version = conn.persisted_rows[("projects", "FD242")]
        return {
            "projects": [("FD242", row, version)],
            "goals": [("FD242|目标", {"code": "FD242", "goal": "目标"}, 1)],
        }

    monkeypatch.setattr(engine, "fetch_dataset_rows_with_versions", fetch_rows)
    monkeypatch.setattr(engine, "fetch_row_edits", lambda: {})
    monkeypatch.setattr(engine, "dataset_tokens", lambda _datasets: {})

    own = build_board_payload(SCOPE_OWN, None, "杨琳")
    assert own["data"]["projects"] == []
    assert own["data"]["goals"] == []
    assert own["rowKeys"]["projects"] == []
    all_projects = build_board_payload(SCOPE_ALL, None, None)
    assert all_projects["data"]["projects"][0]["code"] == "FD242"


def test_co_owner_add_remove_recomputes_team_and_revokes_removed_owner(monkeypatch):
    original={"code":"CO1","name":"多人项目","owner":"张三","tech":["王五"],"qa":[],"pharm":[],
              "team":["张三","王五"],"teamN":2}
    conn=FakeConn({("projects","CO1"):(original,1)})
    monkeypatch.setattr(engine,"get_conn",lambda:conn)
    engine.apply_row_edits([{"dataset":"projects","rowKey":"CO1","version":1,
                             "patch":{"owner":"张三、李四"}}],actor="admin")
    saved,version=conn.persisted_rows[("projects","CO1")]
    assert saved["team"]==["张三","李四","王五"] and saved["teamN"]==3
    data={"projects":[saved],"goals":[{"code":"CO1"}]}
    for person in ["张三","李四","王五"]:
        assert filter_datasets(data,SCOPE_OWN,None,person)["goals"]==[{"code":"CO1"}]
    engine.apply_row_edits([{"dataset":"projects","rowKey":"CO1","version":version,
                             "patch":{"owner":"张三"}}],actor="admin")
    saved,_version=conn.persisted_rows[("projects","CO1")]
    assert saved["team"]==["张三","王五"] and saved["teamN"]==2
    assert not filter_datasets({"projects":[saved]},SCOPE_OWN,None,"李四")["projects"]
    assert filter_datasets({"projects":[saved]},SCOPE_OWN,None,"王五")["projects"]==[saved]
