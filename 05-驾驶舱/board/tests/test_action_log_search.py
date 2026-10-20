# -*- coding: utf-8 -*-
"""全历史日志搜索：查询边界、HTTP 参数与授权。"""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from api import routes_board
from api.main import app
from auth.permissions import BoardGrant, PERM_VIEW_ALL, PERM_VIEW_DEPT, PermissionSourceError
from auth.session import SESSION_COOKIE_NAME
from db import engine
from tests.test_api import (FakeDirectory, _grant, _login_cookie, _use_department,
                            _use_directory)


@pytest.fixture
def search_client(monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    client = TestClient(app)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    return client


def _capture_query(monkeypatch, total=45):
    seen = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params):
            seen.append((sql, params))

        def fetchone(self):
            return {"total": total}

        def fetchall(self):
            return [{"acted_at": "2026/1/9 09:00:00", "actor_name": "张三",
                     "action": "登录", "detail": None, "page": None, "ip": None}]

    class Conn:
        def cursor(self):
            return Cursor()

        def close(self):
            pass

    monkeypatch.setattr(engine, "get_conn", Conn)
    return seen


@pytest.mark.parametrize("scope, expected", [
    ({}, ("uid-1",)),
    ({"actor_names": ["张三", "李四"]}, ("张三", "李四", "uid-1")),
    ({"actor_names": []}, ("uid-1",)),
    ({"everyone": True}, ()),
])
def test_query_limits_and_counts_the_same_visible_scope(monkeypatch, scope, expected):
    seen = _capture_query(monkeypatch)
    result = engine.query_action_log("uid-1", page=99, **scope)
    assert result == {"items": [{"t": "2026/1/9 09:00:00", "who": "张三", "act": "登录",
                                 "det": "", "pg": "", "ip": ""}],
                      "total": 45, "page": 3, "pageSize": 20}
    assert seen[0][1] == expected
    assert seen[1][1] == expected + (20, 40)
    assert all(sql.lstrip().startswith("SELECT ") for sql, _ in seen)
    assert seen[0][0].split(" WHERE ")[1] == seen[1][0].split(" WHERE ")[1].split(" ORDER BY ")[0]


def test_query_keeps_date_and_literal_actor_values_in_parameters(monkeypatch):
    seen = _capture_query(monkeypatch)
    keyword = "O'Reilly_%"
    engine.query_action_log("uid-1", start_date=date(2026, 1, 9), end_date=date(2026, 1, 10),
                            actor="  " + keyword + "  ", sort="t", direction="asc")
    assert seen[0][1] == ("uid-1", date(2026, 1, 9), date(2026, 1, 10), keyword)
    assert keyword not in seen[0][0]
    assert "LOCATE(%s" in seen[0][0]
    assert "`log_time` IS NULL" in seen[1][0]
    assert "`log_time` ASC, `id` DESC" in seen[1][0]


def test_empty_query_stays_on_page_one(monkeypatch):
    _capture_query(monkeypatch, total=0)
    result = engine.query_action_log("uid-1", page=99)
    assert result["page"] == 1 and result["total"] == 0


@pytest.mark.parametrize("kwargs", [{"sort": "id; DROP TABLE x"}, {"direction": "desc;--"}])
def test_query_rejects_untrusted_order_identifiers(monkeypatch, kwargs):
    _capture_query(monkeypatch)
    with pytest.raises(ValueError):
        engine.query_action_log("uid-1", **kwargs)


def test_search_requires_a_session(monkeypatch):
    _use_directory(monkeypatch, FakeDirectory())
    assert TestClient(app).get("/api/action-log").status_code == 401


@pytest.mark.parametrize("role, pages", [("所长", {"log"}), ("Admin", {"overview"})])
def test_search_rejects_role_or_page_bypass(search_client, monkeypatch, role, pages):
    grant = BoardGrant(user_id="uid-1", display_name="管静", role=role, board_role=role,
                       permissions=frozenset({PERM_VIEW_ALL}), allowed_pages=frozenset(pages))
    _use_directory(monkeypatch, FakeDirectory({"uid-1": grant}))
    response = search_client.get("/api/action-log?actor=张三&everyone=true")
    assert response.status_code == 403
    assert "total" not in response.json()


@pytest.mark.parametrize("params", [
    {"start_date": "2026-02-30"}, {"start_date": "20260109"},
    {"start_date": "2026-10-21", "end_date": "2026-10-20"},
    {"page": "0"}, {"sort": "bad"}, {"direction": "bad"},
])
def test_search_rejects_invalid_parameters(search_client, params):
    assert search_client.get("/api/action-log", params=params).status_code == 422


def test_search_passes_valid_filters_and_cannot_expand_scope(search_client, monkeypatch):
    captured = {}

    def query(uid, **kwargs):
        captured.update(uid=uid, **kwargs)
        return {"items": [], "total": 0, "page": 1, "pageSize": 20}

    monkeypatch.setattr(engine, "query_action_log", query, raising=False)
    response = search_client.get("/api/action-log", params={"start_date": "2026-01-09",
        "end_date": "2026-01-10", "actor": " 张 ", "page": 2, "sort": "who", "direction": "asc"})
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "page": 1, "pageSize": 20}
    assert captured == {"uid": "uid-1", "everyone": True, "start_date": date(2026, 1, 9),
                        "end_date": date(2026, 1, 10), "actor": "张", "page": 2,
                        "sort": "who", "direction": "asc"}


def test_dept_search_keeps_scope_for_items_and_total(search_client, monkeypatch):
    grant = BoardGrant(user_id="uid-1", display_name="管静", role="PMO",
                       board_role="项目管理员(PMO)", permissions=frozenset({PERM_VIEW_DEPT}),
                       allowed_pages=frozenset({"log"}))
    _use_directory(monkeypatch, FakeDirectory({"uid-1": grant}))
    _use_department(monkeypatch, "化学研究一室")

    def payload(scope, dept, person, allowed):
        assert allowed == {"people"}
        return {"data": {"people": [{"name": "本室同事", "dept": "化学研究一室"},
                                    {"name": "外室同事", "dept": "化学研究二室"}]}}

    def query(uid, **kwargs):
        assert uid == "uid-1" and kwargs["actor_names"] == ["本室同事"]
        assert "everyone" not in kwargs and kwargs["actor"] == "外室同事"
        return {"items": [], "total": 0, "page": 1, "pageSize": 20}

    monkeypatch.setattr(routes_board, "build_board_payload", payload)
    monkeypatch.setattr(engine, "query_action_log", query, raising=False)
    response = search_client.get("/api/action-log?actor=外室同事&everyone=true&actor_names=外室同事")
    assert response.status_code == 200 and response.json()["total"] == 0


def test_search_permission_source_failure_is_not_an_empty_result(search_client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory(error=PermissionSourceError("down")))
    assert search_client.get("/api/action-log").status_code == 503


def test_search_database_failure_is_not_an_empty_result(search_client, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("private database detail")

    monkeypatch.setattr(engine, "query_action_log", broken, raising=False)
    response = search_client.get("/api/action-log")
    assert response.status_code == 503
    assert "private database detail" not in response.text
