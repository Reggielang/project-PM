# -*- coding: utf-8 -*-
"""真实事务验收：只允许本机固定隔离库pm_staff_efficiency_test。"""
import json
import os
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor

import pymysql
import pytest
from pymysql.cursors import DictCursor
from fastapi.testclient import TestClient

from api import deps
from api.main import app
from auth.identity import DepartmentResolver
from auth.permissions import PermissionDirectory
from auth.session import Principal, SESSION_COOKIE_NAME, encode_session
from data import staff_efficiency as staff
from db import engine
from tests.conftest import TEST_SECRET

TEST_DATABASE = "pm_staff_efficiency_test"


def connect():
    host = os.environ.get("PM_ACCESS_TEST_HOST", "127.0.0.1")
    if host != "127.0.0.1":
        raise RuntimeError("只允许本机隔离数据库")
    return pymysql.connect(host=host, port=int(os.environ["PM_ACCESS_TEST_PORT"]), user="root",
                           password=os.environ["PM_ACCESS_TEST_PASSWORD"], database=TEST_DATABASE,
                           charset="utf8mb4", cursorclass=DictCursor, autocommit=False)


def seed():
    engine.ensure_schema()
    with connect() as conn, conn.cursor() as cur:
        assert conn.db == TEST_DATABASE.encode()
        for table in ("board_row_history", "board_row_edits", "board_dataset_rows", "board_files",
                      "board_action_log", "board_access_grants", "board_role_policies", "board_user_state"):
            cur.execute(f"DELETE FROM `{table}`")
        for role, view, name in [("Admin", "查看全部项目", "管理员"),
                                 ("科室主任", "查看本科室项目", "一室主任"),
                                 ("项目负责人", "查看本人项目", "负责人甲")]:
            permissions, pages = [view, "编辑/导出"], ["staff", "data"]
            cur.execute("INSERT INTO board_role_policies (role,permissions,allowed_pages) VALUES (%s,%s,%s)",
                        (role,json.dumps(permissions),json.dumps(pages)))
            cur.execute("INSERT INTO board_access_grants (user_id,board_person_name,role,permissions,allowed_pages) VALUES (%s,%s,%s,%s,%s)",
                        (role,name,role,json.dumps(permissions),json.dumps(pages)))
        for code, owner in [("AB300", "负责人甲"), ("CR287/CA288", "其他负责人")]:
            cur.execute("INSERT INTO board_dataset_rows (dataset,row_key,row_index,payload) VALUES ('projects',%s,0,%s)",
                        (code,json.dumps({"code":code,"name":code,"owner":owner,"dept":"化学研究一室","team":[]})))
        conn.commit()


@pytest.fixture
def staff_db(monkeypatch):
    if not os.environ.get("PM_ACCESS_TEST_PORT"):
        pytest.skip("未配置隔离MySQL：PM_ACCESS_TEST_PORT")
    monkeypatch.setattr(engine,"get_conn",connect)
    monkeypatch.setattr(deps,"PERMISSIONS",PermissionDirectory(connect))
    monkeypatch.setattr(deps,"DEPARTMENTS",DepartmentResolver(resolver=lambda people:[
        {"department_name":"化学研究一室","lookup_status":"OK"}]))
    seed()
    return staff.read_workbook(staff.DEFAULT_SOURCE)


def client(role="Admin"):
    c=TestClient(app)
    c.cookies.set(SESSION_COOKIE_NAME,encode_session(Principal(role,role),secret=TEST_SECRET,max_age=3600))
    return c


def stored():
    return engine.fetch_dataset_rows_with_keys(staff.DATASETS)


def test_initialization_race_and_repeat_preserve_edits(staff_db):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:engine.initialize_staff_efficiency(staff_db),range(2)))
    assert sorted(r["state"] for r in results)==["already_initialized","initialized"]
    assert len(stored()[staff.DEPTS])==5 and len(stored()[staff.PROJECTS])==66
    engine.apply_row_edits([{"dataset":staff.PROJECTS,"rowKey":"一室|AB300","version":1,"patch":{"remark":"人工值"}}],"Admin")
    assert engine.initialize_staff_efficiency(staff_db)["state"]=="already_initialized"
    assert dict(stored()[staff.PROJECTS])["一室|AB300"]["remark"]=="人工值"


def test_failed_initialization_rolls_back_both_datasets_and_audit(staff_db):
    bad=deepcopy(staff_db)
    bad["projects"][1]["sourceCode"]="x"*192
    with pytest.raises(pymysql.MySQLError):
        engine.initialize_staff_efficiency(bad)
    assert not stored().get(staff.PROJECTS) and not stored().get(staff.DEPTS)
    with connect() as conn,conn.cursor() as cur:
        for table in ("board_row_history","board_action_log"):
            cur.execute(f"SELECT COUNT(*) AS n FROM `{table}`")
            assert cur.fetchone()["n"]==0


