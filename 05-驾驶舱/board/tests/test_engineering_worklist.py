# -*- coding: utf-8 -*-
"""工程部源表口径、稳定身份及独立权限。"""
import pytest

from data.datasets import DATASETS_BY_NAME, EDITABLE_FIELDS, field_error


def test_engineering_dataset_fields_and_identity():
    dataset = DATASETS_BY_NAME["engineering_worklist"]
    assert dataset.key_fields == ("id",) and not dataset.scoped
    assert EDITABLE_FIELDS[dataset.name] == frozenset({
        "sourceNo", "importance", "workItem",
        "responsibleDept", "owner", "dueText", "progressPct", "progressNote"})
    assert not field_error(dataset.name, "dueText", "2025.04.30（TBD）")
    assert not field_error(dataset.name, "workItem", "完整长文本" * 100)


@pytest.mark.parametrize("value", [0, 50, 100, None, ""])
def test_engineering_progress_accepts_percent_or_empty(value):
    assert not field_error("engineering_worklist", "progressPct", value)


@pytest.mark.parametrize("value", [-1, 101, "50", True, float("nan"), float("inf")])
def test_engineering_progress_rejects_invalid_numbers(value):
    assert field_error("engineering_worklist", "progressPct", value)


def test_engineering_source_retains_blank_fields_and_source_text():
    from scripts.load_engineering_worklist import DEFAULT_SOURCE, parse_workbook

    rows, warnings = parse_workbook(DEFAULT_SOURCE)
    assert len(rows) == len({row["id"] for row in rows}) == 3
    assert [r["progressPct"] for r in rows] == [50, 0, 0]
    assert [r["projectName"] for r in rows] == ["周例会未完成任务项", "", ""]
    assert all(r["sourceNo"] == r["area"] == "" for r in rows)
    assert rows[1]["dueText"] == "2025.04.30（TBD）"
    assert rows[2]["owner"] == "唐钢/熊灏"
    assert rows[0]["importance"] == "1" and rows[1]["importance"] == "3"
    assert warnings
    assert parse_workbook(DEFAULT_SOURCE)[0] == rows


def engineering_grant(role="工程部", pages=("engineering", "data"), edit=True):
    from auth.permissions import BoardGrant, ROLE_TO_BOARD_ROLE
    return BoardGrant("eng-user", "工程测试", role, ROLE_TO_BOARD_ROLE[role],
                      frozenset({"查看本人项目", *(["编辑/导出"] if edit else [])}), frozenset(pages))


@pytest.mark.parametrize("role", ["工程部", "Admin"])
def test_engineering_requires_role_and_page(role):
    assert "engineering_worklist" in engineering_grant(role).allowed_datasets
    assert "engineering_worklist" not in engineering_grant(role, pages=("data",)).allowed_datasets
    assert "it_projects" not in engineering_grant(role).allowed_datasets


@pytest.mark.parametrize("role", ["IT部", "PMO", "董事长", "所长", "科室主任", "项目负责人"])
def test_other_roles_cannot_gain_engineering_by_forged_page(role):
    from db.access import GrantInputError, _validate_policy
    g = engineering_grant(role)
    assert "engineering" not in g.effective_pages
    assert "engineering_worklist" not in g.allowed_datasets
    with pytest.raises(GrantInputError):
        _validate_policy(role, ["查看本人项目"], ["engineering", "data"], None)


def test_engineering_data_page_has_only_engineering_dataset():
    assert engineering_grant().allowed_datasets == frozenset({"engineering_worklist"})
    from data.datasets import creatable_fields_for
    assert "id" not in creatable_fields_for("engineering_worklist", with_locked=False)


