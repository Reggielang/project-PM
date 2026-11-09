# -*- coding: utf-8 -*-
"""固定隔离库pm_engineering_test；禁止使用业务库执行这些清理用例。"""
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
from db import engine
from scripts.load_engineering_worklist import DEFAULT_SOURCE, parse_workbook
from tests.conftest import TEST_SECRET


DATASET = "engineering_worklist"


def connect():
    return pymysql.connect(host=os.environ.get("PM_ACCESS_TEST_HOST", "127.0.0.1"),
                           port=int(os.environ["PM_ACCESS_TEST_PORT"]), user="root",
                           password=os.environ["PM_ACCESS_TEST_PASSWORD"], database="pm_engineering_test",
                           charset="utf8mb4", cursorclass=DictCursor, autocommit=False)


def seed():
    engine.ensure_schema()
    conn = connect()
    assert conn.db == b"pm_engineering_test"
    try:
        with conn.cursor() as cur:
            for table in ("board_row_history", "board_row_edits", "board_dataset_rows", "board_files",
                          "board_action_log", "board_access_grants", "board_role_policies", "board_user_state"):
                cur.execute(f"DELETE FROM `{table}`")
            for role, permissions, pages in [
                ("工程部", ["查看本人项目", "编辑/导出"], ["engineering", "data"]),
                ("IT部", ["查看本人项目", "编辑/导出"], ["it", "data"]),
                ("Admin", ["查看全部项目", "编辑/导出"], ["overview", "it", "engineering", "data", "log"]),
                ("PMO", ["查看全部项目", "编辑/导出"], ["overview", "data", "log"]),
                ("董事长", ["查看全部项目", "编辑/导出"], ["overview", "data"]),
                ("项目负责人", ["查看本人项目", "编辑/导出"], ["overview", "data"]),
            ]:
                cur.execute("INSERT INTO `board_role_policies` (`role`,`permissions`,`allowed_pages`) VALUES (%s,%s,%s)",
                            (role,json.dumps(permissions),json.dumps(pages)))
                for suffix in (("1", "2") if role == "工程部" else ("1",)):
                    uid = role + suffix
                    cur.execute("INSERT INTO `board_access_grants` "
                                "(`user_id`,`board_person_name`,`role`,`permissions`,`allowed_pages`) VALUES (%s,%s,%s,%s,%s)",
                                (uid,uid,role,json.dumps(permissions),json.dumps(pages)))
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def engineering_db(monkeypatch):
    if not os.environ.get("PM_ACCESS_TEST_PORT"):
        pytest.skip("未配置隔离MySQL：PM_ACCESS_TEST_PORT")
    monkeypatch.setattr(engine, "get_conn", connect)
    monkeypatch.setattr(deps, "PERMISSIONS", PermissionDirectory(connect))
    seed()
    return parse_workbook(DEFAULT_SOURCE)[0]


def client(role="工程部", suffix="1"):
    c=TestClient(app)
    uid=role+suffix
    c.cookies.set(SESSION_COOKIE_NAME,encode_session(Principal(uid,uid),secret=TEST_SECRET,max_age=3600))
    return c


def _ui_text(viewer):
    response = viewer.get("/api/ui-context")
    assert response.status_code == 200, response.text
    return response.text


def test_initialization_race_and_repeat_preserves_edits_and_tombstones(engineering_db):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:engine.initialize_engineering_worklist(engineering_db),range(2)))
    assert sorted(r["state"] for r in results)==["already_initialized","initialized"]
    key=engineering_db[0]["id"]
    engine.apply_row_edits([{"dataset":DATASET,"rowKey":key,"version":1,"patch":{"progressNote":"人工修改保留"}}],"工程部1")
    engine.soft_delete_row(DATASET,key,"工程部1",version=2)
    assert engine.initialize_engineering_worklist(engineering_db)["state"]=="already_initialized"
    assert len(engine.fetch_dataset_rows_with_keys((DATASET,))[DATASET])==2
    assert engine.engineering_worklist_history(key)["total"]==3


def test_failed_initialization_rolls_back_rows_history_and_source_audit(engineering_db):
    with pytest.raises(pymysql.MySQLError):
        engine.initialize_engineering_worklist([engineering_db[0],{**engineering_db[1],"id":"x"*192}])
    assert not engine.fetch_dataset_rows_with_keys((DATASET,)).get(DATASET)
    with connect() as conn, conn.cursor() as cur:
        for table in ("board_row_history","board_action_log"):
            cur.execute(f"SELECT COUNT(*) AS n FROM `{table}`")
            assert cur.fetchone()["n"]==0


