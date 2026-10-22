# -*- coding: utf-8 -*-
"""IT工程的字段、服务端边界和源表口径。"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import deps, routes_state
from api.main import app
from auth.permissions import BoardGrant, ROLE_TO_BOARD_ROLE
from auth.session import SESSION_COOKIE_NAME, Principal, encode_session
from data.datasets import DATASETS_BY_NAME, field_error
from tests.conftest import TEST_SECRET
from tests.test_api import FakeDirectory
from tests.test_state_routes import RecordingEngine


def grant(role="IT部", pages=("it", "data", "issues")):
    return BoardGrant("it-user", "IT测试", role, ROLE_TO_BOARD_ROLE[role],
                      frozenset({"查看本人项目", "编辑/导出"}), frozenset(pages))


@pytest.fixture
def it_api(monkeypatch):
    directory = FakeDirectory({"it-user": grant()})
    monkeypatch.setattr(deps, "PERMISSIONS", directory)
    recorder = RecordingEngine()
    monkeypatch.setattr(routes_state, "engine", recorder)
    monkeypatch.setattr(routes_state, "build_board_payload", lambda *a, **kw: {
        "data": {"projects": []}, "rowKeys": {"it_projects": ["IT1", "IT2"]}})
    client = TestClient(app)
    client.cookies.set(SESSION_COOKIE_NAME, encode_session(
        Principal("it-user", "IT测试"), secret=TEST_SECRET, max_age=3600))
    return client, recorder, directory


def test_it_dataset_and_value_rules():
    assert DATASETS_BY_NAME["it_projects"].key_fields == ("id",)
    assert not DATASETS_BY_NAME["it_projects"].scoped
    for field, value in [("sourceNo", ""), ("priority", "高"), ("progressPct", 100),
                         ("dueText", "11月"), ("reportYm", "2026-12")]:
        assert not field_error("it_projects", field, value)
    for field, value in [("priority", "紧急"), ("progressPct", 101),
                         ("progressPct", "abc"), ("reportYm", "2026-13")]:
        assert field_error("it_projects", field, value)


@pytest.mark.parametrize("role", ["PMO", "项目负责人", "董事长"])
def test_non_it_cannot_gain_it_page_or_data(role):
    g = grant(role)
    assert "it" not in g.effective_pages
    assert "it_projects" not in g.allowed_datasets


@pytest.mark.parametrize("role", ["IT部", "Admin"])
def test_it_dataset_requires_it_page_even_when_data_page_remains(role):
    assert "it_projects" in grant(role).allowed_datasets
    assert "it_projects" not in grant(role, pages=("data",)).allowed_datasets
    assert not ({"cost", "monthly"} & grant().allowed_datasets)


def test_create_assigns_identity_and_rejects_missing_required_or_supplied_id(it_api):
    client, recorder, _ = it_api
    body = {"site": "内江", "projectName": "新IT项目", "reportYm": "2026-10"}
    for bad in [{}, {**body, "site": ""}, {**body, "id": "forged"}]:
        assert client.post("/api/rows", json={"dataset": "it_projects", "payload": bad}).status_code == 422
    response = client.post("/api/rows", json={"dataset": "it_projects", "payload": body})
    assert response.status_code == 200, response.text
    row = recorder.rows[0]
    assert row[1] == row[2]["id"] == response.json()["rowKey"]
    assert row[2]["projectName"] == "新IT项目"


def test_it_edit_and_delete_require_version_and_identity_stays_fixed(it_api):
    client, recorder, _ = it_api
    change = {"dataset": "it_projects", "rowKey": "IT1", "patch": {"projectName": "修正名称"}}
    assert client.post("/api/edits", json={"changes": [change]}).status_code == 422
    assert client.delete("/api/rows/it_projects/IT1").status_code == 422
    response = client.post("/api/edits", json={"changes": [{**change, "version": 1}]})
    assert response.status_code == 200, response.text
    assert recorder.edits[0][0]["rowKey"] == "IT1"
    change["patch"] = {"id": "changed"}
    assert client.post("/api/edits", json={"changes": [{**change, "version": 1}]}).status_code == 422


@pytest.mark.parametrize("role", ["PMO", "项目负责人"])
def test_direct_it_endpoints_deny_other_roles(it_api, role):
    client, recorder, directory = it_api
    directory.grants["it-user"] = grant(role)
    assert client.post("/api/rows", json={"dataset": "it_projects", "payload": {}}).status_code == 403
    assert client.get("/api/it-projects/IT1/history").status_code == 403
    assert client.put("/api/datasets/it_projects", json={"rows": []}).status_code == 403
    assert recorder.rows == []


def test_source_workbook_keeps_all_rows_and_normalizes_dates_and_percent():
    from scripts.load_it_projects import parse_workbook

    source = Path(__file__).resolve().parents[3] / "assets" / "IT信息技术室在建项目汇总.xlsx"
    rows, warnings = parse_workbook(source)
    assert len(rows) == len({r["id"] for r in rows}) == 23
    assert rows[2]["projectName"] == "ELN系统" and rows[2]["sourceNo"] == ""
    assert rows[3]["dueText"] == "2026-08-30"
    assert rows[7]["dueText"] == "11月"
    assert rows[0]["progressPct"] == 80 and rows[3]["progressPct"] == 100
    assert all(r["reportYm"] == "2026-09" for r in rows)
    assert "\n" in rows[0]["remarks"]
    assert warnings
