# -*- coding: utf-8 -*-
"""旧宜搭多行授权的导出与迁移核对。"""
import json
import os

import pymysql
import pytest
from pymysql.cursors import DictCursor

from db import engine
from auth.permissions import (
    PERM_EDIT_EXPORT, PERM_VIEW_ALL, PERM_VIEW_DEPT, PERM_VIEW_OWN,
)
from auth.legacy_yida_permissions import load_grants
from scripts.migrate_permissions import (
    build_snapshot, compare_snapshot, load_snapshot, migrate_snapshot,
)
from tests.test_permissions import FakeClient, _row


def test_只读快照按旧规则逐人归并并报告异常():
    instances = [
        _row("项目负责人", ["u1", "u2"], [PERM_VIEW_OWN, PERM_EDIT_EXPORT],
             {"u1": "张三1", "u2": "李四"}),
        _row("科室主任", ["u1"], [PERM_VIEW_DEPT], {"u1": "张三1"}),
        _row("Admin", ["admin"], [PERM_VIEW_ALL], {"admin": "管理员"}),
        _row("外部顾问", ["u3"], [PERM_VIEW_ALL], {"u3": "王五"}),
    ]
    instances[1]["data"]["checkboxField_mu296clj"].append("未知选项")

    snapshot = build_snapshot(instances, {"u1", "admin"})
    old = load_grants(FakeClient(instances))
    assert set(snapshot["effective"]) == set(old)
    for user_id, grant in old.items():
        actual = snapshot["effective"][user_id]
        assert (actual["role"], actual["scope"], actual["boardPersonName"],
                actual["permissions"]) == (
                    grant.role, grant.scope, grant.display_name,
                    sorted(grant.permissions & frozenset((PERM_VIEW_ALL, PERM_VIEW_DEPT,
                                                         PERM_VIEW_OWN, PERM_EDIT_EXPORT))))
    assert snapshot["effective"]["u1"]["boardPersonName"] == "张三1"
    assert snapshot["report"]["duplicateUserIds"] == {"u1": 2}
    assert snapshot["report"]["unknownRoles"][0]["role"] == "外部顾问"
    assert snapshot["report"]["unknownPermissions"][0]["permissions"] == ["未知选项"]
    assert snapshot["report"]["missingFromRoster"] == ["u2"]
    assert snapshot["report"]["effectiveAdminCount"] == 1


@pytest.mark.skipif(not os.environ.get("PM_ACCESS_TEST_PORT"), reason="未配置隔离 MySQL")
def test_快照迁移幂等且已有变更不被覆盖(monkeypatch, tmp_path):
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
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_access_grants`")
        conn.commit()
    finally:
        conn.close()

    snapshot = build_snapshot([
        _row("Admin", ["migrate-test-admin"], [PERM_VIEW_ALL],
             {"migrate-test-admin": "管理员"}),
        _row("项目负责人", ["migrate-test-u1"], [PERM_VIEW_OWN, PERM_EDIT_EXPORT],
             {"migrate-test-u1": "张三1"}),
    ], {"migrate-test-admin", "migrate-test-u1"})
    path = tmp_path / "permissions.json"
    path.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    snapshot = load_snapshot(path)
    assert migrate_snapshot(snapshot, connect) == {"inserted": 2, "matched": 0}
    assert migrate_snapshot(snapshot, connect) == {"inserted": 0, "matched": 2}
    assert compare_snapshot(snapshot, connect) == {
        "expectedUsers": 2, "actualUsers": 2, "missing": [], "extra": [],
        "changed": [], "effectiveAdminCount": 1,
    }

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE `board_access_grants` SET `allowed_pages` = %s "
                        "WHERE `user_id` = %s", (json.dumps(["overview"]), "migrate-test-u1"))
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(ValueError, match="已有授权与快照不一致"):
        migrate_snapshot(snapshot, connect)
    assert compare_snapshot(snapshot, connect)["changed"] == ["migrate-test-u1"]
