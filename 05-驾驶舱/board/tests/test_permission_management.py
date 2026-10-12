# -*- coding: utf-8 -*-
"""隔离 MySQL 中验证逐人授权、并发与审计。"""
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


def _seed(cur, user_id, name, role, permissions, pages=None):
    cur.execute(
        "INSERT INTO `board_access_grants` "
        "(`user_id`, `board_person_name`, `role`, `permissions`, `allowed_pages`) "
        "VALUES (%s, %s, %s, %s, %s)",
        (user_id, name, role, json.dumps(permissions, ensure_ascii=False),
         json.dumps(pages or [], ensure_ascii=False)),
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
            cur.execute("DELETE FROM `board_roster_members`")
            for uid, name in (("admin-a", "管理员甲"), ("admin-b", "管理员乙"),
                              ("pmo", "项目管理员"), ("same-1", "同名"), ("same-2", "同名")):
                cur.execute(
                    "INSERT INTO `board_roster_members` "
                    "(`user_id`, `display_name`, `department_id`, `department_name`, "
                    "`inside_institute`, `snapshot_at`) VALUES (%s, %s, 1, '研究所', 1, NOW(6))",
                    (uid, name),
                )
            _seed(cur, "admin-a", "管理员甲", "Admin", ["查看全部项目"])
            _seed(cur, "admin-b", "管理员乙", "Admin", ["查看全部项目"])
            _seed(cur, "pmo", "项目管理员", "PMO", ["查看全部项目"])
        conn.commit()
    finally:
        conn.close()
    return _connect


def test_管理接口仅Admin且同名账号独立(access_db):
    admin = TestClient(app)
    admin.cookies.set(SESSION_COOKIE_NAME, _cookie("admin-a"))
    pmo = TestClient(app)
    pmo.cookies.set(SESSION_COOKIE_NAME, _cookie("pmo"))
    ordinary = TestClient(app)
    ordinary.cookies.set(SESSION_COOKIE_NAME, _cookie("same-2"))
    assert admin.get("/admin/permissions").status_code == 200
    assert "权限管理" in admin.get("/admin/permissions").text
    assert pmo.get("/admin/permissions").status_code == 403
    assert pmo.get("/api/admin/permissions?q=同名").status_code == 403
    assert ordinary.get("/api/admin/permissions?q=同名").status_code == 403
    assert pmo.put("/api/admin/permissions/same-1", json={
        "expectedVersion": 0, "role": "项目负责人", "permissions": ["查看本人项目"],
        "allowedPages": ["progress"], "boardPersonName": "同名",
    }).status_code == 403
    found = admin.get("/api/admin/permissions?q=同名").json()["people"]
    assert {item["userId"] for item in found} == {"same-1", "same-2"}
    assert admin.put("/api/admin/permissions/same-1", json={
        "expectedVersion": 0, "role": "项目负责人", "permissions": ["查看本人项目"],
        "allowedPages": ["progress"], "boardPersonName": "同名1",
    }).status_code == 200
    assert admin.get("/api/admin/permissions/same-1").json()["grant"]["allowedPages"] == ["progress"]
    assert admin.get("/api/admin/permissions/same-2").json()["grant"] is None
    assert admin.put("/api/admin/permissions/same-2", json={
        "expectedVersion": 0, "role": "项目负责人", "permissions": ["未知权限"],
        "allowedPages": ["progress"], "boardPersonName": "同名",
    }).status_code == 422
    assert admin.put("/api/admin/permissions/same-2", json={
        "expectedVersion": 0, "role": "项目负责人", "permissions": ["查看本人项目"],
        "allowedPages": ["unknown"], "boardPersonName": "同名",
    }).status_code == 422
    assert admin.put("/api/admin/permissions/same-2", json={
        "expectedVersion": 0, "role": "外部顾问", "permissions": ["查看本人项目"],
        "allowedPages": ["progress"], "boardPersonName": "同名",
    }).status_code == 422
    assert admin.get("/api/admin/permissions/same-2").json()["grant"] is None

    conn = access_db()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_roster_members` WHERE `user_id` = 'same-1'")
        conn.commit()
    finally:
        conn.close()
    orphan = admin.get("/api/admin/permissions/same-1").json()
    assert orphan["inRoster"] is False
    assert orphan["grant"]["boardPersonName"] == "同名1"


def test_版本冲突和最后Admin保护(access_db):
    admin = TestClient(app)
    admin.cookies.set(SESSION_COOKIE_NAME, _cookie("admin-a"))
    body = {"expectedVersion": 0, "role": "项目负责人",
            "permissions": ["查看本人项目"], "allowedPages": ["issues"],
            "boardPersonName": "同名"}
    assert admin.put("/api/admin/permissions/same-1", json=body).status_code == 200
    assert admin.put("/api/admin/permissions/same-1", json=body).status_code == 409
    assert admin.delete("/api/admin/permissions/admin-b?expectedVersion=1").status_code == 200
    assert admin.delete("/api/admin/permissions/admin-a?expectedVersion=1").status_code == 409
    assert admin.put("/api/admin/permissions/admin-a", json={
        "expectedVersion": 1, "role": "Admin", "permissions": [],
        "allowedPages": [], "boardPersonName": "管理员甲",
    }).status_code == 409
    conn = access_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM `board_action_log` WHERE `action` LIKE '权限%' ")
            assert cur.fetchone()["n"] == 2
            cur.execute("SELECT `role` FROM `board_access_grants` WHERE `user_id` = 'admin-a'")
            assert cur.fetchone()["role"] == "Admin"
    finally:
        conn.close()


def test_两个Admin并发互撤不会一起成功(access_db):
    def revoke(actor, target):
        try:
            access.change_grant(actor, target, 1, delete=True)
            return "ok"
        except (PermissionError, access.GrantConflict, access.LastAdminError):
            return "denied"

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(revoke, "admin-a", "admin-b")
        second = pool.submit(revoke, "admin-b", "admin-a")
    assert sorted((first.result(), second.result())) == ["denied", "ok"]
    conn = access_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM `board_access_grants` WHERE `role` = 'Admin'")
            assert cur.fetchone()["n"] == 1
    finally:
        conn.close()


def test_同一授权并发保存只接受一个版本(access_db):
    def save(page):
        try:
            access.change_grant(
                "admin-a", "same-1", 0, role="项目负责人",
                permissions=["查看本人项目"], allowed_pages=[page],
                board_person_name="同名",
            )
            return "ok"
        except access.GrantConflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(save, "issues")
        second = pool.submit(save, "progress")
    assert sorted((first.result(), second.result())) == ["conflict", "ok"]


def test_审计插入失败时授权回滚(access_db, monkeypatch):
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
        access.change_grant(
            "admin-a", "same-1", 0, role="项目负责人",
            permissions=["查看本人项目"], allowed_pages=["issues"],
            board_person_name="同名",
        )
    conn = real_connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_access_grants` WHERE `user_id` = 'same-1'")
            assert cur.fetchone() is None
            cur.execute("SELECT COUNT(*) AS n FROM `board_action_log` WHERE `action` = '权限保存'")
            assert cur.fetchone()["n"] == 0
    finally:
        conn.close()
