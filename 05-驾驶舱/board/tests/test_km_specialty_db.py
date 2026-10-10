# -*- coding: utf-8 -*-
"""仅在本机隔离 MySQL 运行：PM_KM_TEST_DB=1，绝不连接默认 project 库。"""
from __future__ import annotations

import base64
import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

import config
from api.main import app
from auth.permissions import PERM_EDIT_EXPORT, PERM_VIEW_ALL, PERM_VIEW_OWN
from data import km, km_stability
from db import engine, km_attachments, km_specialty, km_template_service
from tests.test_km_routes import _login


pytestmark = pytest.mark.skipif(os.environ.get("PM_KM_TEST_DB") != "1",
                                reason="需要显式指定隔离 MySQL 测试库")


@pytest.fixture
def code():
    assert config.MYSQL["host"] == "127.0.0.1"
    assert config.MYSQL["db"] == "pm_km_test"
    code = "TK" + uuid.uuid4().hex[:10].upper()
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO `board_dataset_rows` "
                        "(`dataset`, `row_key`, `payload`) VALUES ('projects', %s, %s)",
                        ("project-" + code, json.dumps({"code": code, "name": "Test project",
                                                       "dept": "Test dept", "owner": "Tester",
                                                       "team": ["Tester"]})))
        conn.commit()
    finally:
        conn.close()
    return code


@pytest.fixture
def client(monkeypatch):
    client = TestClient(app)
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT), name="Tester")
    yield client
    client.close()


def _old(module, code, *, market=""):
    row = {"code": code}
    field = {"frm": "name", "dos": "section", "dev": "task", "fda": "title"}[module]
    row[field] = "custom"
    if module == "dos":
        row["market"] = market
    row_key = km.new_row_key()
    engine.save_km_row(km.MODULES_BY_KEY[module].dataset, row_key, row, actor="test")
    return row_key, row


def _rows(module, code):
    return engine.fetch_km_rows((km.MODULES_BY_KEY[module].dataset,), (code,)).get(
        km.MODULES_BY_KEY[module].dataset, [])


def _history_count(dataset, row_key):
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS `n` FROM `board_row_history` "
                        "WHERE `dataset` = %s AND `row_key` = %s", (dataset, row_key))
            return cur.fetchone()["n"]
    finally:
        conn.close()


@pytest.mark.parametrize("module,kwargs,expected", [
    ("frm", {"form": "简单制剂"}, 10),
    ("dos", {"market": "中国"}, 12),
    ("dev", {"markets": ("美国",)}, 41),
    ("fda", {}, 15),
])
def test_replace_restores_old_rows_and_attachments(code, module, kwargs, expected):
    old_key, old = _old(module, code, market=kwargs.get("market", ""))
    other_key = None
    if module == "dos":
        other_key, _ = _old("dos", code, market="美国")
    file = km_attachments.save_file(code, module, old_key, "", "evidence.pdf",
                                    "application/pdf", b"%PDF-1.4\nfixture",
                                    actor="test", actor_name="Tester")
    old_history = _history_count(km.MODULES_BY_KEY[module].dataset, old_key)
    preview = km_template_service.preview(module, code, **kwargs)
    assert preview["existing"] == 1
    result = km_template_service.replace(module, code, etag=preview["etag"],
                                         actor="test", actor_name="Tester", **kwargs)
    assert result["new"] == expected
    generated = _rows(module, code)
    if module == "dev":
        assert all(row["status"] == "不适用" for _key, row in generated
                   if row["stage"] == "Design Validation（欧洲）")
        assert all(row["status"] == "未开始" for _key, row in generated
                   if row["stage"] == "Design Validation（美国）")
    if module == "fda":
        assert all(row["solution"] for _key, row in generated)
        generated_key, generated_row = generated[0]
        generated_row.update(owner="Tester", status="进行中")
        engine.save_km_row("km_fda", generated_key, generated_row, actor="test")
        assert engine.fetch_km_row("km_fda", generated_key)["owner"] == "Tester"
        generated_row.update(owner="", status="未开始")
        engine.save_km_row("km_fda", generated_key, generated_row, actor="test")
    assert engine.fetch_km_row(km.MODULES_BY_KEY[module].dataset, old_key) is None
    assert km_attachments.fetch_file(file["id"])["sha256"] == file["sha256"]
    assert _history_count(km.MODULES_BY_KEY[module].dataset, old_key) == old_history + 1
    assert len(_rows(module, code)) == expected + bool(other_key)
    if other_key:
        assert engine.fetch_km_row("km_dossier", other_key)["section"] == "custom"
    restored = km_template_service.restore(result["batchId"], code, actor="test")
    assert restored["restored"] == 1
    assert engine.fetch_km_row(km.MODULES_BY_KEY[module].dataset, old_key) == dict(
        old, **{f.key: "" for f in km.MODULES_BY_KEY[module].fields if f.key not in old})
    assert len(_rows(module, code)) == 1 + bool(other_key)
    assert km_attachments.fetch_file(file["id"])["sha256"] == file["sha256"]
    assert _history_count(km.MODULES_BY_KEY[module].dataset, old_key) == old_history + 2


