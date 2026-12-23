# -*- coding: utf-8 -*-
"""新前端完整快照：使用合成授权及数据库读取桩，不连接业务库。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api import deps, routes_board
from api.main import app
from auth.permissions import BoardGrant, PermissionSourceError, PERM_VIEW_ALL, PERM_EDIT_EXPORT, PERM_DIRECT
from auth.session import SESSION_COOKIE_NAME
from tests.test_api import FakeDirectory, _login_cookie, _use_board_payload


@pytest.fixture
def client():
    return TestClient(app)


def grant(*, role="Admin", pages=("overview", "data")):
    return BoardGrant(user_id="uid-1", display_name="管静", role=role,
                      board_role="Admin" if role == "Admin" else "项目负责人",
                      permissions=frozenset((PERM_VIEW_ALL, PERM_EDIT_EXPORT)),
                      allowed_pages=frozenset(pages))


def authorize(client, monkeypatch, value):
    monkeypatch.setattr(deps, "PERMISSIONS", FakeDirectory({"uid-1": value} if value else {}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())


def test_责任部门仅维护人员可跨部门选择只读只返回可见路径(client, monkeypatch):
    from dataclasses import replace
    paths = [["公司"], ["公司", "国内注册部"], ["公司", "一厂", "质量部"],
             ["公司", "二厂", "质量部"], ["公司", "其他部门"]]
    _use_board_payload(monkeypatch)
    build = routes_board.build_board_payload

    def sample(scope, dept, person, datasets, categories=None, all_projects=False):
        payload = build(scope, dept, person, datasets)
        payload["data"]["meta"]["issueCats"] = ["批示事项"] if categories is None else list(categories)
        payload["data"]["issues"] = [{"respDept": "国内注册、质量部、公司-一厂-质量部、历史人名"}]
        return payload

    monkeypatch.setattr(routes_board, "build_board_payload", sample)
    monkeypatch.setattr(routes_board.engine, "fetch_shared_state",
                        lambda k: paths if k == "dingtalk_department_paths" else [])
    editor = grant(pages=("issues",))
    authorize(client, monkeypatch, editor)
    departments = client.get("/api/ui-context").json()["context"]["issueDepartments"]
    assert departments["paths"] == paths
    assert "质量部" not in departments["aliases"]
    authorize(client, monkeypatch, replace(editor, permissions=frozenset({PERM_VIEW_ALL})))
    limited = client.get("/api/ui-context").json()["context"]["issueDepartments"]
    assert limited["paths"] == paths[1:3]
    assert limited["aliases"] == {"国内注册": "公司-国内注册部", "国内注册部": "公司-国内注册部"}
    authorize(client, monkeypatch, replace(editor, issue_categories=frozenset()))
    assert "issueDepartments" not in client.get("/api/ui-context").json()["context"]
    overview = grant(pages=("overview",))
    authorize(client, monkeypatch, overview)
    assert "issueDepartments" not in client.get("/api/ui-context").json()["context"]
    authorize(client, monkeypatch, replace(overview, permissions=overview.permissions | {PERM_DIRECT}))
    assert client.get("/api/ui-context").json()["context"]["issueDepartments"]["paths"] == paths


def test_ui_context_requires_login(client):
    assert client.get("/api/ui-context").status_code == 401


def test_ui_context_import_capability_reuses_scope_and_category_restrictions(client, monkeypatch):
    from dataclasses import replace
    from auth.permissions import PERM_VIEW_OWN

    _use_board_payload(monkeypatch)
    build = routes_board.build_board_payload
    monkeypatch.setattr(routes_board, "build_board_payload", lambda scope, dept, person, datasets, *extra:
                        build(scope, dept, person, datasets))
    authorize(client, monkeypatch, grant())
    assert set(client.get("/api/ui-context").json()["context"]["importableDatasets"]) == {"monthly", "issues"}
    authorize(client, monkeypatch, replace(grant(), issue_categories=frozenset({"IT"})))
    assert client.get("/api/ui-context").json()["context"]["importableDatasets"] == ["monthly"]
    authorize(client, monkeypatch, replace(grant(), permissions=frozenset({PERM_VIEW_OWN, PERM_EDIT_EXPORT})))
    assert client.get("/api/ui-context").json()["context"]["importableDatasets"] == []


def test_ui_context_rejects_revoked_grant(client, monkeypatch):
    authorize(client, monkeypatch, None)
    assert client.get("/api/ui-context").status_code == 403


def test_ui_context_does_not_allow_admin_without_business_pages(client, monkeypatch):
    authorize(client, monkeypatch, grant(pages=()))
    assert client.get("/api/ui-context").status_code == 403
    # 管理能力不依赖业务快照。
    bootstrap = client.get("/api/bootstrap").json()
    assert bootstrap["canManagePermissions"] is True


def test_ui_context_permission_source_failure_is_503(client, monkeypatch):
    monkeypatch.setattr(deps, "PERMISSIONS", FakeDirectory(error=PermissionSourceError("unavailable")))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert client.get("/api/ui-context").status_code == 503


def test_ui_context_returns_data_and_edit_metadata_together(client, monkeypatch):
    authorize(client, monkeypatch, grant())
    payload = {
        "data": {"projects": [{"code": "P1", "name": "合成项目", "totB": 100, "totS": 20}], "meta": {}},
        "rowKeys": {"projects": ["P1"]}, "rowVersions": {"projects": [8]},
        "datasetTokens": {"projects": "fingerprint-8"}, "edits": {},
        "spendSources": {"P1": {"baseline": True}}, "financeAsOf": "2026-09",
    }
    _use_board_payload(monkeypatch, payload)
    response = client.get("/api/ui-context")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    assert set(result) == {"data", "context"}
    assert result["data"]["projects"][0]["code"] == "P1"
    context = result["context"]
    assert context["rowKeys"]["projects"] == ["P1"]
    assert context["rowVersions"]["projects"] == [8]
    assert context["datasetTokens"]["projects"] == "fingerprint-8"
    assert context["financeAsOf"] == "2026-09"
    assert context["spendSources"] == payload["spendSources"]
    assert context["edits"] == {}
    assert context["state"] == {"page": "cost"}
    assert context["bootstrap"]["userId"] == "uid-1"
    for name in ("editableFields", "fieldRules", "createFields", "requiredFields",
                 "allowedDatasets", "writableDatasets", "deletableDatasets",
                 "cascadeDeleteDatasets", "roleLockedNote", "derivedFromProject", "directives"):
        assert name in context


def test_ui_context_does_not_ship_log_without_log_page(client, monkeypatch):
    authorize(client, monkeypatch, grant())
    _use_board_payload(monkeypatch)
    monkeypatch.setattr(routes_board.engine, "fetch_action_log",
                        lambda *a, **kw: pytest.fail("未获准日志页面不应读取日志"))
    context = client.get("/api/ui-context").json()["context"]
    assert context["log"] == []
    assert context["bootstrap"]["flags"]["viewLog"] is False
    assert "it_projects" not in context["allowedDatasets"]
    assert "it_projects" not in context["editableFields"]
    assert "engineering_worklist" not in context["allowedDatasets"]


def test_ui_context_database_failure_is_503_not_empty_success(client, monkeypatch):
    authorize(client, monkeypatch, grant())
    _use_board_payload(monkeypatch, explode=True)
    response = client.get("/api/ui-context")
    assert response.status_code == 503
    assert "底单数据暂时不可用" in response.json()["detail"]


def test_ui_context_reads_latest_versions_on_each_request(client, monkeypatch):
    authorize(client, monkeypatch, grant())
    payload = {"data": {"projects": [{"code": "P1", "name": "保存前"}], "meta": {}},
               "rowKeys": {"projects": ["P1"]}, "rowVersions": {"projects": [3]},
               "datasetTokens": {"projects": "before"}, "edits": {}}
    _use_board_payload(monkeypatch, payload)
    first = client.get("/api/ui-context").json()
    payload["data"]["projects"][0]["name"] = "保存后"
    payload["rowVersions"]["projects"] = [4]
    payload["datasetTokens"]["projects"] = "after"
    second = client.get("/api/ui-context").json()
    assert first["context"]["rowVersions"]["projects"] == [3]
    assert second["data"]["projects"][0]["name"] == "保存后"
    assert second["context"]["rowVersions"]["projects"] == [4]
    assert second["context"]["datasetTokens"]["projects"] == "after"


@pytest.mark.parametrize("role,board_role,permission,pages,categories,project_keys,issue_keys,it_allowed,engineering_allowed", [
    ("Admin", "Admin", "查看全部项目", ("overview", "data", "it", "engineering"), None, ["P1", "P2"], ["I1", "I2", "I3"], True, True),
    ("PMO", "项目管理员(PMO)", "查看全部项目", ("overview", "data", "it", "engineering"), None, ["P1", "P2"], ["I1", "I2", "I3"], False, False),
    ("所长", "所长", "查看全部项目", ("overview",), None, ["P1", "P2"], ["I1", "I2", "I3"], False, False),
    ("科室主任", "科室主任", "查看本科室项目", ("overview",), None, ["P1"], ["I1", "I2"], False, False),
    ("项目负责人", "项目负责人", "查看本人项目", ("overview",), None, ["P1"], ["I1", "I2"], False, False),
    ("IT部", "项目负责人", "查看本人项目", ("issues", "it", "data"), frozenset({"IT"}), [], ["I1", "I3"], True, False),
    ("工程部", "项目负责人", "查看本人项目", ("engineering", "data"), None, [], [], False, True),
])
def test_ui_context_filters_rows_and_all_edit_metadata_by_current_grant(
    client, monkeypatch, role, board_role, permission, pages, categories,
    project_keys, issue_keys, it_allowed, engineering_allowed,
):
    from auth.identity import DepartmentResolver
    from data.payload import build_board_payload

    current = BoardGrant(user_id="uid-1", display_name="管静", role=role, board_role=board_role,
                         permissions=frozenset((permission, PERM_EDIT_EXPORT)),
                         allowed_pages=frozenset(pages), issue_categories=categories)
    authorize(client, monkeypatch, current)
    monkeypatch.setattr(deps, "DEPARTMENTS", DepartmentResolver(resolver=lambda ids: [
        {"user_id": "uid-1", "department_name": "化学研究一室", "lookup_status": "OK"}]))
    source = {
        "projects": [("P1", {"code": "P1", "name": "一室项目", "dept": "化学研究一室", "owner": "管静"}, 4),
                     ("P2", {"code": "P2", "name": "二室项目", "dept": "化学研究二室", "owner": "其他人"}, 7)],
        "issues": [("I1", {"code": "P1", "cat": "IT", "title": "一室IT"}, 2),
                   ("I2", {"code": "P1", "cat": "质量管理", "title": "一室质量"}, 3),
                   ("I3", {"code": "P2", "cat": "IT", "title": "二室IT"}, 5)],
        "it_projects": [("IT1", {"id": "IT1", "projectName": "专属IT文本"}, 9)],
        "engineering_worklist": [("E1", {"id": "E1", "workItem": "专属工程文本"}, 6)],
        "meta": [("meta", {"asOf": "2026-09", "issueCats": ["IT", "质量管理"]}, 1)],
    }
    monkeypatch.setattr(routes_board, "build_board_payload", build_board_payload)
    monkeypatch.setattr(routes_board.engine, "fetch_dataset_rows_with_versions",
                        lambda names: {name: source.get(name, []) for name in names})
    monkeypatch.setattr(routes_board.engine, "fetch_row_edits", lambda: {})
    monkeypatch.setattr(routes_board.engine, "dataset_tokens", lambda names: {name: "token-" + name for name in names})
    monkeypatch.setattr(routes_board.engine, "fetch_user_state", lambda uid: {})
    monkeypatch.setattr(routes_board.engine, "fetch_action_log", lambda uid, **kw: [])
    monkeypatch.setattr(routes_board.engine, "fetch_shared_state", lambda key: [])
    response = client.get("/api/ui-context")
    assert response.status_code == 200, response.text
    result = response.json()
    context, data = result["context"], result["data"]
    assert context["rowKeys"].get("projects", []) == project_keys
    assert context["rowKeys"].get("issues", []) == issue_keys
    assert "专属IT文本" in response.text if it_allowed else "专属IT文本" not in response.text
    assert "专属工程文本" in response.text if engineering_allowed else "专属工程文本" not in response.text
    for dataset, allowed in (("it_projects", it_allowed), ("engineering_worklist", engineering_allowed)):
        for key in ("rowKeys", "rowVersions", "datasetTokens", "editableFields", "createFields"):
            assert (dataset in context[key]) is allowed, (role, dataset, key)
        assert (dataset in context["allowedDatasets"]) is allowed
        assert bool(data[dataset]) is allowed
    for dataset, keys in context["rowKeys"].items():
        assert len(keys) == len(context["rowVersions"][dataset])
        if keys:
            assert len(keys) == len(data[dataset])
    if role == "IT部":
        assert all(set(row) == {"code"} for row in data["projects"])
    if role in {"科室主任", "项目负责人"}:
        assert "二室项目" not in response.text
        assert "二室IT" not in response.text
