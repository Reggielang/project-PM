# -*- coding: utf-8 -*-
"""隔离 MySQL 中验证角色统一授权、成员操作、并发和审计。"""
import json
import os
from concurrent.futures import ThreadPoolExecutor

import pymysql
import pytest
from fastapi.testclient import TestClient
from pymysql.cursors import DictCursor

from api import deps
from api.main import app
from auth.permissions import PermissionDirectory
from auth.session import Principal, SESSION_COOKIE_NAME, encode_session
from db import access, engine
from tests.conftest import TEST_SECRET


def _connect():
    return pymysql.connect(
        host=os.environ.get("PM_ACCESS_TEST_HOST", "127.0.0.1"),
        port=int(os.environ["PM_ACCESS_TEST_PORT"]),
        user="root", password=os.environ["PM_ACCESS_TEST_PASSWORD"],
        database="pm_access_test", charset="utf8mb4",
        cursorclass=DictCursor, autocommit=False,
    )


def _cookie(user_id):
    return encode_session(Principal(user_id, user_id), secret=TEST_SECRET, max_age=3600)


def _client(user_id):
    client = TestClient(app)
    client.cookies.set(SESSION_COOKIE_NAME, _cookie(user_id))
    return client


def _seed_policy(cur, role, permissions, pages):
    cur.execute(
        "INSERT INTO `board_role_policies` (`role`, `permissions`, `allowed_pages`) VALUES (%s, %s, %s)",
        (role, json.dumps(permissions, ensure_ascii=False), json.dumps(pages, ensure_ascii=False)),
    )


def _seed_member(cur, user_id, name, role, permissions, pages):
    cur.execute(
        "INSERT INTO `board_access_grants` "
        "(`user_id`, `board_person_name`, `role`, `permissions`, `allowed_pages`) "
        "VALUES (%s, %s, %s, %s, %s)",
        (user_id, name, role, json.dumps(permissions, ensure_ascii=False),
         json.dumps(pages, ensure_ascii=False)),
    )