def test_mid_insert_and_batch_snapshot_failure_roll_back(code, monkeypatch):
    old_key, _ = _old("frm", code)
    file = km_attachments.save_file(code, "frm", old_key, "", "evidence.pdf",
                                    "application/pdf", b"%PDF-1.4\nfixture",
                                    actor="test", actor_name="Tester")
    old_history = _history_count("km_formula", old_key)
    preview = km_template_service.preview("frm", code, form="简单制剂")
    original = km_template_service.km_templates.seed_rows
    def bad_rows(*args, **kwargs):
        rows = original(*args, **kwargs)
        rows[4]["name"] = "x" * 300
        return rows
    monkeypatch.setattr(km_template_service.km_templates, "seed_rows", bad_rows)
    bad_preview = km_template_service.preview("frm", code, form="简单制剂")
    with pytest.raises(Exception) as insert_error:
        km_template_service.replace("frm", code, form="简单制剂", etag=bad_preview["etag"], actor="test")
    assert not isinstance(insert_error.value, km_template_service.TemplateConflict)
    assert [key for key, _row in _rows("frm", code)] == [old_key]
    assert _history_count("km_formula", old_key) == old_history
    assert km_attachments.fetch_file(file["id"])["sha256"] == file["sha256"]
    monkeypatch.setattr(km_template_service.km_templates, "seed_rows", original)
    monkeypatch.setattr(km_template_service, "TEMPLATE_VERSION", "x" * 40)
    with pytest.raises(Exception) as batch_error:
        km_template_service.replace("frm", code, form="简单制剂", etag=preview["etag"], actor="test")
    assert not isinstance(batch_error.value, km_template_service.TemplateConflict)
    assert [key for key, _row in _rows("frm", code)] == [old_key]
    assert _history_count("km_formula", old_key) == old_history
    assert km_attachments.fetch_file(file["id"])["sha256"] == file["sha256"]


def test_same_preview_cannot_generate_twice(code):
    _old("fda", code)
    preview = km_template_service.preview("fda", code)
    def run():
        try:
            return km_template_service.replace("fda", code, etag=preview["etag"], actor="test")
        except km_template_service.TemplateConflict:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: run(), range(2)))
    assert sum(isinstance(result, dict) for result in results) == 1
    assert results.count("conflict") == 1
    assert len(_rows("fda", code)) == 15


def test_dossier_markets_have_separate_templates(code):
    counts = {"中国": 12, "美国": 11, "欧洲": 11}
    by_market = {}
    for market, count in counts.items():
        preview = km_template_service.preview("dos", code, market=market)
        assert preview["existing"] == 0 and preview["new"] == count
        km_template_service.replace("dos", code, market=market,
                                    etag=preview["etag"], actor="test")
        by_market[market] = [(key, row["section"]) for key, row in _rows("dos", code)
                             if row["market"] == market]
        assert len(by_market[market]) == count
        for earlier in counts:
            if earlier == market:
                break
            assert [(key, row["section"]) for key, row in _rows("dos", code)
                    if row["market"] == earlier] == by_market[earlier]