def test_versions_batch_rollback_and_history_pagination(engineering_db):
    engine.initialize_engineering_worklist(engineering_db)
    first,second=client(),client(suffix="2")
    key=engineering_db[0]["id"]
    change={"dataset":DATASET,"rowKey":key,"version":1,"patch":{"progressPct":80,"progressNote":"第一行\n第二行"}}
    assert first.post("/api/edits",json={"changes":[change]}).status_code==200
    assert second.post("/api/edits",json={"changes":[change]}).status_code==409
    with pytest.raises(ValueError):
        engine.apply_row_edits([{**change,"version":2,"patch":{"progressPct":90}},
                                {**change,"rowKey":"missing"}],"工程部1")
    assert dict(engine.fetch_dataset_rows_with_keys((DATASET,))[DATASET])[key]["progressPct"]==80
    for version in range(2,53):
        engine.apply_row_edits([{**change,"version":version,"patch":{"progressNote":str(version)}}],"工程部1","工程测试")
    history=first.get(f"/api/engineering-worklist/{key}/history").json()
    assert history["total"]==53 and len(history["items"])==50
    assert len(first.get(f"/api/engineering-worklist/{key}/history?page=2").json()["items"])==3


def test_import_merge_tombstones_identity_and_percent_roundtrip(engineering_db):
    engine.initialize_engineering_worklist(engineering_db)
    c=client()
    key,deleted=engineering_db[0]["id"],engineering_db[1]["id"]
    engine.soft_delete_row(DATASET,deleted,"工程部1",version=1)
    token=engine.dataset_tokens((DATASET,))[DATASET]
    body={"rows":[{"id":key,"progressPct":50,"progressNote":"","workItem":""}],"baseToken":token}
    response=c.put(f"/api/datasets/{DATASET}",json=body)
    assert response.status_code==200,response.text
    rows=dict(engine.fetch_dataset_rows_with_keys((DATASET,))[DATASET])
    assert len(rows)==2 and rows[key]["progressPct"]==50
    assert rows[key]["workItem"]==engineering_db[0]["workItem"]
    assert rows[key]["progressNote"]==engineering_db[0]["progressNote"]
    assert c.put(f"/api/datasets/{DATASET}",json=body).status_code==409
    for identifier in (deleted,"f"*32):
        assert c.put(f"/api/datasets/{DATASET}",json={"rows":[{"id":identifier,"workItem":"伪造"}],
            "baseToken":engine.dataset_tokens((DATASET,))[DATASET]}).status_code==422
    assert len(engine.engineering_worklist_history(deleted)["items"])==2
    body={"rows":[{"workItem":"新增工作项","progressPct":0}],"baseToken":engine.dataset_tokens((DATASET,))[DATASET]}
    assert c.put(f"/api/datasets/{DATASET}",json=body).status_code==200
    assert len(engine.fetch_dataset_rows_with_keys((DATASET,))[DATASET])==3


def test_any_row_change_invalidates_token_even_below_max_version(engineering_db):
    engine.initialize_engineering_worklist(engineering_db)
    first,second=engineering_db[0]["id"],engineering_db[1]["id"]
    for version in range(1,5):
        engine.apply_row_edits([{"dataset":DATASET,"rowKey":first,"version":version,"patch":{"progressNote":str(version)}}],"工程部1")
    before=engine.dataset_tokens((DATASET,))[DATASET]
    engine.apply_row_edits([{"dataset":DATASET,"rowKey":second,"version":1,"patch":{"progressPct":30}}],"工程部1")
    assert engine.dataset_tokens((DATASET,))[DATASET]!=before


@pytest.mark.parametrize("role",["IT部","PMO","董事长","项目负责人"])
def test_all_exits_deny_unauthorized_and_old_sessions(engineering_db,role):
    engine.initialize_engineering_worklist(engineering_db)
    key=engineering_db[0]["id"]
    private="ENGINEERING_PRIVATE_SENTINEL"
    c,other=client(),client(role)
    engine.apply_row_edits([{"dataset":DATASET,"rowKey":key,"version":1,"patch":{"progressNote":private}}],"工程部1")
    assert private not in _ui_text(other)
    assert key not in _ui_text(other)
    assert not other.get("/api/datasets").json().get(DATASET)
    assert other.get(f"/api/engineering-worklist/{key}/history").status_code==403
    export=c.post("/api/files",json={"category":"dataset","dataset":DATASET,"filename":"工程.csv","content":"项目,进度说明\n测试,"+private})
    assert export.status_code==200,export.text
    file_id=export.json()["fileId"]
    assert other.get(f"/api/files/{file_id}").status_code==404
    assert all(r["id"]!=file_id for r in other.get("/api/files").json()["files"])
    assert client(suffix="2").get(f"/api/files/{file_id}").status_code==200
    with connect() as conn,conn.cursor() as cur:
        cur.execute("UPDATE board_role_policies SET allowed_pages='[\"data\"]' WHERE role='工程部'")
        conn.commit()
    assert c.get(f"/api/engineering-worklist/{key}/history").status_code==403
    assert c.get(f"/api/files/{file_id}").status_code==404