def test_roundtrip_summary_manual_total_versions_and_history(staff_db):
    engine.initialize_staff_efficiency(staff_db)
    c=client()
    change={"dataset":staff.PROJECTS,"rowKey":"一室|AB300","version":1,
            "patch":{"workloadFactor":1.2,"projectTotal":4,"sourceStage":"在研（临床阶段）\n待补充资料"}}
    response=c.post("/api/edits",json={"changes":[change],"withPayload":True})
    assert response.status_code==200,response.text
    result=response.json()["payload"]
    assert result["data"]["staff_efficiency_summary"][0]["weightedProjects"]==23
    assert result["data"]["staff_efficiency_summary"][-1]["ratio"]==2.41
    assert c.post("/api/edits",json={"changes":[change]}).status_code==409
    assert c.post("/api/edits",json={"changes":[{**change,"version":2,"patch":{"formulationPeople":8}}]}).status_code==200
    assert dict(stored()[staff.PROJECTS])["一室|AB300"]["projectTotal"]==4
    reloaded=c.get("/api/datasets").json()
    assert reloaded["staff_efficiency_summary"][0]["ratio"]==2.13
    assert reloaded[staff.PROJECTS][0]["formulationPeople"]==8
    assert reloaded[staff.PROJECTS][0]["sourceStage"]=="在研（临床阶段）\n待补充资料"
    assert reloaded[staff.PROJECTS][0]["stageCategory"]=="在研"
    with connect() as conn,conn.cursor() as cur:
        cur.execute("SELECT patch_before,patch_after,actor,actor_name FROM board_row_history WHERE dataset=%s AND row_key=%s ORDER BY id DESC LIMIT 1",(staff.PROJECTS,"一室|AB300"))
        history=cur.fetchone()
        assert json.loads(history["patch_after"])["projectTotal"]==4
        assert history["actor"]=="Admin" and history["actor_name"]=="管理员"
        assert json.loads(history["patch_after"])["sourceStage"]=="在研（临床阶段）\n待补充资料"


def test_total_capacity_rejects_admin_write_without_changing_history(staff_db):
    staff_db["depts"][-1]["capacityNote"] = "历史全所承接说明"
    engine.initialize_staff_efficiency(staff_db)
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT payload,version FROM board_dataset_rows WHERE dataset=%s AND row_key=%s",
                    (staff.DEPTS, "__all__"))
        before = cur.fetchone()
        cur.execute("SELECT COUNT(*) AS n FROM board_row_history WHERE dataset=%s AND row_key=%s",
                    (staff.DEPTS, "__all__"))
        history_before = cur.fetchone()["n"]
    c = client()
    assert c.get("/api/datasets").json()["staff_efficiency_summary"][-1]["capacityNote"] == ""
    change = {"dataset": staff.DEPTS, "rowKey": "__all__", "version": before["version"],
              "patch": {"capacityNote": "新说明"}}
    assert c.post("/api/edits", json={"changes": [change]}).status_code == 403
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT payload,version FROM board_dataset_rows WHERE dataset=%s AND row_key=%s",
                    (staff.DEPTS, "__all__"))
        assert cur.fetchone() == before
        cur.execute("SELECT COUNT(*) AS n FROM board_row_history WHERE dataset=%s AND row_key=%s",
                    (staff.DEPTS, "__all__"))
        assert cur.fetchone()["n"] == history_before


def test_bulk_failure_rolls_back_successful_first_row(staff_db):
    engine.initialize_staff_efficiency(staff_db)
    with pytest.raises(engine.RowVersionConflict):
        engine.apply_row_edits([
            {"dataset":staff.PROJECTS,"rowKey":"一室|AB300","version":1,"patch":{"remark":"不可落库"}},
            {"dataset":staff.PROJECTS,"rowKey":"一室|CA288","version":9,"patch":{"remark":"过期"}}],"Admin")
    assert dict(stored()[staff.PROJECTS])["一室|AB300"]["remark"]==""
    with connect() as conn,conn.cursor() as cur:
        cur.execute("SELECT version FROM board_dataset_rows WHERE dataset=%s AND row_key=%s",(staff.PROJECTS,"一室|AB300"))
        assert cur.fetchone()["version"]==1
        cur.execute("SELECT COUNT(*) AS n FROM board_row_history WHERE dataset=%s AND row_key=%s",(staff.PROJECTS,"一室|AB300"))
        assert cur.fetchone()["n"]==1


def test_different_rows_save_concurrently_and_roles_read_own_scope(staff_db):
    engine.initialize_staff_efficiency(staff_db)
    def update(code):
        engine.apply_row_edits([{"dataset":staff.PROJECTS,"rowKey":"一室|"+code,"version":1,"patch":{"remark":code}}],"Admin")
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(update,["AB300","CA288"]))
    current=dict(stored()[staff.PROJECTS])
    assert current["一室|AB300"]["remark"]=="AB300" and current["一室|CA288"]["remark"]=="CA288"
    director=client("科室主任").get("/api/datasets").json()
    own=client("项目负责人").get("/api/datasets").json()
    assert len(director[staff.PROJECTS])==25 and len(own[staff.PROJECTS])==1
    assert own["staff_efficiency_summary"][0]["totalN"]==1
    assert own["staff_efficiency_summary"][-1]["capacityNote"]==""
    change={"dataset":staff.DEPTS,"rowKey":"一室","version":1,"patch":{"capacityNote":"可接1个"}}
    assert client("项目负责人").post("/api/edits",json={"changes":[change]}).status_code==403
    assert client("科室主任").post("/api/edits",json={"changes":[change]}).status_code==200
