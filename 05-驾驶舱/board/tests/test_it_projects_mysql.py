# -*- coding: utf-8 -*-
"""固定隔离库pm_it_test：IT初装、事务、并发、权限和历史。"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pymysql
import pytest
from fastapi.testclient import TestClient
from pymysql.cursors import DictCursor

from api import deps
from api.main import app
from auth.permissions import PermissionDirectory
from auth.session import Principal, SESSION_COOKIE_NAME, encode_session
from db import access, engine
from scripts import activate_it_engineering, load_it_projects
from tests.conftest import TEST_SECRET


def connect():
    return pymysql.connect(host=os.environ.get("PM_ACCESS_TEST_HOST", "127.0.0.1"),
                           port=int(os.environ["PM_ACCESS_TEST_PORT"]), user="root",
                           password=os.environ["PM_ACCESS_TEST_PASSWORD"], database="pm_it_test",
                           charset="utf8mb4", cursorclass=DictCursor, autocommit=False)


def seed():
    engine.ensure_schema()
    conn = connect()
    try:
        with conn.cursor() as cur:
            for table in ("board_row_history", "board_row_edits", "board_dataset_rows",
                          "board_files", "board_action_log", "board_access_grants", "board_role_policies"):
                cur.execute(f"DELETE FROM `{table}`")
            for role, permissions, pages in [
                ("IT部", ["查看本人项目", "编辑/导出"], ["issues", "it", "data"]),
                ("Admin", ["查看全部项目", "编辑/导出", "导出月度报告"], ["overview", "it", "data", "log"]),
                ("PMO", ["查看全部项目", "编辑/导出"], ["overview", "data", "log"]),
                ("项目负责人", ["查看本人项目", "编辑/导出"], ["issues", "data"]),
            ]:
                cur.execute("INSERT INTO `board_role_policies` "
                            "(`role`, `permissions`, `allowed_pages`, `issue_categories`) VALUES (%s,%s,%s,%s)",
                            (role, json.dumps(permissions), json.dumps(pages),
                             json.dumps(["IT", "AI相关"]) if role == "IT部" else None))
                for suffix in ("1", "2") if role == "IT部" else ("1",):
                    uid = role + suffix
                    cur.execute("INSERT INTO `board_access_grants` "
                                "(`user_id`, `board_person_name`, `role`, `permissions`, `allowed_pages`) "
                                "VALUES (%s,%s,%s,%s,%s)",
                                (uid, uid, role, json.dumps(permissions), json.dumps(pages)))
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def it_db(monkeypatch):
    if not os.environ.get("PM_ACCESS_TEST_PORT"):
        pytest.skip("未配置隔离MySQL：PM_ACCESS_TEST_PORT")
    monkeypatch.setattr(engine, "get_conn", connect)
    monkeypatch.setattr(deps, "PERMISSIONS", PermissionDirectory(connect))
    seed()
    rows, _ = load_it_projects.parse_workbook(load_it_projects.DEFAULT_SOURCE)
    return rows


def client(role="IT部", suffix="1"):
    c = TestClient(app)
    c.cookies.set(SESSION_COOKIE_NAME, encode_session(Principal(role + suffix, role + suffix),
                                                    secret=TEST_SECRET, max_age=3600))
    return c


def _ui_text(viewer):
    response = viewer.get("/api/ui-context")
    assert response.status_code == 200, response.text
    return response.text


def test_initialization_race_repeat_and_deleted_rows(it_db):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: engine.initialize_it_projects(it_db), range(2)))
    assert sorted(r["state"] for r in results) == ["already_initialized", "initialized"]
    rows = engine.fetch_dataset_rows_with_versions(("it_projects",))["it_projects"]
    assert len(rows) == 23
    key = rows[0][0]
    engine.apply_row_edits([{"dataset": "it_projects", "rowKey": key, "version": 1,
                             "patch": {"remarks": "人工修改保留"}}], "IT部1")
    engine.soft_delete_row("it_projects", key, "IT部1", version=2)
    assert engine.initialize_it_projects(it_db)["state"] == "already_initialized"
    assert len(engine.fetch_dataset_rows_with_versions(("it_projects",))["it_projects"]) == 22
    history = engine.it_project_history(key)
    assert history["total"] == 3 and history["items"][0]["before"]["remarks"] == "人工修改保留"


def test_failed_initialization_rolls_back_rows_and_history(it_db):
    bad = [it_db[0], {**it_db[1], "id": "x" * 192}]
    with pytest.raises(pymysql.MySQLError):
        engine.initialize_it_projects(bad)
    assert not engine.fetch_dataset_rows_with_keys(("it_projects",)).get("it_projects")
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM `board_row_history`")
            assert cur.fetchone()["n"] == 0
    finally:
        conn.close()


def test_two_editors_history_and_import_versions(it_db):
    engine.initialize_it_projects(it_db)
    first, second = client(), client(suffix="2")
    key = it_db[0]["id"]
    change = {"dataset": "it_projects", "rowKey": key, "version": 1,
              "patch": {"reportYm": "2026-12", "remarks": "IT专属内容<private>\n第二行"}}
    assert first.post("/api/edits", json={"changes": [change], "withPayload": True}).status_code == 200
    assert second.post("/api/edits", json={"changes": [change]}).status_code == 409
    change["rowKey"] = it_db[1]["id"]
    assert second.post("/api/edits", json={"changes": [change]}).status_code == 200
    old_token = engine.dataset_tokens(("it_projects",))["it_projects"]
    current = first.get("/api/datasets").json()["it_projects"]
    imported = first.put("/api/datasets/it_projects", json={"rows": current, "baseToken": old_token})
    assert imported.status_code == 200, imported.text
    assert first.post("/api/edits", json={"changes": [{**change, "version": 2}]}).status_code == 409
    assert first.put("/api/datasets/it_projects", json={"rows": current, "baseToken": old_token}).status_code == 409
    history = second.get(f"/api/it-projects/{key}/history").json()
    assert history["items"][0]["after"]["remarks"] == "IT专属内容<private>\n第二行"
    assert any(i["after"]["reportYm"] == "2026-09" for i in history["items"])


@pytest.mark.parametrize("role", ["PMO", "项目负责人"])
def test_non_it_payload_writes_files_and_history_never_contain_private_value(it_db, role):
    engine.initialize_it_projects(it_db)
    it, other = client(), client(role)
    key = it_db[0]["id"]
    private = "IT_PRIVATE_SENTINEL_20261021"
    engine.apply_row_edits([{"dataset": "it_projects", "rowKey": key, "version": 1,
                            "patch": {"remarks": private + "\n完整业务内容"}}], "IT部1")
    snapshot = _ui_text(other)
    assert private not in snapshot and key not in snapshot
    datasets = other.get("/api/datasets").json()
    assert not datasets.get("it_projects")
    assert other.get(f"/api/it-projects/{key}/history").status_code == 403
    assert other.post("/api/edits", json={"changes": [{"dataset": "it_projects", "rowKey": key,
        "patch": {"remarks": "越权"}, "version": 1}]}).status_code == 403
    assert other.delete(f"/api/rows/it_projects/{key}?version=1").status_code == 403
    file_id = it.post("/api/files", json={"category": "dataset", "dataset": "it_projects",
        "filename": "仅IT.xlsx", "content": "项目,备注\nIT,专属"}).json()["fileId"]
    assert other.get(f"/api/files/{file_id}").status_code == 404
    assert all(item["id"] != file_id for item in other.get("/api/files").json()["files"])
    assert client(suffix="2").get(f"/api/files/{file_id}").status_code == 200
    assert it.post("/api/log", json={"entries": [{"pg": "it", "act": "编辑", "det": private}]}).status_code == 200
    if role == "PMO":
        assert private in other.get("/api/action-log").text
        assert private in other.get("/api/ui-context").text
    else:
        assert other.get("/api/action-log").status_code == 403
        assert private not in _ui_text(other)


def test_history_pagination_and_role_change_are_immediate(it_db):
    engine.initialize_it_projects(it_db)
    key = it_db[0]["id"]
    for version in range(1, 52):
        engine.apply_row_edits([{"dataset": "it_projects", "rowKey": key, "version": version,
                                "patch": {"remarks": str(version)}}], "IT部1", "测试成员")
    history = client().get(f"/api/it-projects/{key}/history").json()
    assert history["total"] == 52 and len(history["items"]) == 50
    assert len(client().get(f"/api/it-projects/{key}/history?page=2").json()["items"]) == 2
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE `board_access_grants` SET `role`='项目负责人' WHERE `user_id`='IT部1'")
        conn.commit()
    finally:
        conn.close()
    assert client().get(f"/api/it-projects/{key}/history").status_code == 403


def test_policy_activation_backup_idempotence_and_preservation(it_db, tmp_path):
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE `board_role_policies` SET `allowed_pages`='[\"issues\"]' WHERE `role`='IT部'")
            cur.execute("UPDATE `board_role_policies` SET `allowed_pages`='[\"overview\",\"log\"]' WHERE `role`='Admin'")
        conn.commit()
    finally:
        conn.close()
    assert activate_it_engineering.inspect()["state"] == "ready"
    with pytest.raises(access.GrantConflict, match="Admin"):
        activate_it_engineering.apply({"IT部": 1, "Admin": 2}, backup_dir=tmp_path)
    assert activate_it_engineering.inspect()["policies"]["IT部"]["before"]["allowedPages"] == ["issues"]
    result = activate_it_engineering.apply({"IT部": 1, "Admin": 1}, backup_dir=tmp_path)
    assert result["state"] == "active" and Path(result["backup"]).is_file()
    assert activate_it_engineering.apply({"IT部": 2, "Admin": 2}, backup_dir=tmp_path)["state"] == "active"
    with pytest.raises(access.GrantConflict):
        activate_it_engineering.apply({"IT部": 1, "Admin": 1}, backup_dir=tmp_path)
    g = PermissionDirectory(connect).grant_for("IT部1")
    assert g.issue_categories == frozenset({"IT", "AI相关"}) and g.scope == "own"
    assert "it" in g.effective_pages
    assert "it" in PermissionDirectory(connect).grant_for("Admin1").effective_pages
    with pytest.raises(access.GrantInputError):
        access.change_role_policy("Admin1", "PMO", 1, permissions=["查看全部项目"], allowed_pages=["it"])


def test_file_filter_precedes_limit_and_it_page_can_download_without_data_page(it_db):
    engine.initialize_it_projects(it_db)
    ordinary_id = engine.save_file("export", "普通底单.csv", dataset="projects", content_text="a\nb",
        content_xlsx=None, row_count=1, created_by="Admin1", created_by_name="管理员")
    it_id = engine.save_file("export", "IT专属.csv", dataset="it_projects", content_text="a\nb",
        content_xlsx=None, row_count=1, created_by="IT部2", created_by_name="IT成员")
    result = client("PMO").get('/api/files?limit=1').json()
    assert [row['id'] for row in result['files']] == [ordinary_id]
    own_id = engine.save_file("export", "旧问题.csv", dataset="issues", content_text="a\nb",
        content_xlsx=None, row_count=1, created_by="IT部1", created_by_name="IT成员")
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE `board_role_policies` SET `allowed_pages`='[\"it\"]' WHERE `role`='IT部'")
        conn.commit()
    finally:
        conn.close()
    assert client().get(f'/api/files/{it_id}').status_code == 200
    assert client().get(f'/api/files/{own_id}').status_code == 403
    assert client().get('/api/it-projects/nonexistent/history').status_code == 404


def test_admin_can_maintain_it_and_loses_access_when_page_revoked(it_db):
    engine.initialize_it_projects(it_db)
    admin, it = client("Admin"), client()
    key = it_db[0]["id"]
    assert len(admin.get("/api/datasets").json()["it_projects"]) == 23
    change = {"dataset": "it_projects", "rowKey": key, "version": 1,
              "patch": {"remarks": "Admin维护IT工程"}}
    assert admin.post("/api/edits", json={"changes": [change], "withPayload": True}).status_code == 200
    assert it.get(f"/api/it-projects/{key}/history").json()["items"][0]["after"]["remarks"] == "Admin维护IT工程"
    file_id = it.post("/api/files", json={"category": "dataset", "dataset": "it_projects",
        "filename": "IT共享.csv", "content": "项目,备注\nIT,共享"}).json()["fileId"]
    assert admin.get(f"/api/files/{file_id}").status_code == 200
    assert any(row["id"] == file_id for row in admin.get("/api/files").json()["files"])
    private = "ADMIN_IT_PRIVATE_SENTINEL"
    admin.post("/api/log", json={"entries": [{"pg": "data", "act": "编辑", "det": "IT工程底单 · " + private}]})
    assert private in client("PMO").get("/api/action-log").text
    assert private in client("PMO").get("/api/ui-context").text
    body = {"site": "内江", "projectName": "Admin新增项目", "reportYm": "2026-10"}
    created = admin.post("/api/rows", json={"dataset": "it_projects", "payload": body})
    assert created.status_code == 200, created.text
    assert admin.delete("/api/rows/it_projects/" + created.json()["rowKey"] + "?version=1").status_code == 200
    token = engine.dataset_tokens(("it_projects",))["it_projects"]
    assert admin.put("/api/datasets/it_projects", json={"rows": admin.get("/api/datasets").json()["it_projects"],
                                                       "baseToken": token}).status_code == 200
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE `board_role_policies` SET `permissions`='[\"查看全部项目\"]' WHERE `role`='Admin'")
        conn.commit()
    finally:
        conn.close()
    assert admin.get(f"/api/it-projects/{key}/history").status_code == 200
    assert admin.post("/api/edits", json={"changes": [change]}).status_code == 403
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE `board_role_policies` SET `allowed_pages`='[\"data\",\"log\"]', "
                        "`permissions`='[\"查看全部项目\",\"编辑/导出\"]' WHERE `role`='Admin'")
        conn.commit()
    finally:
        conn.close()
    assert not admin.get("/api/datasets").json().get("it_projects")
    assert admin.get(f"/api/it-projects/{key}/history").status_code == 403
    assert admin.get(f"/api/files/{file_id}").status_code == 404


def test_activation_missing_admin_policy_fails_without_updating_it(it_db, tmp_path):
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_role_policies` WHERE `role`='Admin'")
            cur.execute("UPDATE `board_role_policies` SET `allowed_pages`='[\"issues\"]' WHERE `role`='IT部'")
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(RuntimeError, match="Admin角色策略不存在"):
        activate_it_engineering.apply({"IT部": 1, "Admin": 1}, backup_dir=tmp_path)
    g = PermissionDirectory(connect).grant_for("IT部1")
    assert g.effective_pages == ("issues",)


@pytest.mark.parametrize("writer_role", ["IT部", "Admin"])
def test_it_log_details_persist_without_changing_old_logs_or_log_access(it_db, writer_role):
    old = {"t": "2026/10/22 19:00:00", "who": "原操作人", "pg": "IT工程",
           "act": "业务操作", "det": "IT工程维护"}
    engine.append_action_log("old-user", [old, old])
    before = engine.fetch_action_log("", everyone=True)
    entries = [
        {"t": old["t"], "who": writer_role + "1", "pg": page, "act": "底单网格编辑",
         "det": "IT工程底单 · IT1：整体进度(%) 80 → 90；备注 空 → 新内容"}
        for page in ("it", "IT工程", "data")
    ]
    response = client(writer_role).post("/api/log", json={"entries": entries})
    assert response.status_code == 200 and response.json() == {"saved": 3}
    after = engine.fetch_action_log("", everyone=True)
    assert after[:2] == before and len(after) == 5
    assert [{k: row[k] for k in entries[0]} for row in after[2:]] == entries
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `action`, `detail`, `page`, `user_id` "
                        "FROM `board_action_log` ORDER BY `id`")
            stored = cur.fetchall()
        assert [(row["action"], row["detail"], row["page"], row["user_id"]) for row in stored[2:]] == [
            (entry["act"], entry["det"], entry["pg"], writer_role + "1") for entry in entries]
        for role in ("Admin", "PMO"):
            viewer = client(role)
            result = viewer.get("/api/action-log").json()
            assert result["total"] == 5
            assert [row["det"] for row in result["items"][:3]] == [entry["det"] for entry in entries]
            assert entries[0]["det"] in viewer.get("/api/ui-context").text
        for role in ("IT部", "项目负责人"):
            viewer = client(role)
            assert viewer.get("/api/action-log").status_code == 403
            assert entries[0]["det"] not in _ui_text(viewer)
        with conn.cursor() as cur:
            cur.execute("UPDATE `board_role_policies` SET `allowed_pages`=%s "
                        "WHERE `role` IN ('Admin', 'PMO')", (json.dumps(["data"]),))
        conn.commit()
        for role in ("Admin", "PMO"):
            viewer = client(role)
            assert viewer.get("/api/action-log").status_code == 403
            assert entries[0]["det"] not in _ui_text(viewer)
        assert engine.fetch_action_log("", everyone=True) == after
    finally:
        conn.close()



def test_lifecycle_status_history_old_file_and_atomic_failure(it_db):
    engine.initialize_it_projects(it_db)
    first, second = client(), client(suffix="2")
    key = it_db[0]["id"]
    original = dict(it_db[0])
    change = {"dataset": "it_projects", "rowKey": key, "version": 1, "patch": {"projectStatus": "项目暂停"}}
    assert first.post("/api/edits", json={"changes": [change]}).status_code == 200
    assert second.post("/api/edits", json={"changes": [change]}).status_code == 409
    current = dict(engine.fetch_dataset_rows_with_keys(("it_projects",))["it_projects"])[key]
    assert current == {**original, "projectStatus": "项目暂停"}
    history = first.get(f"/api/it-projects/{key}/history").json()["items"][0]
    assert history["after"]["projectStatus"] == "项目暂停"
    assert history["before"]["currentStage"] == history["after"]["currentStage"]
    rows = first.get("/api/datasets").json()["it_projects"]
    old_file = [{k: v for k, v in row.items() if k != "projectStatus"} for row in rows]
    token = engine.dataset_tokens(("it_projects",))["it_projects"]
    imported = first.put("/api/datasets/it_projects", json={"rows": old_file, "baseToken": token})
    assert imported.status_code == 200, imported.text
    after = dict(engine.fetch_dataset_rows_with_keys(("it_projects",))["it_projects"])[key]
    assert after["projectStatus"] == "项目暂停" and after["currentStage"] == original["currentStage"]
    assert first.put("/api/datasets/it_projects", json={"rows": old_file, "baseToken": token}).status_code == 409
    versions = dict((k, v) for k, row, v in engine.fetch_dataset_rows_with_versions(("it_projects",))["it_projects"])
    with pytest.raises(ValueError):
        engine.apply_row_edits([
            {"dataset": "it_projects", "rowKey": key, "version": versions[key], "patch": {"projectStatus": "项目终止"}},
            {"dataset": "it_projects", "rowKey": "missing", "version": 1, "patch": {"projectStatus": "项目终止"}},
        ], "IT部1")
    assert dict(engine.fetch_dataset_rows_with_keys(("it_projects",))["it_projects"])[key] == after
    old_token = engine.dataset_tokens(("it_projects",))["it_projects"]
    stage_change = {"dataset": "it_projects", "rowKey": key, "version": versions[key],
                    "patch": {"currentStage": "验收"}}
    assert first.post("/api/edits", json={"changes": [stage_change]}).status_code == 200
    stale = {**stage_change, "patch": {"currentStage": original["currentStage"]}}
    assert second.post("/api/edits", json={"changes": [stale]}).status_code == 409
    assert first.put("/api/datasets/it_projects",
                     json={"rows": old_file, "baseToken": old_token}).status_code == 409


def test_it_subview_state_never_grants_access_and_revoke_is_immediate(it_db):
    engine.initialize_it_projects(it_db)
    for role in ("PMO", "项目负责人"):
        engine.save_user_state(role + "1", {"page": "it", "f": {"itView": "overview"}})
        other = client(role)
        assert not other.get("/api/datasets").json().get("it_projects")
        assert it_db[0]["id"] not in _ui_text(other)
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE board_role_policies SET allowed_pages=%s WHERE role='IT部'", (json.dumps(["issues", "data"]),))
        conn.commit()
    finally:
        conn.close()
    engine.save_user_state("IT部1", {"page": "it", "f": {"itView": "overview"}})
    assert not client().get("/api/datasets").json().get("it_projects")
    assert it_db[0]["id"] not in _ui_text(client())
