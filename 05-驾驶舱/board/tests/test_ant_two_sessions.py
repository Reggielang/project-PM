# -*- coding: utf-8 -*-
"""两个独立浏览器会话通过真实API访问临时MySQL，绝不使用业务库。"""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

import config
from api import deps
from api.main import app
from auth.permissions import ALL_PERMISSIONS, PermissionDirectory
from auth.session import Principal, SESSION_COOKIE_NAME, encode_session
from db import engine
from tests.conftest import TEST_SECRET


pytestmark = pytest.mark.skipif(not os.environ.get("PM_ACCESS_TEST_PORT"), reason="未配置隔离MySQL")


def test_two_browsers_keep_conflicting_draft_and_database_transactions(monkeypatch):
    assert config.MYSQL["host"] == "127.0.0.1" and config.MYSQL["db"] == "pm_km_test"
    monkeypatch.setattr(config, "MYSQL", dict(config.MYSQL, db="pm_ui_test"))
    monkeypatch.setattr(engine, "MYSQL", config.MYSQL)
    engine.ensure_schema()
    monkeypatch.setattr(deps, "PERMISSIONS", PermissionDirectory(conn_factory=engine.get_conn))
    with engine.get_conn() as conn, conn.cursor() as cur:
        for uid in ("ant-a", "ant-b"):
            cur.execute("INSERT INTO board_access_grants (user_id,board_person_name,role,permissions,allowed_pages) VALUES (%s,%s,'Admin','[]','[]')", (uid, uid))
        cur.execute("INSERT INTO board_role_policies (role,permissions,allowed_pages) VALUES ('Admin',%s,%s)",
                    (json.dumps(list(ALL_PERMISSIONS)), json.dumps(["data", "overview", "log"])))
        for code in ("P1", "P2"):
            row = {"code": code, "name": "合成项目" + code, "big": "制剂", "sub": "简单制剂", "owner": "ant-a", "dept": "化学研究一室", "totB": 100, "yrB": 50}
            cur.execute("INSERT INTO board_dataset_rows (dataset,row_key,payload) VALUES ('projects',%s,%s)", (code, json.dumps(row)))
        for dataset, key, row in [("goals", "G1", {"code": "P2", "goal": "合成目标"}),
                                  ("monthly", "P2|2026-11", {"code": "P2", "ym": "2026-11", "amt": 2}),
                                  ("issues", "I1", {"code": "P1", "cat": "IT", "desc": "原问题"})]:
            cur.execute("INSERT INTO board_dataset_rows (dataset,row_key,payload) VALUES (%s,%s,%s)", (dataset, key, json.dumps(row)))
        conn.commit()
    clients = [TestClient(app), TestClient(app)]
    for client, uid in zip(clients, ("ant-a", "ant-b")):
        client.cookies.set(SESSION_COOKIE_NAME, encode_session(Principal(uid, uid), secret=TEST_SECRET, max_age=3600))
    output = Path(__file__).resolve().parents[3] / "output/ant-design-frontend/two-sessions"
    output.mkdir(parents=True, exist_ok=True)
    requests, errors = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        contexts = [browser.new_context(viewport={"width": 1440, "height": 1000}) for _ in clients]
        pages = [context.new_page() for context in contexts]
        for page, client in zip(pages, clients):
            page.set_default_timeout(15000)
            page.on("pageerror", lambda error: errors.append(str(error)))
            def api(route, _request, client=client):
                request = route.request
                parsed = urlsplit(request.url)
                response = client.request(request.method, parsed.path + ("?" + parsed.query if parsed.query else ""),
                                          content=request.post_data_buffer,
                                          headers={"Content-Type": request.headers.get("content-type", "application/json")})
                requests.append((request.method, parsed.path, response.status_code))
                route.fulfill(status=response.status_code, body=response.content,
                              content_type=response.headers.get("content-type", "application/json"))
            page.route("http://127.0.0.1:5196/api/**", api)
            page.goto("http://127.0.0.1:5196/static/ui/#/data/projects", wait_until="networkidle")
            if not page.get_by_role("textbox", name="项目名称 P1", exact=True).count():
                print("Browser startup diagnostics:", requests, page.locator("body").inner_text()[:3000], flush=True)
            expect(page.get_by_role("textbox", name="项目名称 P1", exact=True)).to_be_visible()
        first, second = pages
        first.get_by_role("textbox", name="项目名称 P1", exact=True).fill("甲保存")
        second.get_by_role("textbox", name="项目名称 P1", exact=True).fill("乙冲突草稿")
        first.get_by_role("button", name="保存（1处）", exact=True).click()
        expect(first.locator(".grid-savebar .ant-btn-primary")).to_be_disabled()
        second.get_by_role("button", name="保存（1处）", exact=True).click()
        expect(second.get_by_text("保存失败，填写内容已保留：", exact=False)).to_be_visible()
        expect(second.get_by_role("textbox", name="项目名称 P1", exact=True)).to_have_value("乙冲突草稿")
        assert engine.fetch_dataset_rows_with_keys(("projects",))["projects"][0][1]["name"] == "甲保存"
        second.screenshot(path=str(output / "conflict.png"), full_page=True)

        def send(page, method, path, body=None):
            return page.evaluate("async ([method,path,body]) => {const r=await fetch(path,{method,credentials:'same-origin',headers:{'Content-Type':'application/json'},...(body===null?{}:{body:JSON.stringify(body)})});return {status:r.status,body:await r.json()}}", [method, path, body])

        # 过期整表指纹、整批第二行冲突均不得留下第一行写入和导入留档。
        context = clients[0].get("/api/ui-context").json()["context"]
        old = context["datasetTokens"]["issues"]
        engine.apply_row_edits([{"dataset": "issues", "rowKey": "I1", "version": 1, "patch": {"desc": "他人新内容"}}], "ant-a")
        with engine.get_conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM board_files WHERE kind <> 'snapshot'")
            files_before = cur.fetchone()["n"]
        result = send(second, "PUT", "/api/datasets/issues", {"rows": [{"code": "P1", "cat": "IT", "desc": "过期覆盖"}], "baseToken": old, "sourceText": "合成文件", "filename": "fixture.csv"})
        assert result["status"] == 409, result
        result = send(second, "POST", "/api/edits", {"changes": [
            {"dataset": "projects", "rowKey": "P2", "version": 1, "patch": {"name": "应回滚"}},
            {"dataset": "projects", "rowKey": "P1", "version": 1, "patch": {"name": "过期"}}]})
        assert result["status"] == 409, result
        assert dict(engine.fetch_dataset_rows_with_keys(("projects",))["projects"])["P2"]["name"] == "合成项目P2"
        with engine.get_conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM board_files WHERE kind <> 'snapshot'")
            assert cur.fetchone()["n"] == files_before
        # 预演只读；确认后级联删除目标，保留财务月份和完整历史。
        preview = send(first, "GET", "/api/projects/impact?code=P2")
        assert preview["status"] == 200 and preview["body"]["delete"]["goals"] == 1
        assert "P2" in dict(engine.fetch_dataset_rows_with_keys(("projects",))["projects"])
        result = send(first, "DELETE", "/api/projects?code=P2")
        assert result["status"] == 200, result
        current = engine.fetch_dataset_rows_with_keys(("projects", "goals", "monthly"))
        assert "P2" not in dict(current["projects"]) and current.get("goals", []) == [] and len(current["monthly"]) == 1
        with engine.get_conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM board_row_history WHERE dataset='projects' AND row_key='P2'")
            assert cur.fetchone()["n"] == 1
        # 两个Admin使用同一版本保存策略，后者409；撤权后下一次请求立即拒绝。
        policy = next(role for role in send(first, "GET", "/api/admin/roles")["body"]["roles"] if role["role"] == "Admin")
        body = {"expectedVersion": policy["version"], "permissions": policy["permissions"], "allowedPages": policy["allowedPages"], "issueCategories": policy["issueCategories"]}
        assert send(first, "PUT", "/api/admin/roles/Admin", body)["status"] == 200
        assert send(second, "PUT", "/api/admin/roles/Admin", body)["status"] == 409
        assert send(first, "DELETE", "/api/admin/permissions/ant-b?expectedVersion=1")["status"] == 200
        assert send(second, "GET", "/api/bootstrap")["status"] == 403
        assert send(first, "DELETE", "/api/admin/permissions/ant-a?expectedVersion=1")["status"] == 409
        assert not errors, errors
        (output / "result.json").write_text(json.dumps({"checks": ["双浏览器版本冲突保留草稿", "过期指纹零业务写入及零原文件留档", "整批编辑回滚", "预演只读与删除财务保留", "角色版本冲突", "撤权立即生效", "最后Admin保护"], "requests": requests, "page_errors": errors}, ensure_ascii=False, indent=2), encoding="utf-8")
        browser.close()
    for client in clients:
        client.close()