@pytest.fixture
def access_db(monkeypatch):
    if not os.environ.get("PM_ACCESS_TEST_PORT"):
        pytest.skip("未配置隔离 MySQL")
    monkeypatch.setattr(engine, "get_conn", _connect)
    monkeypatch.setattr(deps, "PERMISSIONS", PermissionDirectory(conn_factory=_connect))
    engine.ensure_schema()
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_action_log`")
            cur.execute("DELETE FROM `board_access_grants`")
            cur.execute("DELETE FROM `board_role_policies`")
            cur.execute("DELETE FROM `board_roster_members`")
            for uid, name in (("admin-a", "管理员甲"), ("admin-b", "管理员乙"),
                              ("pmo", "项目管理员"), ("same-1", "同名"), ("same-2", "同名"),
                              ("extra", "新同事")):
                cur.execute(
                    "INSERT INTO `board_roster_members` "
                    "(`user_id`, `display_name`, `department_id`, `department_name`, "
                    "`inside_institute`, `snapshot_at`) VALUES (%s, %s, 1, '研究所', 1, NOW(6))",
                    (uid, name),
                )
            _seed_policy(cur, "Admin", ["查看全部项目"], ["overview", "log"])
            _seed_policy(cur, "PMO", ["查看全部项目"], ["overview", "log"])
            _seed_policy(cur, "项目负责人", ["查看本人项目"], ["overview", "progress"])
            _seed_policy(cur, "IT部", ["查看本人项目", "编辑/导出"], ["issues"])
            for uid, name in (("admin-a", "管理员甲"), ("admin-b", "管理员乙")):
                _seed_member(cur, uid, name, "Admin", ["查看全部项目"], ["overview", "log"])
            _seed_member(cur, "pmo", "项目管理员", "PMO", ["查看全部项目"], ["overview", "log"])
            for uid in ("same-1", "same-2"):
                _seed_member(cur, uid, "同名", "项目负责人", ["查看本人项目"], ["overview", "progress"])
        conn.commit()
    finally:
        conn.close()
    return _connect


def test_只有Admin可按角色查看成员与权限(access_db):
    admin = _client("admin-a")
    pmo = _client("pmo")
    assert admin.get("/admin/permissions").status_code == 200
    assert "角色权限管理" in admin.get("/admin/permissions").text
    assert pmo.get("/admin/permissions").status_code == 403
    assert pmo.get("/api/admin/roles").status_code == 403
    assert pmo.get("/api/admin/roles/项目负责人/members").status_code == 403
    roles = admin.get("/api/admin/roles").json()["roles"]
    owner = next(item for item in roles if item["role"] == "项目负责人")
    assert owner["memberCount"] == 2
    members = admin.get("/api/admin/roles/项目负责人/members").json()["members"]
    assert {person["userId"] for person in members} == {"same-1", "same-2"}
    assert admin.get("/api/admin/permissions?q=同名").status_code == 200


def test_角色策略修改立即影响全部成员且拒绝逐人权限字段(access_db):
    admin = _client("admin-a")
    before = PermissionDirectory(conn_factory=access_db)
    assert before.grant_for("same-1").effective_pages == ("overview", "progress")
    result = admin.put("/api/admin/roles/项目负责人", json={
        "expectedVersion": 1, "permissions": ["查看本人项目", "编辑/导出"],
        "allowedPages": ["issues"],
    })
    assert result.status_code == 200, result.text
    for uid in ("same-1", "same-2"):
        grant = before.grant_for(uid)
        assert grant.effective_pages == ("issues",)
        assert grant.can_edit
    assert admin.put("/api/admin/roles/项目负责人", json={
        "expectedVersion": 1, "permissions": ["查看本人项目"],
        "allowedPages": ["progress"],
    }).status_code == 409
    assert admin.put("/api/admin/roles/项目负责人", json={
        "expectedVersion": 2, "permissions": ["未知权限"], "allowedPages": ["issues"],
    }).status_code == 422
    assert admin.put("/api/admin/permissions/same-1", json={
        "expectedVersion": 1, "role": "IT部", "boardPersonName": "同名",
        "allowedPages": ["overview"],
    }).status_code == 422


def test_人员加入转移撤权并保留同名账号独立(access_db):
    admin = _client("admin-a")
    assert admin.put("/api/admin/permissions/extra", json={
        "expectedVersion": 0, "role": "IT部", "boardPersonName": "新同事",
    }).status_code == 200
    directory = PermissionDirectory(conn_factory=access_db)
    assert directory.grant_for("extra").effective_pages == ("issues",)
    assert directory.grant_for("extra").can_edit
    assert admin.put("/api/admin/permissions/same-1", json={
        "expectedVersion": 1, "role": "IT部", "boardPersonName": "同名1",
    }).status_code == 200
    assert directory.grant_for("same-1").role == "IT部"
    assert directory.grant_for("same-2").role == "项目负责人"
    members = admin.get("/api/admin/roles/IT部/members").json()["members"]
    assert {person["userId"] for person in members} == {"extra", "same-1"}
    assert admin.delete("/api/admin/permissions/same-1?expectedVersion=2").status_code == 200
    assert directory.grant_for("same-1") is None
    assert admin.delete("/api/admin/permissions/same-1?expectedVersion=2").status_code == 409


def test_IT部只能写问题底单并可导出问题(access_db):
    access.change_grant("admin-a", "same-1", 1, role="IT部", board_person_name="同名")
    it = _client("same-1")
    assert it.post("/api/rows", json={"dataset": "risks", "payload": {"code": "P1"}}).status_code == 403
    assert it.post("/api/projects", json={"payload": {"code": "P1"}}).status_code == 403
    assert it.post("/api/files", json={
        "category": "dataset", "dataset": "risks", "filename": "risks.csv", "content": "a,b",
    }).status_code == 403
    result = it.post("/api/files", json={
        "category": "dataset", "dataset": "issues", "filename": "issues.csv", "content": "a,b\n1,2",
    })
    assert result.status_code == 200, result.text
    assert result.json()["fileId"] > 0


def test_最后Admin与过期版本保护(access_db):
    admin = _client("admin-a")
    assert admin.delete("/api/admin/permissions/admin-b?expectedVersion=1").status_code == 200
    assert admin.delete("/api/admin/permissions/admin-a?expectedVersion=1").status_code == 409
    assert admin.put("/api/admin/permissions/admin-a", json={
        "expectedVersion": 1, "role": "IT部", "boardPersonName": "管理员甲",
    }).status_code == 409
    assert admin.put("/api/admin/roles/Admin", json={
        "expectedVersion": 1, "permissions": [], "allowedPages": [],
    }).status_code == 409
    assert admin.get("/api/admin/permissions/admin-a").json()["grant"]["role"] == "Admin"


def test_两个Admin并发互撤不会一起成功(access_db):
    def revoke(actor, target):
        try:
            access.change_grant(actor, target, 1, delete=True)
            return "ok"
        except (PermissionError, access.GrantConflict, access.LastAdminError):
            return "denied"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(revoke, "admin-a", "admin-b"),
                   pool.submit(revoke, "admin-b", "admin-a")]
    assert sorted(result.result() for result in results) == ["denied", "ok"]


def test_同角色策略并发保存只接受一个版本(access_db):
    def save(page):
        try:
            access.change_role_policy("admin-a", "项目负责人", 1,
                                      permissions=["查看本人项目"], allowed_pages=[page])
            return "ok"
        except access.GrantConflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(save, "issues"), pool.submit(save, "progress")]
    assert sorted(result.result() for result in results) == ["conflict", "ok"]


def test_审计失败使角色策略与成员副本一起回滚(access_db, monkeypatch):
    real_connect = access_db

    class FailingCursor:
        def __init__(self, real):
            self.real = real

        def __enter__(self):
            self.real.__enter__()
            return self

        def __exit__(self, *args):
            return self.real.__exit__(*args)

        def execute(self, sql, params=None):
            if "INSERT INTO `board_action_log`" in sql:
                raise RuntimeError("audit failed")
            return self.real.execute(sql, params)

        def fetchone(self):
            return self.real.fetchone()

        def fetchall(self):
            return self.real.fetchall()

    class FailingConnection:
        def __init__(self):
            self.real = real_connect()

        def cursor(self):
            return FailingCursor(self.real.cursor())

        def commit(self):
            return self.real.commit()

        def rollback(self):
            return self.real.rollback()

        def close(self):
            return self.real.close()

    monkeypatch.setattr(access.engine, "get_conn", FailingConnection)
    with pytest.raises(RuntimeError, match="audit failed"):
        access.change_role_policy("admin-a", "项目负责人", 1,
                                  permissions=["查看本人项目"], allowed_pages=["issues"])
    conn = real_connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `version`, `allowed_pages` FROM `board_role_policies` "
                        "WHERE `role` = '项目负责人'")
            row = cur.fetchone()
            assert row["version"] == 1
            assert json.loads(row["allowed_pages"]) == ["overview", "progress"]
            cur.execute("SELECT `allowed_pages` FROM `board_access_grants` WHERE `user_id` = 'same-1'")
            assert json.loads(cur.fetchone()["allowed_pages"]) == ["overview", "progress"]
    finally:
        conn.close()