def test_mixed_it_engineering_lock_order_and_two_row_saves(engineering_db):
    engine.initialize_engineering_worklist(engineering_db)
    engine.create_dataset_row("it_projects","i"*32,{"id":"i"*32,"site":"成都","projectName":"测试","reportYm":"2026-10"},"Admin1")
    changes=[{"dataset":DATASET,"rowKey":engineering_db[0]["id"],"patch":{"progressPct":20}},
             {"dataset":"it_projects","rowKey":"i"*32,"patch":{"progressPct":20}}]
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(engine.apply_row_edits,items,"Admin1") for items in (changes,list(reversed(changes)))]
        for future in futures:
            future.result(timeout=20)
    rows=engine.fetch_dataset_rows_with_versions((DATASET,"it_projects"))
    assert rows[DATASET][0][2]==rows["it_projects"][0][2]==3


def test_activation_is_versioned_preserves_members_and_does_not_regrant(engineering_db,tmp_path):
    from scripts import activate_engineering_worklist as activation
    with connect() as conn,conn.cursor() as cur:
        cur.execute("DELETE FROM board_role_policies WHERE role='工程部'")
        cur.execute("SELECT user_id,role FROM board_access_grants ORDER BY user_id")
        members=cur.fetchall()
        conn.commit()
    before=activation.inspect(connect)
    versions={role:p["policyVersion"] for role,p in before["policies"].items()}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:activation.apply(versions,connect,tmp_path),range(2)))
    assert sorted(r["state"] for r in results)==["activated","active"]
    assert len(list(tmp_path.glob("*.json")))==1
    with connect() as conn,conn.cursor() as cur:
        cur.execute("SELECT user_id,role FROM board_access_grants ORDER BY user_id")
        assert cur.fetchall()==members
        cur.execute("SELECT COUNT(*) AS n FROM board_action_log WHERE action='工程部能力启用'")
        assert cur.fetchone()["n"]==1
        cur.execute("UPDATE board_role_policies SET allowed_pages='[\"data\"]',permissions='[\"查看本人项目\"]',version=version+1 WHERE role='工程部'")
        conn.commit()
    again=activation.inspect(connect)
    assert again["state"]=="active"
    assert again["policies"]["工程部"]["after"]==again["policies"]["工程部"]["before"]
    assert activation.apply(versions,connect,tmp_path)["state"]=="active"
    assert "engineering_worklist" not in deps.PERMISSIONS.grant_for("工程部1").allowed_datasets


def test_activation_conflict_and_audit_failure_roll_back(engineering_db,tmp_path):
    from scripts import activate_engineering_worklist as activation
    from db.access import GrantConflict
    before=activation.inspect(connect)
    versions={role:p["policyVersion"] for role,p in before["policies"].items()}
    with pytest.raises(GrantConflict):
        activation.apply({**versions,"Admin":0},connect,tmp_path)
    with connect() as conn,conn.cursor() as cur:
        cur.execute("CREATE TRIGGER engineering_activation_fail BEFORE INSERT ON board_action_log FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='isolated audit failure'")
        conn.commit()
    try:
        with pytest.raises(pymysql.MySQLError):
            activation.apply(versions,connect,tmp_path)
        assert activation.inspect(connect)==before
    finally:
        with connect() as conn,conn.cursor() as cur:
            cur.execute("DROP TRIGGER engineering_activation_fail")
            conn.commit()


def test_snapshot_failure_rolls_back_import(engineering_db):
    engine.initialize_engineering_worklist(engineering_db)
    token=engine.dataset_tokens((DATASET,))[DATASET]
    with connect() as conn,conn.cursor() as cur:
        cur.execute("CREATE TRIGGER engineering_snapshot_fail BEFORE INSERT ON board_files FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='isolated snapshot failure'")
        conn.commit()
    try:
        response=client().put(f"/api/datasets/{DATASET}",json={"rows":[{"id":engineering_db[0]["id"],"progressPct":99}],"baseToken":token})
        assert response.status_code==503
        assert engine.dataset_tokens((DATASET,))[DATASET]==token
        assert engine.engineering_worklist_history(engineering_db[0]["id"])["total"]==1
    finally:
        with connect() as conn,conn.cursor() as cur:
            cur.execute("DROP TRIGGER engineering_snapshot_fail")
            conn.commit()
