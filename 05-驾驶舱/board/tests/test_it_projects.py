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


@pytest.mark.parametrize("role", ["IT部", "Admin"])
@pytest.mark.parametrize("page", ["it", "IT工程", "data"])
def test_it_log_preserves_action_details_and_session_owner(it_api, role, page):
    client, recorder, directory = it_api
    directory.grants["it-user"] = grant(role)
    entries = [
        {"pg": page, "act": "底单网格编辑", "who": "IT测试", "t": "2026/10/22 19:00:00",
         "det": "IT工程底单 · IT1：整体进度(%) 80 → 90；备注 空 → 新内容"},
        {"pg": page, "act": "底单新增行", "det": "IT工程底单 · IT2"},
        {"pg": page, "act": "底单删除行", "det": "IT工程底单 · IT3"},
        {"pg": page, "act": "导入底单(合并)", "det": "IT工程底单：更新 1，新增 0"},
        {"pg": page, "act": "导出底单", "det": "IT工程底单（2 行）"},
        {"pg": "issues", "act": "编辑问题", "det": "原有问题日志"},
    ]
    response = client.post("/api/log", json={"entries": entries})
    assert response.status_code == 200, response.text
    assert response.json() == {"saved": len(entries)}
    assert recorder.log == ("it-user", entries)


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


STAGES = ("需求与方案", "开发与实施", "测试与验证", "上线试运行", "验收")


@pytest.mark.parametrize("stage", STAGES)
@pytest.mark.parametrize("status", ["项目暂停", "项目终止"])
def test_stage_and_project_status_are_independent(stage, status):
    from data.datasets import patch_errors
    assert patch_errors("it_projects", {"currentStage": stage, "projectStatus": status}) == {}


@pytest.mark.parametrize("field,value", [("currentStage", "自由新阶段"),
                                         ("currentStage", "项目暂停"),
                                         ("projectStatus", "随意状态")])
def test_it_lifecycle_rejects_unknown_values(field, value):
    assert field_error("it_projects", field, value)


def test_new_it_project_defaults_to_normal_status(it_api):
    client, recorder, _ = it_api
    response = client.post("/api/rows", json={"dataset": "it_projects", "payload": {
        "site": "内江", "projectName": "新项目", "reportYm": "2026-10"}})
    assert response.status_code == 200, response.text
    assert recorder.rows[0][2]["projectStatus"] == "正常"


def test_legacy_stage_compatibility_is_bound_to_the_same_previous_value():
    from data.datasets import patch_errors
    old = {"currentStage": "供应商进场，项目实施"}
    assert patch_errors("it_projects", old, previous=old) == {}
    assert "currentStage" in patch_errors("it_projects", old)
    assert "currentStage" in patch_errors("it_projects", old, previous={"currentStage": "系统测试"})
    assert "currentStage" in patch_errors("it_projects", {"currentStage": "新的自由文本"}, previous=old)


def test_old_file_preserves_project_status_and_unchanged_stage(it_api):
    import uuid
    client, recorder, _ = it_api
    identity = uuid.uuid4().hex
    row = {"id": identity, "site": "内江", "projectName": "原项目", "reportYm": "2026-10",
           "currentStage": "供应商进场，项目实施", "projectStatus": "项目暂停", "progressPct": 40}
    recorder.existing = {"it_projects": [(identity, row)]}
    incoming = {k: v for k, v in row.items() if k != "projectStatus"}
    response = client.put("/api/datasets/it_projects", json={"rows": [incoming], "baseToken": "tok-it_projects"})
    assert response.status_code == 200, response.text
    assert recorder.datasets["it_projects"][0][1]["projectStatus"] == "项目暂停"
    incoming["id"] = uuid.uuid4().hex
    response = client.put("/api/datasets/it_projects", json={"rows": [incoming], "baseToken": "tok-it_projects"})
    assert response.status_code == 422



def test_it_readonly_and_revoked_grants_cannot_write_status(it_api):
    client, recorder, directory = it_api
    from dataclasses import replace
    directory.grants["it-user"] = replace(grant(), permissions=frozenset({"查看本人项目"}))
    change = {"dataset": "it_projects", "rowKey": "IT1", "version": 1, "patch": {"projectStatus": "项目暂停"}}
    assert client.post("/api/edits", json={"changes": [change]}).status_code == 403
    directory.grants["it-user"] = grant(pages=("issues", "data"))
    assert client.post("/api/edits", json={"changes": [change]}).status_code == 403
    assert recorder.edits is None


def test_legacy_stage_edit_uses_the_current_same_row_snapshot(it_api, monkeypatch):
    client, recorder, _ = it_api
    monkeypatch.setattr(routes_state, "build_board_payload", lambda *a, **kw: {
        "data": {"projects": [], "it_projects": [{"currentStage": "系统实施阶段"}]},
        "rowKeys": {"it_projects": ["IT1"]}})
    change = {"dataset": "it_projects", "rowKey": "IT1", "version": 1,
              "patch": {"currentStage": "系统实施阶段", "remarks": "更新备注"}}
    assert client.post("/api/edits", json={"changes": [change]}).status_code == 200
    change["rowKey"] = "IT2"
    assert client.post("/api/edits", json={"changes": [change]}).status_code in (403, 422)


def test_old_legacy_stage_version_reports_conflict_before_enum_error(it_api, monkeypatch):
    client, _, _ = it_api
    monkeypatch.setattr(routes_state, "build_board_payload", lambda *a, **kw: {
        "data": {"projects": [], "it_projects": [{"currentStage": "验收"}]},
        "rowKeys": {"it_projects": ["IT1"]}, "rowVersions": {"it_projects": [2]}})
    response = client.post("/api/edits", json={"changes": [{
        "dataset": "it_projects", "rowKey": "IT1", "version": 1,
        "patch": {"currentStage": "供应商进场，项目实施", "projectStatus": "项目暂停"}}]})
    assert response.status_code == 409, response.text
