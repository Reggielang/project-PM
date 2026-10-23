# -*- coding: utf-8 -*-
import json

from data.payload import build_board_payload
from db import engine


def test_baseline_stays_server_side_and_sources_follow_visibility(monkeypatch):
    rows = {
        "projects": [("A", {"code": "A", "dept": "化学研究一室", "owner": "甲"}, 1),
                     ("B", {"code": "B", "dept": "化学研究二室", "owner": "乙"}, 1)],
        "monthly": [],
        "meta": [("meta", {"yearBudget": 500,
                           "financeBaseline": {"asOf": "2026-09",
                                               "amounts": {"A": 0, "B": 100, "秘密成本代码": 20}}},
                  1)],
    }
    monkeypatch.setattr(engine, "fetch_dataset_rows_with_versions", lambda *_: rows)
    monkeypatch.setattr(engine, "fetch_row_edits", lambda: {})
    monkeypatch.setattr(engine, "dataset_tokens", lambda *_: {})
    payload = build_board_payload("dept", "化学研究一室", None)
    assert "financeBaseline" not in json.dumps(payload, ensure_ascii=False)
    assert "秘密成本代码" not in json.dumps(payload, ensure_ascii=False)
    assert payload["spendSources"] == {"A": "2026-09"}
    assert payload["financeAsOf"] == "2026-09"
    assert payload["data"]["meta"]["nonProj"] == 0


def test_all_scope_also_does_not_receive_raw_baseline(monkeypatch):
    rows = {"projects": [("A", {"code": "A"}, 1)],
            "meta": [("meta", {"financeBaseline": {"asOf": "2026-09", "amounts": {"A": 100}}}, 1)]}
    monkeypatch.setattr(engine, "fetch_dataset_rows_with_versions", lambda *_: rows)
    monkeypatch.setattr(engine, "fetch_row_edits", lambda: {})
    monkeypatch.setattr(engine, "dataset_tokens", lambda *_: {})
    payload = build_board_payload("all", None, None)
    assert "financeBaseline" not in payload["data"]["meta"]
    assert payload["spendSources"] == {"A": "2026-09"}