def test_template_route_requires_edit_and_project_scope(client, monkeypatch, code):
    _old("dos", code, market="中国")
    engine.save_km_row("km_pathway", km.new_row_key(),
                       {"code": code, "market": "中国", "submit_plan": "2027-05-01"}, actor="test")
    args = {"code": code, "module": "dos", "market": "中国"}
    preview = client.get("/api/km/templates/preview", params=args)
    assert preview.status_code == 200 and preview.json()["new"] == 12
    payload = dict(args, form="", etag=preview.json()["etag"])
    _login(client, monkeypatch, (PERM_VIEW_ALL,), name="Tester")
    assert client.post("/api/km/templates/generate", json=payload).status_code == 403
    _login(client, monkeypatch, (PERM_VIEW_OWN, PERM_EDIT_EXPORT), name="Other")
    assert client.get("/api/km/templates/preview", params=args).status_code == 404
    assert client.post("/api/km/templates/generate", json=payload).status_code == 404
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT), name="Tester")
    result = client.post("/api/km/templates/generate", json=payload)
    assert result.status_code == 200 and result.json()["new"] == 12
    assert all(row["due"] == "2027-05-01" for _key, row in _rows("dos", code))
    assert client.post("/api/km/templates/generate", json=payload).status_code == 409
    assert client.post(f"/api/km/templates/restore/{result.json()['batchId']}",
                       json={"code": code}).status_code == 200


def test_complex_formula_and_target_market_defaults(client, code):
    p = km_template_service.preview("frm", code, form="复杂制剂")
    result = km_template_service.replace("frm", code, form="复杂制剂",
                                         etag=p["etag"], actor="test")
    assert len(_rows("frm", code)) == 19
    row_key, row = _rows("frm", code)[0]
    row["note"] = "custom conclusion"
    engine.save_km_row("km_formula", row_key, row, actor="test")
    assert engine.fetch_km_row("km_formula", row_key)["note"] == "custom conclusion"
    with pytest.raises(km_template_service.TemplateConflict):
        km_template_service.restore(result["batchId"], code, actor="test")
    engine.save_km_row("km_pathway", km.new_row_key(),
                       {"code": code, "market": "美国", "submit_plan": "2027-06-01"}, actor="test")
    preview = client.get("/api/km/templates/preview", params={"code": code, "module": "dev"}).json()
    response = client.post("/api/km/templates/generate", json={
        "code": code, "module": "dev", "market": "", "form": "", "etag": preview["etag"]})
    assert response.status_code == 200
    assert all(row["status"] == "不适用" for _key, row in _rows("dev", code)
               if row["stage"] == "Design Validation（欧洲）")
    assert all(row["status"] == "未开始" for _key, row in _rows("dev", code)
               if row["stage"] == "Design Validation（美国）")
    km_specialty.save_fda_info(code, {"insp_date": "2027-07-01"}, actor="test", actor_name="Tester")
    preview = client.get("/api/km/templates/preview", params={"code": code, "module": "fda"}).json()
    response = client.post("/api/km/templates/generate", json={
        "code": code, "module": "fda", "market": "", "form": "", "etag": preview["etag"]})
    assert response.status_code == 200
    assert all(row["due"] == "2027-07-01" for _key, row in _rows("fda", code))
    assert km_specialty.fetch_fda_info(code)["insp_date"] == "2027-07-01"


