# -*- coding: utf-8 -*-
"""仅在隔离 MySQL 上验证授权表与花名册快照的独立性。"""
import json
import os
import time

import pymysql
import pytest
from pymysql.cursors import DictCursor

from db import engine
from dingtalk import roster
from auth.permissions import PermissionDirectory, PermissionSourceError


@pytest.mark.skipif(not os.environ.get("PM_ACCESS_TEST_PORT"), reason="未配置隔离 MySQL")
def test_角色表幂等建表且花名册刷新不删除成员和策略(monkeypatch):
    def connect():
        return pymysql.connect(
            host=os.environ.get("PM_ACCESS_TEST_HOST", "127.0.0.1"),
            port=int(os.environ["PM_ACCESS_TEST_PORT"]),
            user="root",
            password=os.environ["PM_ACCESS_TEST_PASSWORD"],
            database="pm_access_test",
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=False,
        )

    monkeypatch.setattr(engine, "get_conn", connect)
    engine.ensure_schema()
    engine.ensure_schema()

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_access_grants` WHERE `user_id` = %s", ("access-test-u1",))
            cur.execute("DELETE FROM `board_role_policies` WHERE `role` = 'Admin'")
            cur.execute(
                "INSERT INTO `board_role_policies` (`role`, `permissions`, `allowed_pages`) "
                "VALUES ('Admin', %s, %s)",
                (json.dumps(["查看全部项目"], ensure_ascii=False), json.dumps(["overview"])),
            )
            cur.execute(
                "INSERT INTO `board_access_grants` "
                "(`user_id`, `board_person_name`, `role`, `permissions`, `allowed_pages`, `updated_by`) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                ("access-test-u1", "张三1", "Admin", json.dumps(["查看全部项目"]),
                 json.dumps(["overview"]), "test"),
            )
        conn.commit()
    finally:
        conn.close()

    now = time.time()
    roster.save_snapshot(roster.Roster({}, now, [("access-test-u1", "张三", 1, "研究所", True)]))
    roster.save_snapshot(roster.Roster({}, now + 1, [("access-test-u2", "李四", 2, "研究所", True)]))

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_access_grants` WHERE `user_id` = %s", ("access-test-u1",))
            grant = cur.fetchone()
            assert grant["board_person_name"] == "张三1"
            assert grant["role"] == "Admin"
            assert grant["version"] == 1
            cur.execute("SELECT `role` FROM `board_role_policies` WHERE `role` = 'Admin'")
            assert cur.fetchone()["role"] == "Admin"
            cur.execute("SELECT `user_id` FROM `board_roster_members`")
            assert [row["user_id"] for row in cur.fetchall()] == ["access-test-u2"]
    finally:
        conn.close()


@pytest.mark.skipif(not os.environ.get("PM_ACCESS_TEST_PORT"), reason="未配置隔离 MySQL")
def test_角色授权读取不缓存且忽略旧逐人权限(monkeypatch):
    def connect():
        return pymysql.connect(
            host=os.environ.get("PM_ACCESS_TEST_HOST", "127.0.0.1"),
            port=int(os.environ["PM_ACCESS_TEST_PORT"]),
            user="root", password=os.environ["PM_ACCESS_TEST_PASSWORD"],
            database="pm_access_test", charset="utf8mb4",
            cursorclass=DictCursor, autocommit=False,
        )

    monkeypatch.setattr(engine, "get_conn", connect)
    engine.ensure_schema()
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_access_grants` WHERE `user_id` IN (%s, %s)",
                        ("access-test-enterprise", "access-test-union"))
            cur.execute("DELETE FROM `board_role_policies` WHERE `role` = '项目负责人'")
            cur.execute("INSERT INTO `board_role_policies` (`role`, `permissions`, `allowed_pages`) "
                        "VALUES ('项目负责人', %s, %s)",
                        (json.dumps(["查看本人项目"], ensure_ascii=False), json.dumps(["progress"])))
            cur.execute(
                "INSERT INTO `board_access_grants` "
                "(`user_id`, `board_person_name`, `role`, `permissions`, `allowed_pages`) "
                "VALUES (%s, %s, %s, %s, %s)",
                ("access-test-enterprise", "张三1", "项目负责人",
                 json.dumps(["查看全部项目"]), json.dumps(["overview"])),
            )
        conn.commit()
    finally:
        conn.close()

    directory = PermissionDirectory(conn_factory=connect)
    assert directory.grant_for("access-test-union") is None
    assert directory.grant_for("access-test-enterprise").effective_pages == ("progress",)

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE `board_role_policies` SET `allowed_pages` = %s "
                        "WHERE `role` = '项目负责人'", (json.dumps(["issues"]),))
        conn.commit()
    finally:
        conn.close()
    assert directory.grant_for("access-test-enterprise").effective_pages == ("issues",)

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_role_policies` WHERE `role` = '项目负责人'")
        conn.commit()
    finally:
        conn.close()
    assert directory.grant_for("access-test-enterprise") is None

    broken = PermissionDirectory(conn_factory=lambda: (_ for _ in ()).throw(RuntimeError("down")))
    with pytest.raises(PermissionSourceError):
        broken.grant_for("access-test-enterprise")
