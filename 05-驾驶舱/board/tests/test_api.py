# -*- coding: utf-8 -*-
"""HTTP 行为：未登录、无权限、已授权三条路径。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api import deps, routes_board
from api.main import app
from auth.identity import DepartmentResolver
from auth.permissions import (
    PERM_EXPORT_MONTHLY,
    PERM_REPORT,
    PERM_VIEW_ALL,
    PERM_VIEW_DEPT,
    PERM_VIEW_OWN,
    BoardGrant,
    PermissionSourceError,
)
from auth.session import SESSION_COOKIE_NAME, Principal, encode_session
from tests.conftest import TEST_SECRET


class FakeDirectory:
    """替代 PermissionDirectory，固定返回预置授权。"""

    def __init__(self, grants=None, error=None):
        self.grants = grants or {}
        self.error = error

    def all_grants(self):
        if self.error:
            raise self.error
        return self.grants

    def grant_for(self, identifiers):
        if self.error:
            raise self.error
        for identifier in identifiers:
            if identifier in self.grants:
                return self.grants[identifier]
        return None


def _grant(role="PMO", board_role="项目管理员(PMO)", permissions=(PERM_VIEW_ALL, PERM_REPORT)):
    return BoardGrant(
        user_id="uid-1",
        display_name="管静",
        role=role,
        board_role=board_role,
        permissions=frozenset(permissions),
    )


@pytest.fixture
def client():
    return TestClient(app)


def _login_cookie():
    return encode_session(
        Principal("uid-1", "管静", ("uid-1", "union-1")),
        secret=TEST_SECRET,
        max_age=3600,
    )


def _use_directory(monkeypatch, directory):
    monkeypatch.setattr(deps, "PERMISSIONS", directory)


def _use_department(monkeypatch, department, status="OK"):
    monkeypatch.setattr(
        deps,
        "DEPARTMENTS",
        DepartmentResolver(resolver=lambda ids: [
            {"user_id": next(iter(ids)), "department_name": department, "lookup_status": status}
        ]),
    )


def test_health_and_ready_need_no_login(client, monkeypatch):
    import config

    monkeypatch.setattr(config, "APP_KEY", "k")
    monkeypatch.setattr(config, "APP_SECRET", "s")
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}


def test_bootstrap_without_session_is_401(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory())
    assert client.get("/api/bootstrap").status_code == 401


def test_bootstrap_without_grant_is_403(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert client.get("/api/bootstrap").status_code == 403


def test_permission_source_failure_is_503_not_403(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory(error=PermissionSourceError("down")))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert client.get("/api/bootstrap").status_code == 503


def test_bootstrap_returns_role_and_permission_flags(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    payload = client.get("/api/bootstrap").json()
    assert payload["role"] == "项目管理员(PMO)"
    assert payload["yidaRole"] == "PMO"
    assert payload["scope"] == "all"
    assert payload["displayName"] == "管静"
    assert payload["flags"]["viewAll"] is True
    assert payload["flags"]["edit"] is True
    assert payload["flags"]["direct"] is False
    assert "configAi" not in payload["flags"], "AI 配置已改由后端 env 下发"
    assert len(payload["allPermissions"]) == 7


def test_view_only_own_scope_carries_the_person_name(client, monkeypatch):
    _use_directory(
        monkeypatch,
        FakeDirectory({"uid-1": _grant("项目负责人", "项目负责人", (PERM_VIEW_OWN, PERM_REPORT))}),
    )
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    payload = client.get("/api/bootstrap").json()
    assert payload["scope"] == "own"
    assert payload["person"] == "管静"
    assert payload["dept"] is None
    assert payload["directoryStatus"] == "NOT_NEEDED"


def test_dept_scope_resolves_the_department_from_the_directory(client, monkeypatch):
    _use_directory(
        monkeypatch,
        FakeDirectory({"uid-1": _grant("科室主任", "科室主任", (PERM_VIEW_DEPT, PERM_EXPORT_MONTHLY))}),
    )
    _use_department(monkeypatch, "化学研究一室")
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    payload = client.get("/api/bootstrap").json()
    assert payload["scope"] == "dept"
    assert payload["dept"] == "化学研究一室"
    assert payload["directoryStatus"] == "OK"


def test_directory_failure_does_not_block_login(client, monkeypatch):
    _use_directory(
        monkeypatch,
        FakeDirectory({"uid-1": _grant("科室主任", "科室主任", (PERM_VIEW_DEPT,))}),
    )

    def explode(ids):
        raise RuntimeError("dingtalk down")

    monkeypatch.setattr(deps, "DEPARTMENTS", DepartmentResolver(resolver=explode))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    payload = client.get("/api/bootstrap").json()
    assert payload["dept"] is None
    assert payload["directoryStatus"] == "LOOKUP_FAILED"


def test_root_without_session_renders_the_login_shell(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory())
    response = client.get("/")
    assert response.status_code == 200
    assert 'data-page="board-auth"' in response.text
    assert "test-corp" in response.text


def test_root_without_grant_renders_denied(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    response = client.get("/")
    assert response.status_code == 403
    assert 'data-page="board-denied"' in response.text


def test_whoami_with_grant_renders_the_self_check_page(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    response = client.get("/whoami")
    assert response.status_code == 200
    assert 'data-page="board-whoami"' in response.text
    assert "项目管理员(PMO)" in response.text


def _use_board_payload(monkeypatch, payload=None, explode=False):
    """打桩看板数据与所有数据库读取，测试不触达 MySQL。"""
    def build(scope, dept, person):
        if explode:
            raise RuntimeError("mysql down")
        return payload or {
            "data": {"projects": [{"code": "ONLY-ONE", "name": "注入测试项目"}], "meta": {}},
            "rowKeys": {"projects": ["ONLY-ONE"], "goals": [], "issues": ["#0"], "risks": []},
            "edits": {"projects": {}, "goals": {}, "issues": {"#0": {"prog": 50}}, "risks": {}},
        }

    monkeypatch.setattr(routes_board, "build_board_payload", build)
    monkeypatch.setattr(routes_board.engine, "fetch_user_state", lambda uid: {"page": "cost"})
    monkeypatch.setattr(routes_board.engine, "fetch_action_log", lambda uid: [{"act": "登录"}])
    monkeypatch.setattr(routes_board.engine, "fetch_shared_state", lambda k: [] if k == "directives" else {})


def test_root_renders_the_board_with_injected_data(client, monkeypatch):
    """注入必须真正替换内置数据——替换失败会让所有人看到 V6 自带的全量底单。"""
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    response = client.get("/")
    assert response.status_code == 200
    assert "ONLY-ONE" in response.text
    # V6 内置数据里的第一个项目名，出现即说明注入没生效。
    assert "硫代硫酸钠注射液" not in response.text
    assert "window.__DATA__=" in response.text


def test_board_page_injects_the_bridge_before_the_board_script(client, monkeypatch):
    """桥接必须排在看板脚本之前，否则看板顶层的同步初始化读不到服务端状态。"""
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    html = client.get("/").text
    bridge_at = html.find("window.__BRIDGE__=")
    script_at = html.find('<script src="/static/bridge.js">')
    data_at = html.find("window.__DATA__=")
    assert -1 < bridge_at < script_at < data_at
    assert '"role":"项目管理员(PMO)"' in html
    assert '"rowKeys"' in html and '"edits"' in html


def test_bridge_script_is_served(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    response = client.get("/static/bridge.js")
    assert response.status_code == 200
    assert "window.__BRIDGE__" in response.text
    assert client.get("/static/../config.py").status_code in (404, 400)


def test_board_page_reports_503_when_data_is_unavailable(client, monkeypatch):
    """底单读不到时宁可报错，也不能渲染一个空看板让人误判为没数据。"""
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    _use_board_payload(monkeypatch, explode=True)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert client.get("/").status_code == 503


def test_datasets_endpoint_applies_the_visible_scope(client, monkeypatch):
    captured = {}

    def fake_build(scope, dept, person):
        captured.update(scope=scope, dept=dept, person=person)
        return {"projects": [], "meta": {}}

    _use_directory(
        monkeypatch,
        FakeDirectory({"uid-1": _grant("项目负责人", "项目负责人", (PERM_VIEW_OWN,))}),
    )
    monkeypatch.setattr(routes_board, "build_merged_board_data", fake_build)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert client.get("/api/datasets").status_code == 200
    assert captured == {"scope": "own", "dept": None, "person": "管静"}


def test_datasets_endpoint_needs_a_grant(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert client.get("/api/datasets").status_code == 403


def test_logout_clears_the_cookie(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    response = client.post("/auth/logout")
    assert response.status_code == 200
    assert response.cookies.get(SESSION_COOKIE_NAME) in (None, "")


def test_permission_summary_groups_by_role(client, monkeypatch):
    _use_directory(
        monkeypatch,
        FakeDirectory({
            "uid-1": _grant(),
            "uid-2": BoardGrant("uid-2", "张三", "项目负责人", "项目负责人", frozenset({PERM_VIEW_OWN})),
        }),
    )
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    payload = client.get("/api/permissions/summary").json()
    assert payload["totalUsers"] == 2
    assert {row["role"] for row in payload["roles"]} == {"PMO", "项目负责人"}


def test_residual_overlay_is_still_merged_so_nothing_is_lost(monkeypatch):
    """一层模型的兜底：历史覆盖层还没排空时，读取仍要把它合并进来。

    写入现在直接改 board_dataset_rows 的 payload，并顺手删掉这一行的覆盖层，
    所以老数据会随着编辑自然排空。但 merge_edits_into_rows.py 还没跑、或者存在
    对不上底单行的孤儿时，读取这一层必须兜住——宁可多合并一次，也不能让谁的编辑消失。
    """
    from data import payload as payload_module

    rows = {
        "projects": [("CA026", {"code": "CA026", "name": "注射用卡非佐米", "dept": "化学研究一室"})],
        "goals": [("CA026|获批", {"code": "CA026", "srcGoal": "获批", "fin": "2026-03-10"})],
        "meta": [("meta", {"asOf": "2026-06"})],
    }
    overlay = {"goals": {"CA026|获批": {"fin": "2026-07-07", "status": "已完成"}}}
    monkeypatch.setattr(payload_module.engine, "fetch_dataset_rows_with_versions",
                        lambda datasets=None: {n: [(k, r, 1) for k, r in v] for n, v in rows.items()})
    monkeypatch.setattr(payload_module.engine, "fetch_row_edits", lambda: overlay)

    result = payload_module.build_board_payload("all", None, None)
    assert result["data"]["goals"][0]["fin"] == "2026-07-07"
    assert result["data"]["goals"][0]["status"] == "已完成"
    assert result["data"]["goals"][0]["code"] == "CA026", "覆盖层只盖它带的字段"
    assert result["data"]["projects"][0]["name"] == "注射用卡非佐米", "没有覆盖层的行原样返回"


def test_payload_no_longer_ships_an_edit_layer_to_the_browser(monkeypatch):
    """edits 恒为空：合并已经在服务端做完，再下发一份就会被前端叠第二次。"""
    from data import payload as payload_module

    rows = {"projects": [("CA026", {"code": "CA026", "name": "原名"})], "meta": [("meta", {})]}
    monkeypatch.setattr(payload_module.engine, "fetch_dataset_rows_with_versions",
                        lambda datasets=None: {n: [(k, r, 1) for k, r in v] for n, v in rows.items()})
    monkeypatch.setattr(payload_module.engine, "fetch_row_edits",
                        lambda: {"projects": {"CA026": {"name": "改过的名字"}}})

    result = payload_module.build_board_payload("all", None, None)
    assert result["data"]["projects"][0]["name"] == "改过的名字"
    assert result["edits"] == {"projects": {}, "goals": {}, "issues": {}, "risks": {}}


def test_datasets_endpoint_returns_current_values(client, monkeypatch):
    """走完整路由再验一次：接口下发的就是当前值。"""
    from data import payload as payload_module

    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    monkeypatch.setattr(payload_module.engine, "fetch_dataset_rows_with_versions", lambda datasets=None: {
        "issues": [("#0", {"code": "FC181", "prog": 0, "status": "进行中"}, 1)],
        "meta": [("meta", {}, 1)],
    })
    monkeypatch.setattr(payload_module.engine, "fetch_row_edits",
                        lambda: {"issues": {"#0": {"prog": 60, "status": "已闭环"}}})
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    body = client.get("/api/datasets").json()
    assert body["issues"][0]["prog"] == 60
    assert body["issues"][0]["status"] == "已闭环"
    assert body["issues"][0]["code"] == "FC181"