def test_formula_fda_and_stability_round_trip(client, code):
    profile = {"form_type": "复杂制剂", "synthesis_route": "A→B",
               "formulation": {"拟定处方组成": "成分 A"}, "issues": ["问题一"],
               "steps": [{"equation": "A→B", "mechanism": "机理", "process": "工艺",
                          "control_method": "中控", "risk": "风险"}]}
    response = client.put("/api/km-extra/formula", json={"code": code, "values": profile})
    assert response.status_code == 200
    step = response.json()["steps"][0]
    assert step["equation"] == "A→B" and step["rowKey"]
    assert client.get("/api/km-extra/formula", params={"code": code}).json()["steps"][0] == step
    info = {"inspection_type": "For-Cause 有因检查", "status": "准备中",
            "notify_date": "2026-10-09", "insp_date": "2026-11-01", "actual_date": "2026-11-03",
            "inspector": "Team", "contact": "Tester", "scope": "Site", "note": "Interpreter"}
    assert client.put("/api/km-extra/fda", json={"code": code, "values": info}).status_code == 200
    assert client.get("/api/km-extra/fda", params={"code": code}).json() == info
    assert client.put("/api/km-extra/fda", json={"code": code, "values": {"status": "invalid"}}).status_code == 422
    assert client.put("/api/km-extra/fda", json={"code": code, "values": {"insp_date": "2026-99-99"}}).status_code == 422
    condition = km.new_row_key()
    engine.save_km_row("km_stability", condition, {"code": code, "type": "加速", "spec": "1mg"}, actor="test")
    for metric, bounds in (("含量", {"warning_lower": "95", "warning_upper": "105",
                                 "shelf_lower": "90", "shelf_upper": "110"}),
                           ("总杂质", {"warning_upper": "2", "shelf_upper": "3"})):
        values = dict(metric=metric, unit="%", basis="标准", **bounds)
        assert client.put("/api/km-extra/stability/limit", json={"code": code, "values": values}).status_code == 200
    assert km_specialty.fetch_stability_limits("OTHER-PROJECT") == []
    zero_limit = {"metric": "零限度", "warning_lower": "0", "shelf_lower": "0"}
    assert client.put("/api/km-extra/stability/limit", json={"code": code, "values": zero_limit}).status_code == 200
    limits = {item["metric"]: item for item in km_specialty.fetch_stability_limits(code)}
    assert limits["零限度"]["warning_lower"] == "0"
    assert limits["总杂质"]["shelf_lower"] == ""
    points = [{"condition_key": condition, "batch": "B1", "metric": "含量",
               "month": "0", "value": "105", "unit": "%"},
              {"condition_key": condition, "batch": "B1", "metric": "含量",
               "month": "3", "value": "111", "unit": "%"}]
    response = client.post("/api/km-extra/stability/points", json={"code": code, "items": points})
    assert response.json() == {"created": 2, "updated": 0}
    trend = client.get("/api/km-extra/stability", params={"code": code}).json()
    assert [item["level"] for item in trend["curves"][0]["points"]] == ["warn", "shelf"]
    analysis = {"condition_key": condition, "batch": "B1", "metric": "含量",
                "anomaly": "上升", "cause": "待确认", "action": "复测"}
    assert client.put("/api/km-extra/stability/analysis", json={"code": code, "values": analysis}).status_code == 200
    assert client.get("/api/km-extra/stability", params={"code": code}).json()["curves"][0]["analysis"]["cause"] == "待确认"
    assert any(a["module"] == "stb" and a["code"] == code and a["level"] == "bad"
               for a in client.get("/api/alerts").json()["alerts"])


def _xlsx(rows):
    book = Workbook()
    sheet = book.active
    sheet.append(["试验条件", "批号", "指标", "单位", "时间点(月)", "数值", "标准下限", "标准上限"])
    for row in rows:
        sheet.append(row)
    output = BytesIO()
    book.save(output)
    return base64.b64encode(output.getvalue()).decode("ascii")


def test_excel_preflight_is_atomic_and_updates_only_matching_point(client, code):
    condition = km.new_row_key()
    engine.save_km_row("km_stability", condition, {"code": code, "type": "加速", "spec": "1mg"}, actor="test")
    first = ["加速 / 1mg", "B1", "含量", "%", 0, 99, 90, 110]
    encoded = _xlsx([first])
    preview = client.post("/api/km-extra/stability/import-preview", json={"code": code, "content": encoded})
    assert preview.status_code == 200 and preview.json()["created"] == 1
    assert client.post("/api/km-extra/stability/import", json={"code": code, "content": encoded}).json() == {
        "created": 1, "updated": 0}
    updated = ["加速 / 1mg", "B1", "含量", "%", 0, 98, 90, 110]
    second = ["加速 / 1mg", "B1", "含量", "%", 3, 97, 90, 110]
    preview = client.post("/api/km-extra/stability/import-preview", json={"code": code, "content": _xlsx([updated, second])})
    assert (preview.json()["created"], preview.json()["updated"]) == (1, 1)
    invalid = client.post("/api/km-extra/stability/import", json={"code": code, "content": _xlsx([updated, ["unknown", "B2", "含量", "%", 3, 97, 90, 110]])})
    assert invalid.status_code == 422
    assert km_specialty.fetch_stability_points(code)[0]["value"] == "99"
    assert client.post("/api/km-extra/stability/import", json={"code": code, "content": _xlsx([updated, second])}).json() == {
        "created": 1, "updated": 1}
    assert [p["value"] for p in km_specialty.fetch_stability_points(code)] == ["98", "97"]
    bad_precision = client.post("/api/km-extra/stability/import", json={
        "code": code, "content": _xlsx([["加速 / 1mg", "B1", "含量", "%", 6, 1.23456789, 90, 110]])})
    assert bad_precision.status_code == 422
    assert len(km_specialty.fetch_stability_points(code)) == 2
    engine.save_km_row("km_stability", km.new_row_key(),
                       {"code": code, "type": "加速", "spec": "1mg"}, actor="test")
    ambiguous = client.post("/api/km-extra/stability/import-preview",
                            json={"code": code, "content": _xlsx([first])})
    assert ambiguous.status_code == 422
    assert [p["value"] for p in km_specialty.fetch_stability_points(code)] == ["98", "97"]


