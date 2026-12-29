# -*- coding: utf-8 -*-
"""用 54 名合成成员在隔离 MySQL 演练角色策略迁移。"""
import json
import os
from pathlib import Path

import pymysql
import pytest
from pymysql.cursors import DictCursor

from auth.page_access import PAGE_ORDER
from auth.permissions import PermissionDirectory
from db import engine
from scripts import migrate_role_permissions as migration


def _connect():
    return pymysql.connect(
        host=os.environ.get("PM_ACCESS_TEST_HOST", "127.0.0.1"),
        port=int(os.environ["PM_ACCESS_TEST_PORT"]),
        user="root", password=os.environ["PM_ACCESS_TEST_PASSWORD"],
        database="pm_access_test", charset="utf8mb4",
        cursorclass=DictCursor, autocommit=False,
    )


def _seed(cur, role, count, permissions, pages, prefix):
    for index in range(count):
        user_id = f"{prefix}-{index:02d}"
        cur.execute(
            "INSERT INTO `board_access_grants` "
            "(`user_id`, `board_person_name`, `role`, `permissions`, `allowed_pages`) "
            "VALUES (%s, %s, %s, %s, %s)",
            (user_id, user_id, role, json.dumps(permissions, ensure_ascii=False),
             json.dumps(pages, ensure_ascii=False)),
        )


@pytest.mark.skipif(not os.environ.get("PM_ACCESS_TEST_PORT"), reason="未配置隔离 MySQL")
def test_54人迁移为七角色且只有四名IT成员发生预期变化(monkeypatch, tmp_path):
    monkeypatch.setattr(engine, "get_conn", _connect)
    engine.ensure_schema()
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_action_log`")
            cur.execute("DELETE FROM `board_access_grants`")
            cur.execute("DELETE FROM `board_role_policies`")
            old_pages = [page for page in PAGE_ORDER if page not in {"budget","capacity"}]
            all_pages = old_pages[:-1]
            _seed(cur, "Admin", 2,
                  ["查看全部项目", "查看本科室项目", "查看本人项目", "编辑/导出", "下达批示", "导出月度报告"],
                  old_pages, "admin")
            leadership = ["查看全部项目", "查看本科室项目", "查看本人项目", "下达批示", "导出月度报告"]
            _seed(cur, "董事长", 1, leadership, all_pages, "chair")
            _seed(cur, "所长", 7, leadership, all_pages, "director")
            _seed(cur, "PMO", 3,
                  ["查看全部项目", "查看本科室项目", "查看本人项目", "编辑/导出", "导出月度报告"],
                  old_pages, "pmo")
            _seed(cur, "科室主任", 8,
                  ["查看本科室项目", "查看本人项目", "编辑/导出", "导出月度报告"],
                  all_pages, "dept")
            owner = ["查看本人项目", "编辑/导出", "导出月度报告"]
            _seed(cur, "项目负责人", 29, owner, all_pages, "owner")
            _seed(cur, "项目负责人", 3, owner, ["issues"], "it-edit")
            _seed(cur, "项目负责人", 1, ["查看本人项目"], ["issues"], "it-read")
        conn.commit()
    finally:
        conn.close()
    assert migration.inspect(_connect) == {
        "state": "ready", "users": 54, "roles": 7,
        "itMembers": 4, "unchangedMembers": 50,
    }
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE `board_access_grants` SET `allowed_pages` = '[\"issues\",\"risk\"]' "
                        "WHERE `user_id` = 'it-read-00'")
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(ValueError, match="29\\+3\\+1"):
        migration.inspect(_connect)
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE `board_access_grants` SET `allowed_pages` = '[\"issues\"]' "
                        "WHERE `user_id` = 'it-read-00'")
        conn.commit()
    finally:
        conn.close()
    result = migration.apply(_connect, tmp_path)
    assert result["users"] == 54
    assert result["changedMembers"] == 4
    assert result["unchangedMembers"] == 50
    assert result["itMembers"] == 4
    assert Path(result["backup"]).exists()
    directory = PermissionDirectory(conn_factory=_connect)
    assert directory.grant_for("owner-00").role == "项目负责人"
    assert directory.grant_for("owner-00").effective_pages == tuple(page for page in all_pages if page not in {"it","engineering"})
    assert not {"budget","capacity"}.intersection(directory.grant_for("admin-00").effective_pages)
    for user_id in ("it-edit-00", "it-edit-01", "it-edit-02", "it-read-00"):
        grant = directory.grant_for(user_id)
        assert grant.role == "IT部"
        assert grant.scope == "own"
        assert grant.effective_pages == ("issues",)
        assert grant.permissions == frozenset(("查看本人项目", "编辑/导出"))
    assert migration.apply(_connect, tmp_path)["state"] == "already_migrated"
