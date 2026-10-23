# -*- coding: utf-8 -*-
"""仅使用本机隔离库pm_finance_test，不能连接业务库。"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pymysql
import pytest
from pymysql.cursors import DictCursor

from db import engine


def connect():
    return pymysql.connect(host="127.0.0.1", port=int(os.environ["PM_FINANCE_TEST_PORT"]),
                           user="root", password=os.environ["PM_FINANCE_TEST_PASSWORD"],
                           database="pm_finance_test", charset="utf8mb4",
                           cursorclass=DictCursor, autocommit=False, read_timeout=15)


@pytest.fixture
def finance_db(monkeypatch):
    if not os.environ.get("PM_FINANCE_TEST_PORT"):
        pytest.skip("未配置隔离财务MySQL：PM_FINANCE_TEST_PORT")
    monkeypatch.setattr(engine, "get_conn", connect)
    engine.ensure_schema()
    c = connect()
    try:
        with c.cursor() as q:
            for table in ["board_dataset_rows", "board_row_edits", "board_row_history",
                          "board_files", "board_action_log"]:
                q.execute("DELETE FROM " + table)
        c.commit()
    finally:
        c.close()
    return seed


def seed(projects=None, monthly=None, baseline=None):
    c = connect()
    try:
        with c.cursor() as q:
            data = {"projects": projects or [{"code": "A", "name": "原项目", "pre": 50,
                                               "yrB": 300, "yrS": 100, "totS": 150}],
                    "monthly": monthly or [],
                    "meta": [{"yearBudget": 500, **({} if baseline is False else
                              {"financeBaseline": baseline if baseline is not None else
                               {"asOf": "2026-09", "amounts": {"A": 100}, "sourceHash": "seed"}})}]}
            for ds, rows in data.items():
                for i, row in enumerate(rows):
                    key = ("meta" if ds == "meta" else
                           row["code"] if ds == "projects" else row["code"] + "|" + row["ym"])
                    q.execute("INSERT INTO board_dataset_rows "
                              "(dataset,row_key,row_index,payload) VALUES (%s,%s,%s,%s)",
                              (ds, key, i, json.dumps(row, ensure_ascii=False)))
        c.commit()
    finally:
        c.close()


def data():
    return {ds: {key: row for key, row in rows}
            for ds, rows in engine.fetch_dataset_rows_with_keys(("projects", "monthly", "meta")).items()}


@pytest.mark.parametrize("ym", ["2026-09", "2026-09-01", "2026-08", "2025-12"])
def test_monthly_create_rechecks_cutoff_inside_write(finance_db, ym):
    finance_db()
    with pytest.raises(ValueError, match="2026-09"):
        engine.create_dataset_row("monthly", "A|" + ym, {"code": "A", "ym": ym, "amt": 20}, "test")
    assert not data().get("monthly")
    assert data()["projects"]["A"]["yrS"] == 100


def test_monthly_create_edit_and_clear_are_atomic_with_recompute(finance_db):
    finance_db()
    engine.create_dataset_row("monthly", "A|2026-10", {"code": "A", "ym": "2026-10", "amt": 20}, "test")
    assert data()["projects"]["A"]["yrS"] == 120
    assert data()["projects"]["A"]["totS"] == 170
    engine.apply_row_edits([{"dataset": "monthly", "rowKey": "A|2026-10",
                             "patch": {"amt": 25}, "version": 1}], "test")
    assert data()["projects"]["A"]["yrS"] == 125
    engine.replace_dataset("monthly", [], updated_by="test")
    assert data()["projects"]["A"]["yrS"] == 100
    assert data()["meta"]["meta"]["spendAll"] == 100


def test_project_spend_cannot_be_forged_but_budget_is_editable(finance_db):
    finance_db()
    with pytest.raises(ValueError, match="支出"):
        engine.apply_row_edits([{"dataset": "projects", "rowKey": "A",
                                 "patch": {"yrS": 999}, "version": 1}], "test")
    engine.apply_row_edits([{"dataset": "projects", "rowKey": "A",
                             "patch": {"yrB": 400, "yrS": 100, "totS": 150}, "version": 1}], "test")
    assert data()["projects"]["A"]["yrB"] == 400
    assert data()["projects"]["A"]["yrS"] == 100


def test_project_replace_cannot_erase_protected_spending(finance_db):
    finance_db()
    with pytest.raises(ValueError, match="支出"):
        engine.replace_dataset("projects", [("A", {"code": "A", "yrB": 400})], updated_by="test")
    assert data()["projects"]["A"]["yrS"] == 100


def test_monthly_edit_rejects_covered_legacy_row_and_rolls_back_whole_batch(finance_db):
    finance_db(monthly=[{"code": "A", "ym": "2026-09-01", "amt": 20}])
    with pytest.raises(ValueError, match="2026-09"):
        engine.apply_row_edits([
            {"dataset": "projects", "rowKey": "A", "patch": {"name": "不应保存"}, "version": 1},
            {"dataset": "monthly", "rowKey": "A|2026-09-01", "patch": {"amt": 25}, "version": 1},
        ], "test")
    assert data()["projects"]["A"]["name"] == "原项目"
    assert data()["monthly"]["A|2026-09-01"]["amt"] == 20


def source_file(tmp_path):
    from openpyxl import Workbook
    from data.annual_finance import read_workbook
    w = Workbook()
    s = w.create_sheet("1-9月预算执行")
    s.append(["2026年1-9月预算执行汇总表（单位：万元）"])
    s.append(["科室", "项目", "年度预算", "1-9月实际"])
    s.append(["一室", "A", 300, 100])
    s.append(["二室", "B", 40, 20])
    s.append(["合计", None, 340, 120])
    path = tmp_path / "source.xlsx"
    w.save(path)
    return read_workbook(path), path.read_bytes()


def before_reset(finance_db):
    finance_db(baseline=False, monthly=[{"code": "A", "ym": "2026-07", "amt": 10},
                                        {"code": "A", "ym": "2026-08", "amt": 20}])


def reset(source, content):
    preview = engine.refresh_annual_finance(source)
    return engine.refresh_annual_finance(source, source_bytes=content,
                                         expected_fingerprint=preview["fingerprint"], apply=True, actor="测试操作人")


def raw_state():
    c = connect()
    try:
        with c.cursor() as q:
            out = {}
            for table in ["board_dataset_rows", "board_row_edits", "board_row_history",
                          "board_files", "board_action_log"]:
                q.execute("SELECT * FROM " + table + " ORDER BY id")
                out[table] = q.fetchall()
            return out
    finally:
        c.close()


def test_preview_no_write_apply_and_idempotence_after_october(finance_db, tmp_path):
    before_reset(finance_db)
    source, content = source_file(tmp_path)
    before = raw_state()
    preview = engine.refresh_annual_finance(source)
    assert preview["state"] == "preview" and preview["monthlyCount"] == 2
    assert raw_state() == before
    applied = reset(source, content)
    assert applied["state"] == "applied"
    assert not data().get("monthly")
    assert data()["projects"]["A"]["yrS"] == 100
    assert data()["projects"]["A"]["totS"] == 150
    assert data()["projects"]["A"]["name"] == "原项目"
    assert data()["meta"]["meta"]["financeBaseline"]["amounts"] == {"A": 100, "B": 20}
    assert data()["meta"]["meta"]["nonProj"] == 20
    assert data()["meta"]["meta"]["otherBudget"] == 40
    snapshot = engine.fetch_file(applied["snapshotId"])
    assert json.loads(snapshot["content_text"])["before"]["rows"]
    assert any(x["action"] == "年度财务覆盖" for x in raw_state()["board_action_log"])
    engine.create_dataset_row("monthly", "A|2026-10", {"code": "A", "ym": "2026-10", "amt": 25}, "test")
    before_repeat = raw_state()
    assert engine.refresh_annual_finance(source, source_bytes=content, apply=True)["state"] == "already_applied"
    assert raw_state() == before_repeat
    assert data()["projects"]["A"]["yrS"] == 125


@pytest.mark.parametrize("stage", ["snapshot", "source", "projects", "meta", "monthly"])
def test_every_reset_stage_rolls_back_entire_operation(finance_db, tmp_path, monkeypatch, stage):
    before_reset(finance_db)
    source, content = source_file(tmp_path)
    before = raw_state()
    if stage in ["snapshot", "source"]:
        original = engine._finance_file
        def fail_file(cur, kind, *args, **kwargs):
            result = original(cur, kind, *args, **kwargs)
            if kind == ("snapshot" if stage == "snapshot" else "import"):
                raise RuntimeError("故障注入")
            return result
        monkeypatch.setattr(engine, "_finance_file", fail_file)
    elif stage in ["projects", "meta"]:
        original = engine._write_finance_payload
        def fail_payload(cur, ds, *args, **kwargs):
            result = original(cur, ds, *args, **kwargs)
            if ds == stage:
                raise RuntimeError("故障注入")
            return result
        monkeypatch.setattr(engine, "_write_finance_payload", fail_payload)
    else:
        original = engine._clear_finance_monthly
        def fail_clear(*args, **kwargs):
            original(*args, **kwargs)
            raise RuntimeError("故障注入")
        monkeypatch.setattr(engine, "_clear_finance_monthly", fail_clear)
    with pytest.raises(RuntimeError, match="故障注入"):
        reset(source, content)
    assert raw_state() == before


def test_restore_all_datasets_and_monotonic_versions(finance_db, tmp_path):
    before_reset(finance_db)
    source, content = source_file(tmp_path)
    old = data()
    applied = reset(source, content)
    after_versions = {k: v for k, _r, v in engine.fetch_dataset_rows_with_versions(("projects",))["projects"]}
    preview = engine.restore_annual_finance(applied["snapshotId"])
    assert preview["state"] == "restore_preview"
    restored = engine.restore_annual_finance(applied["snapshotId"], apply=True,
                                            expected_fingerprint=preview["fingerprint"], actor="恢复人")
    assert restored["state"] == "restored"
    assert data() == old
    assert all(v > after_versions[k] for k, _r, v
               in engine.fetch_dataset_rows_with_versions(("projects",))["projects"])
    assert any(x["action"] == "年度财务恢复" for x in raw_state()["board_action_log"])


def test_restore_refuses_new_changes_and_corrupt_snapshot(finance_db, tmp_path):
    before_reset(finance_db)
    source, content = source_file(tmp_path)
    applied = reset(source, content)
    engine.create_dataset_row("monthly", "A|2026-10", {"code": "A", "ym": "2026-10", "amt": 25}, "test")
    current = raw_state()
    with pytest.raises(ValueError, match="变化"):
        engine.restore_annual_finance(applied["snapshotId"], apply=True)
    assert raw_state() == current
    c = connect()
    try:
        with c.cursor() as q:
            q.execute("UPDATE board_files SET content_text=%s WHERE id=%s", ("{}", applied["snapshotId"]))
        c.commit()
    finally:
        c.close()
    with pytest.raises(ValueError, match="校验"):
        engine.restore_annual_finance(applied["snapshotId"])


def test_stale_preview_or_newer_month_blocks_first_reset(finance_db, tmp_path):
    before_reset(finance_db)
    source, content = source_file(tmp_path)
    preview = engine.refresh_annual_finance(source)
    engine.apply_row_edits([{"dataset": "projects", "rowKey": "A", "patch": {"yrB": 301}, "version": 1}], "test")
    before = raw_state()
    with pytest.raises(ValueError, match="变化"):
        engine.refresh_annual_finance(source, source_bytes=content, apply=True,
                                      expected_fingerprint=preview["fingerprint"])
    assert raw_state() == before
    engine.create_dataset_row("monthly", "A|2026-10", {"code": "A", "ym": "2026-10", "amt": 1}, "test")
    before = raw_state()
    with pytest.raises(ValueError, match="范围"):
        engine.refresh_annual_finance(source)
    assert raw_state() == before


@pytest.mark.parametrize("operation", ["create_old", "append_old", "edit_old", "replace_october",
                                       "create_project", "delete_project"])
def test_reset_serializes_all_financial_writers(finance_db, tmp_path, monkeypatch, operation):
    before_reset(finance_db)
    source, content = source_file(tmp_path)
    preview = engine.refresh_annual_finance(source)
    entered, release, started = Event(), Event(), Event()
    original = engine._clear_finance_monthly

    def paused_clear(*args, **kwargs):
        entered.set()
        assert release.wait(8), "测试没有释放覆盖事务"
        return original(*args, **kwargs)
    monkeypatch.setattr(engine, "_clear_finance_monthly", paused_clear)

    def writer():
        started.set()
        if operation == "create_old":
            return engine.create_dataset_row("monthly", "A|2026-09", {"code": "A", "ym": "2026-09", "amt": 1}, "writer")
        if operation == "append_old":
            return engine.append_dataset_row("monthly", "A|2026-09", {"code": "A", "ym": "2026-09", "amt": 1}, "writer")
        if operation == "edit_old":
            return engine.apply_row_edits([{"dataset": "monthly", "rowKey": "A|2026-07",
                                            "patch": {"amt": 999}, "version": 1}], "writer")
        if operation == "replace_october":
            return engine.replace_dataset("monthly", [("A|2026-10", {"code": "A", "ym": "2026-10", "amt": 1})],
                                           updated_by="writer")
        if operation == "create_project":
            return engine.create_dataset_row("projects", "B", {"code": "B", "name": "新项目"}, "writer")
        return engine.delete_project_cascade("A", {"A"}, "writer")

    with ThreadPoolExecutor(max_workers=2) as pool:
        apply_future = pool.submit(engine.refresh_annual_finance, source, source_bytes=content,
                                   expected_fingerprint=preview["fingerprint"], apply=True)
        assert entered.wait(8), "覆盖未进入持锁阶段"
        write_future = pool.submit(writer)
        assert started.wait(8)
        release.set()
        assert apply_future.result(timeout=15)["state"] == "applied"
        if operation.endswith("_old"):
            with pytest.raises(ValueError):
                write_future.result(timeout=15)
        else:
            write_future.result(timeout=15)
    state = data()
    assert state["meta"]["meta"]["spendAll"] == (121 if operation == "replace_october" else 120)
    assert all(row["ym"][:7] > "2026-09" for row in state.get("monthly", {}).values())
    if operation == "create_project":
        assert state["projects"]["B"]["yrS"] == 20
        assert state["meta"]["meta"]["nonProj"] == 0
    if operation == "delete_project":
        assert not state.get("projects")
        assert state["meta"]["meta"]["nonProj"] == 120


def test_542_monthly_rows_are_cleared_and_snapshot_hash_verifies(finance_db, tmp_path):
    import hashlib
    finance_db(baseline=False, monthly=[{"code": "C" + str(i), "ym": ym, "amt": 1}
                                        for i in range(271) for ym in ["2026-07", "2026-08"]])
    source, content = source_file(tmp_path)
    applied = reset(source, content)
    assert applied["monthlyCount"] == 542
    assert not data().get("monthly")
    archived = engine.fetch_file(applied["snapshotId"])
    assert hashlib.sha256(archived["content_text"].encode("utf-8")).hexdigest() == archived["content_hash"]
    assert sum(r["dataset"] == "monthly" for r in json.loads(archived["content_text"])["before"]["rows"]) == 542


def test_restore_failure_rolls_back_all_restored_rows(finance_db, tmp_path, monkeypatch):
    before_reset(finance_db)
    source, content = source_file(tmp_path)
    applied = reset(source, content)
    preview = engine.restore_annual_finance(applied["snapshotId"])
    before = raw_state()
    original = engine._restore_finance_row
    def fail(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("恢复故障")
    monkeypatch.setattr(engine, "_restore_finance_row", fail)
    with pytest.raises(RuntimeError, match="恢复故障"):
        engine.restore_annual_finance(applied["snapshotId"], expected_fingerprint=preview["fingerprint"], apply=True)
    assert raw_state() == before


def test_cli_preview_apply_repeat_and_restore(finance_db, tmp_path, capsys):
    from scripts.refresh_annual_finance import main
    before_reset(finance_db)
    source_file(tmp_path)
    path = str(tmp_path / "source.xlsx")
    before = raw_state()
    main(["--excel", path])
    assert "只读预检，未写库" in capsys.readouterr().out
    assert raw_state() == before
    main(["--excel", path, "--apply"])
    output = capsys.readouterr().out
    assert "月度有效0行" in output and "总支出120" in output
    snapshot_id = data()["meta"]["meta"]["financeBaseline"]["snapshotId"]
    main(["--excel", path, "--apply"])
    assert "同一来源已执行，未修改数据" in capsys.readouterr().out
    main(["--restore", str(snapshot_id)])
    assert "只读恢复预检，未写库" in capsys.readouterr().out
    main(["--restore", str(snapshot_id), "--apply"])
    assert "整体恢复完成" in capsys.readouterr().out
    assert len(data()["monthly"]) == 2


def test_http_rejects_forged_spend_and_covered_month(finance_db):
    from fastapi.testclient import TestClient
    from api import deps
    from api.main import app
    from auth.permissions import BoardGrant, PERM_EDIT_EXPORT, PERM_VIEW_ALL
    from auth.session import Principal, SESSION_COOKIE_NAME, encode_session
    from tests.test_api import FakeDirectory
    from tests.conftest import TEST_SECRET
    finance_db()
    c = TestClient(app)
    grant = BoardGrant(user_id="finance-test", display_name="财务测试", role="PMO",
                       board_role="项目管理员(PMO)", permissions=frozenset([PERM_EDIT_EXPORT, PERM_VIEW_ALL]))
    from unittest.mock import patch
    with patch.object(deps, "PERMISSIONS", FakeDirectory({"finance-test": grant})):
        c.cookies.set(SESSION_COOKIE_NAME, encode_session(Principal("finance-test", "财务测试"),
                                                         secret=TEST_SECRET, max_age=3600))
        before = data()
        response = c.post("/api/edits", json={"changes": [{"dataset": "projects", "rowKey": "A",
                                                           "patch": {"yrS": 999}, "version": 1}]})
        assert response.status_code == 422 and "支出" in response.json()["detail"]
        response = c.post("/api/rows", json={"dataset": "monthly",
                                              "payload": {"code": "A", "ym": "2026-09", "amt": 20}})
        assert response.status_code == 422 and "2026-09" in response.json()["detail"]
        response = c.put("/api/datasets/monthly", json={"rows": [{"code": "A", "ym": "2026-09-01", "amt": 20}]})
        assert response.status_code == 422 and "2026-09" in response.json()["detail"]
        assert data() == before
        response = c.post("/api/edits", json={"changes": [{"dataset": "projects", "rowKey": "A",
                                                           "patch": {"yrB": 400, "yrS": 100, "totS": 150},
                                                           "version": 1}], "with_payload": True})
        assert response.status_code == 200
        assert "financeBaseline" not in json.dumps(response.json())
        assert response.json()["payload"]["spendSources"] == {"A": "2026-09"}


def test_overlays_preserved_by_reset_and_restored_as_one_batch(finance_db, tmp_path):
    before_reset(finance_db)
    conn = connect()
    try:
        with conn.cursor() as cur:
            for ds, key, patch in [("projects", "A", {"name": "覆盖层项目名", "totB": 999}),
                                   ("monthly", "A|2026-08", {"amt": 22})]:
                cur.execute("INSERT INTO board_row_edits (dataset,row_key,patch,edited_by,edited_by_name) "
                            "VALUES (%s,%s,%s,%s,%s)", (ds, key, json.dumps(patch, ensure_ascii=False), "old-user", "原编辑人"))
            cur.execute("INSERT INTO board_row_history (dataset,row_key,patch_before,patch_after,actor) "
                        "VALUES ('projects','A','{}','{}','old-user')")
            engine._finance_log(cur, "原有业务操作", "需要保留的原日志", "old-user")
        conn.commit()
    finally:
        conn.close()
    before = raw_state()
    source, content = source_file(tmp_path)
    applied = reset(source, content)
    assert {r["id"] for r in before["board_action_log"]} <= {r["id"] for r in raw_state()["board_action_log"]}
    assert data()["projects"]["A"]["name"] == "覆盖层项目名"
    assert data()["projects"]["A"]["totB"] == 999
    assert not raw_state()["board_row_edits"]
    old_history = {r["id"] for r in before["board_row_history"]}
    assert old_history <= {r["id"] for r in raw_state()["board_row_history"]}
    preview = engine.restore_annual_finance(applied["snapshotId"])
    engine.restore_annual_finance(applied["snapshotId"], apply=True, expected_fingerprint=preview["fingerprint"])
    restored = raw_state()
    for old, new in zip(before["board_dataset_rows"], restored["board_dataset_rows"]):
        for field in ["id", "dataset", "row_key", "row_index", "payload", "deleted_at"]:
            assert old[field] == new[field]
        assert new["version"] >= old["version"]
    def overlay_values(rows):
        return {(r["dataset"], r["row_key"]): {k: v for k, v in r.items() if k != "id"} for r in rows}
    assert overlay_values(restored["board_row_edits"]) == overlay_values(before["board_row_edits"])


def test_end_to_end_reset_reimport_correction_and_next_year(finance_db, tmp_path):
    before_reset(finance_db)
    source, content = source_file(tmp_path)
    applied = reset(source, content)
    engine.refresh_finance("test")
    assert data()["projects"]["A"]["yrS"] == 100
    rows = [("A|2026-10", {"code": "A", "ym": "2026-10", "amt": 20})]
    for _ in range(2):
        engine.replace_dataset("monthly", rows, updated_by="test")
        assert data()["projects"]["A"]["yrS"] == 120
        assert data()["meta"]["meta"]["spendAll"] == 140
    version = engine.fetch_dataset_rows_with_versions(("monthly",))["monthly"][0][2]
    engine.apply_row_edits([{"dataset": "monthly", "rowKey": "A|2026-10", "version": version, "patch": {"amt": 25}}], "test")
    assert data()["projects"]["A"]["yrS"] == 125
    assert data()["projects"]["A"]["totS"] == 175
    engine.create_dataset_row("monthly", "A|2027-01", {"code": "A", "ym": "2027-01", "amt": 7}, "test")
    assert data()["projects"]["A"]["yrS"] == 7
    assert data()["projects"]["A"]["totS"] == 182
    assert data()["meta"]["meta"]["asOf"] == "2027-01"
    before = raw_state()
    with pytest.raises(ValueError, match="变化"):
        engine.restore_annual_finance(applied["snapshotId"])
    assert raw_state() == before


@pytest.mark.parametrize("ym", ["2025-12", "2026-10"])
def test_first_reset_refuses_months_outside_confirmed_clear_range(finance_db, tmp_path, ym):
    finance_db(baseline=False, monthly=[{"code": "A", "ym": ym, "amt": 1}])
    source, content = source_file(tmp_path)
    before = raw_state()
    with pytest.raises(ValueError, match="范围"):
        engine.refresh_annual_finance(source)
    assert raw_state() == before
