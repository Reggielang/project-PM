# -*- coding: utf-8 -*-
"""真实看板和Edge验证；全部请求接管，不能连接业务服务。"""
import copy
import sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import expect, sync_playwright

BOARD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BOARD))
from data.board_html import read_static, render_board
from data.datasets import field_error
from tests.monthly_report_browser_check import fixture


def main():
    output = BOARD / "_work" / "annual-finance-check"
    output.mkdir(parents=True, exist_ok=True)
    data, bridge = fixture()
    data["projects"][0].update(yrS=0, totS=50, pre=50)
    data["meta"].update(asOf="2026-09", spendAll=0, nonProj=0)
    data["monthly"] = []
    bridge.update(defaultMonth="2026-09", financeAsOf="2026-09", spendSources={"P1": "2026-09"})
    bridge["rowKeys"]["monthly"] = []; bridge["rowVersions"]["monthly"] = []
    requests, errors, expected_errors = [], [], []
    fail_next = [False]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel="msedge")
        try:
            page = browser.new_page(viewport=dict(width=1600, height=900))
            page.set_default_timeout(8000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            def console_message(message):
                if message.type != "error": return
                if "409" in message.text or "[bridge] 未能保存到服务器：这一行已被其他人修改" in message.text:
                    expected_errors.append(message.text)
                else: errors.append(message.text)
            page.on("console", console_message)
            page.on("dialog", lambda d: d.accept())

            def respond(route):
                req = route.request
                path = urlparse(req.url).path
                body = req.post_data_json if req.method not in ["GET", "HEAD"] else None
                requests.append(dict(path=path, method=req.method, body=body))
                if path == "/":
                    route.fulfill(content_type="text/html", body=render_board(data, bridge))
                elif path.startswith("/static/"):
                    source = read_static(path.rsplit("/", 1)[-1])
                    assert source, path
                    route.fulfill(content_type=source[1], body=source[0])
                elif path == "/api/edits":
                    if fail_next[0]:
                        fail_next[0] = False
                        route.fulfill(status=409, json=dict(detail="这一行已被其他人修改"))
                        return
                    for change in body["changes"]:
                        for field, value in change["patch"].items():
                            assert not field_error(change["dataset"], field, value), (field, value)
                        i = bridge["rowKeys"][change["dataset"]].index(change["rowKey"])
                        assert change["version"] == bridge["rowVersions"][change["dataset"]][i]
                        data[change["dataset"]][i].update(change["patch"])
                        bridge["rowVersions"][change["dataset"]][i] += 1
                    route.fulfill(json=dict(saved=len(body["changes"]), payload=dict(
                        data=data, rowKeys=bridge["rowKeys"], rowVersions=bridge["rowVersions"],
                        spendSources=bridge["spendSources"], financeAsOf="2026-09")))
                elif path == "/api/projects" and req.method == "POST":
                    data["projects"].append(copy.deepcopy(body["payload"]))
                    bridge["rowKeys"]["projects"].append(body["payload"]["code"])
                    bridge["rowVersions"]["projects"].append(1)
                    route.fulfill(json=dict(code=body["payload"]["code"]))
                elif path == "/api/projects/impact":
                    route.fulfill(json=dict(code="P1", name="合成验证项目", exists=True,
                                            delete={"goals": 2}, km={}, keep={"monthly": 0}))
                elif path.startswith("/api/ai/analysis"):
                    route.fulfill(json=dict(content=None, at=None))
                else:
                    route.fulfill(json=dict(items=[], total=0, page=1, pageSize=20))

            page.route("**/*", respond)
            page.goto("http://pm-finance.test/", wait_until="networkidle")
            assert not errors, errors

            def open_sheet(title):
                page.locator('#nav .nv[data-k="data"]').click()
                page.locator("a.glink").filter(has_text=title).click()

            def project_row(code="P1"):
                return page.locator(".gtbl tbody tr").filter(has=page.get_by_text(code, exact=True))

            def edit(code="P1"):
                project_row(code).get_by_role("button", name="编辑", exact=True).click()
                expect(page.locator("#modal")).to_be_visible()

            def edit_calls():
                return [r for r in requests if r["path"] == "/api/edits"]

            open_sheet("项目主数据底单")
            expect(page.get_by_role("button", name="+ 新增项目", exact=True)).to_be_visible()
            edit()
            expect(page.locator("#ep_yrS")).to_have_attribute("readonly", "")
            expect(page.locator("#ep_totS")).to_have_attribute("readonly", "")
            assert "2026-09" in page.locator("#ep_yrS").get_attribute("title")
            assert page.locator("#ep_code").count() == 0
            page.locator("#ep_yrB").fill("600")
            page.locator("#modal").get_by_role("button", name="保存", exact=True).click()
            expect(page.locator("#modal")).not_to_be_visible()
            expect(page.locator('[data-gk="yrB"]').first).to_have_value("600")
            assert edit_calls()[-1]["body"]["changes"][0] == dict(dataset="projects", rowKey="P1", version=1, patch={"yrB": 600})
            print("budget save / zero baseline lock / row version / current grid: PASS", flush=True)

            edit()
            n = len(edit_calls())
            page.locator("#ep_yrB").fill("777")
            page.get_by_role("button", name="取消", exact=True).click()
            assert len(edit_calls()) == n
            edit()
            page.locator("#ep_yrB").fill("888")
            fail_next[0] = True
            page.locator("#modal").get_by_role("button", name="保存", exact=True).click()
            expect(page.locator("#gEditGo")).to_be_enabled()
            expect(page.locator("#ep_yrB")).to_have_value("888")
            page.wait_for_timeout(3200)
            expect(page.locator("#ep_yrB")).to_have_value("888")
            assert len([r for r in requests if r["path"] == "/"]) == 1
            page.screenshot(path=str(output / "conflict-preserves-form.png"))
            page.get_by_role("button", name="取消", exact=True).click()
            print("cancel zero writes / HTTP409 retains form and no reload: PASS", flush=True)

            for action in ["+ 新增项目", "编辑", "删除"]:
                page.locator('[data-gk="name"]').first.fill("焦点未移出草稿")
                page.get_by_role("button", name=action, exact=True).first.click()
                expect(page.locator("#modal")).not_to_be_visible()
                expect(page.locator(".gstat")).to_contain_text("1 处改动未保存")
                expect(page.locator('[data-gk="name"]').first).to_have_value("焦点未移出草稿")
                page.get_by_role("button", name="放弃修改", exact=True).click()
            project_row().get_by_role("button", name="删除", exact=True).click()
            expect(page.locator("#modal")).to_contain_text("年度目标 2 条")
            page.get_by_role("button", name="取消", exact=True).click()
            assert not [r for r in requests if r["method"] == "DELETE"]
            print("focused draft blocks add/edit/delete / delete impact confirmation: PASS", flush=True)

            page.get_by_role("button", name="+ 新增项目", exact=True).click()
            for field, value in dict(code="NEW01", name="新增后补预算", dept="化学研究一室", owner="张三").items():
                el = page.locator("#gn_" + field)
                if field == "owner":
                    widget = el.locator("..")
                    widget.get_by_role("button").click()
                    widget.locator("label.mrow").filter(has_text=value).get_by_role("checkbox").check()
                elif el.evaluate("e=>e.tagName") == "SELECT": el.select_option(label=value)
                else: el.fill(value)
            page.get_by_role("button", name="新增", exact=True).click()
            page.wait_for_timeout(1000)
            page.wait_for_load_state("networkidle")
            open_sheet("项目主数据底单")
            edit("NEW01")
            page.locator("#ep_yrB").fill("25")
            page.locator("#modal").get_by_role("button", name="保存", exact=True).click()
            expect(page.locator("#modal")).not_to_be_visible()
            assert data["projects"][1]["yrB"] == 25
            page.screenshot(path=str(output / "project-grid.png"))
            print("create project then edit budget: PASS", flush=True)

            open_sheet("月度累计支出底单")
            page.get_by_role("button", name="⬆ 导入", exact=False).click()
            expect(page.locator("#modal")).to_contain_text("2026-10")
            expect(page.locator("#modal")).to_contain_text("本月投入")
            expect(page.locator("#modal")).to_contain_text("未提到的月份原样保留")
            page.screenshot(path=str(output / "monthly-import.png"))
            page.evaluate("closeModal()")
            page.locator('#nav .nv[data-k="cost"]').click()
            expect(page.locator("#wrap")).to_contain_text("600")
            assert page.evaluate("S.asOf") == "2026-09"
            assert not errors, errors
            assert any("这一行已被其他人修改" in e for e in expected_errors)
            print("monthly cutoff/import hint / cost budget / finance month / unexpected browser errors=0: PASS", flush=True)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