@pytest.fixture
def engineering_api(monkeypatch):
    from fastapi.testclient import TestClient
    from api import deps, routes_state
    from api.main import app
    from auth.session import SESSION_COOKIE_NAME, Principal, encode_session
    from tests.conftest import TEST_SECRET
    from tests.test_api import FakeDirectory
    from tests.test_state_routes import RecordingEngine

    directory = FakeDirectory({"eng-user": engineering_grant()})
    monkeypatch.setattr(deps, "PERMISSIONS", directory)
    recorder = RecordingEngine()
    monkeypatch.setattr(routes_state, "engine", recorder)
    monkeypatch.setattr(routes_state, "build_board_payload", lambda *a, **kw: {
        "data": {"projects": [], "engineering_worklist": [{"workItem": "原工作项"}]},
        "rowKeys": {"engineering_worklist": ["e" * 32]},
        "rowVersions": {"engineering_worklist": [2]}})
    client = TestClient(app)
    client.cookies.set(SESSION_COOKIE_NAME, encode_session(
        Principal("eng-user", "工程测试"), secret=TEST_SECRET, max_age=3600))
    return client, recorder, directory


def test_engineering_create_requires_work_item_and_generates_id(engineering_api):
    client, recorder, _ = engineering_api
    for bad in [{}, {"workItem": " "}, {"workItem": "新任务", "id": "forged"},
                {"workItem": "新任务", "area": "成都"},
                {"workItem": "新任务", "projectName": "多余字段"}]:
        assert client.post("/api/rows", json={"dataset": "engineering_worklist", "payload": bad}).status_code == 422
    response = client.post("/api/rows", json={"dataset": "engineering_worklist", "payload": {"workItem": "新任务"}})
    assert response.status_code == 200, response.text
    assert recorder.rows[0][1] == recorder.rows[0][2]["id"] == response.json()["rowKey"]


def test_engineering_edit_requires_version_and_rejects_clear_or_changed_id(engineering_api):
    client, recorder, _ = engineering_api
    change = {"dataset": "engineering_worklist", "rowKey": "e" * 32, "patch": {"progressPct": 80}}
    assert client.post("/api/edits", json={"changes": [change]}).status_code == 422
    assert client.delete("/api/rows/engineering_worklist/" + "e" * 32).status_code == 422
    assert client.post("/api/edits", json={"changes": [{**change, "version": 1}]}).status_code == 409
    assert client.post("/api/edits", json={"changes": [{**change, "version": 2}]}).status_code == 200
    for bad in [{"id": "forged"}, {"workItem": " "}]:
        assert client.post("/api/edits", json={"changes": [{**change, "version": 2, "patch": bad}]}).status_code == 422


@pytest.mark.parametrize("role", ["IT部", "PMO", "董事长", "项目负责人"])
def test_engineering_direct_requests_deny_other_roles(engineering_api, role):
    client, recorder, directory = engineering_api
    directory.grants["eng-user"] = engineering_grant(role)
    assert client.post("/api/rows", json={"dataset": "engineering_worklist", "payload": {"workItem": "越权"}}).status_code == 403
    assert client.get("/api/engineering-worklist/" + "e" * 32 + "/history").status_code == 403
    assert client.put("/api/datasets/engineering_worklist", json={"rows": []}).status_code == 403
    assert recorder.rows == []


def test_engineering_old_session_loses_page_and_edit_immediately(engineering_api):
    client, _, directory = engineering_api
    body = {"dataset": "engineering_worklist", "payload": {"workItem": "新任务"}}
    directory.grants["eng-user"] = engineering_grant(edit=False)
    assert client.post("/api/rows", json=body).status_code == 403
    directory.grants["eng-user"] = engineering_grant(pages=("data",))
    assert client.post("/api/rows", json=body).status_code == 403
    for dataset in ("projects", "issues", "risks", "it_projects"):
        directory.grants["eng-user"] = engineering_grant()
        assert client.post("/api/rows", json={"dataset": dataset, "payload": {}}).status_code == 403


@pytest.mark.parametrize("role", ["工程部", "Admin"])
@pytest.mark.parametrize("page", ["engineering", "工程部", "data"])
def test_engineering_log_keeps_details_and_session_actor(engineering_api, role, page):
    client, recorder, directory = engineering_api
    directory.grants["eng-user"] = engineering_grant(role)
    entries = [{"pg": page, "who": "工程测试", "act": "底单网格编辑",
                "det": "工程部工作清单 · E1：完成比例(%) 50 → 80；进度说明 原值 → 新内容"}]
    response = client.post("/api/log", json={"entries": entries})
    assert response.status_code == 200
    assert recorder.log == ("eng-user", entries)