def test_attachment_isolation_validation_and_restore(client, monkeypatch, code):
    content = b"%PDF-1.4\nfixture"
    body = {"code": code, "module": "nc", "filename": "evidence.pdf", "mime": "application/pdf",
            "content": base64.b64encode(content).decode("ascii")}
    response = client.post("/api/km-attachments", json=body)
    assert response.status_code == 200
    file_id = response.json()["id"]
    assert response.json()["sha256"]
    assert response.json()["filename"] == "evidence.pdf"
    assert response.json()["uploadedBy"] == "Tester"
    assert response.json()["uploadedAt"]
    assert client.get(f"/api/km-attachments/{file_id}/download").content == content
    assert client.post("/api/km-attachments", json=dict(body, filename="fake.png")).status_code == 422
    assert client.post("/api/km-attachments", json=dict(body, code="OTHER-PROJECT")).status_code == 404
    too_large = dict(body, content="A" * (20 * 1024 * 1024 * 4 // 3 + 17))
    assert client.post("/api/km-attachments", json=too_large).status_code == 413
    _login(client, monkeypatch, (PERM_VIEW_OWN,), name="Other")
    assert client.get(f"/api/km-attachments/{file_id}/download").status_code == 404
    assert client.get("/api/km-attachments", params={"code": code, "module": "nc"}).status_code == 404
    _login(client, monkeypatch, (PERM_VIEW_ALL,), name="Tester")
    assert client.delete(f"/api/km-attachments/{file_id}").status_code == 403
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT), name="Tester")
    assert client.delete(f"/api/km-attachments/{file_id}").status_code == 200
    assert client.get(f"/api/km-attachments/{file_id}/download").status_code == 404
    assert client.post(f"/api/km-attachments/{file_id}/restore").status_code == 200
    assert client.get(f"/api/km-attachments/{file_id}/download").content == content
    row_key = km.new_row_key()
    engine.save_km_row("km_nonclinical", row_key, {"code": code, "name": "test"}, actor="test")
    linked = client.post("/api/km-attachments", json=dict(body, rowKey=row_key))
    assert linked.status_code == 200
    linked_id = linked.json()["id"]
    engine.delete_km_row("km_nonclinical", row_key, actor="test")
    assert client.get(f"/api/km-attachments/{linked_id}/download").status_code == 404
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE `board_km_nc` SET `deleted_at` = NULL WHERE `row_key` = %s", (row_key,))
        conn.commit()
    finally:
        conn.close()
    assert client.get(f"/api/km-attachments/{linked_id}/download").content == content


def test_limit_rule_boundaries():
    limit = {"warning_lower": "0", "warning_upper": "10", "shelf_lower": "-1", "shelf_upper": "11"}
    assert km_stability.judge("0", limit) == "warn"
    assert km_stability.judge("10", limit) == "warn"
    assert km_stability.judge("11", limit) == "warn"
    assert km_stability.judge("11.1", limit) == "shelf"
    assert km_stability.judge("2", {"shelf_upper": "3"}) == ""
