# -*- coding: utf-8 -*-
"""真实看板 + Edge 合成数据回归；全部网络请求由测试接管，不连接业务服务。"""
from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime
import sys
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

BOARD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BOARD))
from data.board_html import read_static, render_board
from data.datasets import field_error


def fixture():
    owner, dept = "张三", "化学研究一室"
    project = dict(code="P1", name="合成验证项目", owner=owner, dept=dept,
                   big="制剂", sub="普通制剂", stage="发补阶段", mkt="国内",
                   team=[owner, "李四"], tech=["李四"], qa=[], pharm=[], teamN=2,
                   totB=1000, totS=200, yrB=500, yrS=100, pw=3, prio=1)
    data = dict(
        meta=dict(asOf="2026-08", yearBudget=1000, spendAll=200, namedBudget=500,
                  otherBudget=500, msName={"1": "立项"}, issueCats=["项目相关"],
                  subtypes={"制剂": ["普通制剂"], "原料药": []}, directors=[owner]),
        projects=[project],
        people=[dict(name=n, no=str(i), dept=dept, pos="研究员")
                for i, n in enumerate([owner, "李四", "王五"] + [f"测试人员{i:03}" for i in range(160)])],
        depts=[dict(dept=dept, director=owner, n=163, inEff=True)],
        tasks=[dict(code="P1", ms=1, work="合成进度", owner=owner, plan="2026-10-31", latest="2026-10-31", fin="")],
        nodes=[dict(code="P1", seq=1, node="合成节点", owner=owner, mentor="李四", st="2026-09-01", en="2026-10-31")],
        deviation=[dict(code="P1", actOwner=owner, actDept=dept, reason="合成原因", actPct=0)],
        risks=[dict(code="P1", owner=owner, level="高", desc="合成风险", type="进度滞后")],
        goals=[dict(code="P1", name="合成九月目标", goal="九月批件", inKpi="是", owner=owner,
                    dept=dept, big="制剂", planLast="2026-09-30", fin="", pw=1),
               dict(code="P1", name="合成十月目标", goal="十月申报", inKpi="是", owner=owner,
                    dept=dept, big="制剂", planLast="2026-10-31", fin="2026-10-20", ontime="按期", pw=1)],
        issues=[dict(code="P1", cat="项目相关", prio="中", desc=f"合成问题{i:02}",
                     resp="张三、王五、名册外甲", respDept=dept + "、跨部门长名称验证事业部",
                     raiseYm="2026-08", targetYm="2026-10", prog=10, status="进行中", detail="")
                for i in range(40)],
        achieve=[], cost=[], monthly=[dict(code="P1", ym="2026-08", cum=100, tcum=200)],
    )
    keys = {k: [f"{k}-{i}" for i in range(len(v))] for k, v in data.items() if isinstance(v, list)}
    keys["projects"] = ["P1"]
    # 使用实际页面组装路径；只替换数据库读取，不能手工给浏览器补齐规则。
    from api import routes_board
    from auth.permissions import ALL_PERMISSIONS, BoardGrant
    from auth.session import Principal
    from pytest import MonkeyPatch

    versions = {k: [1] * len(v) for k, v in keys.items()}
    payload = dict(data=data, rowKeys=keys, rowVersions=versions, datasetTokens={}, edits={})
    principal = Principal("browser-values", "合成测试管理员", ("browser-values",))
    grant = BoardGrant(user_id=principal.user_id, display_name=principal.display_name,
                       role="Admin", board_role="Admin", permissions=frozenset(ALL_PERMISSIONS))
    with MonkeyPatch.context() as patch:
        patch.setattr(routes_board, "build_board_payload", lambda *args: payload)
        patch.setattr(routes_board.engine, "fetch_user_state", lambda uid: dict(page="data", f={}))
        patch.setattr(routes_board.engine, "fetch_action_log", lambda *args, **kw: [])
        patch.setattr(routes_board.engine, "fetch_shared_state", lambda key: [])
        data, bridge = routes_board._bridge_payload(principal, grant)
    return data, bridge


def main():
    output = BOARD / "_work" / "monthly-report-check"
    output.mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel="msedge")
        try:
            for width, height in [(1280, 720), (1600, 900)]:
                data, bridge = fixture()
                requests, errors, downloads = [], [], []
                context = browser.new_context(viewport=dict(width=width, height=height), accept_downloads=True)
                page = context.new_page()
                page.set_default_timeout(8000)
                page.clock.install(time=datetime.fromisoformat("2026-10-21T10:00:00+08:00"))
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.on("dialog", lambda d: d.accept())
                page.on("download", lambda d: downloads.append(d.suggested_filename))

                def route_request(route):
                    req = route.request
                    path = urlparse(req.url).path
                    if path == "/":
                        route.fulfill(status=200, content_type="text/html", body=render_board(data, bridge))
                    elif path.startswith("/static/"):
                        source = read_static(path.rsplit("/", 1)[-1])
                        assert source, path
                        route.fulfill(status=200, content_type=source[1], body=source[0])
                    elif path.startswith("/api/"):
                        body = req.post_data_json if req.method != "GET" else None
                        requests.append(dict(path=path, method=req.method, body=body))
                        if path == "/api/edits":
                            for change in body["changes"]:
                                for field, value in change["patch"].items():
                                    error = field_error(change["dataset"], field, value)
                                    if error:
                                        route.fulfill(status=422, json=dict(detail=f"{field} {error}"))
                                        return
                            for change in body["changes"]:
                                dataset, key = change["dataset"], change["rowKey"]
                                index = bridge["rowKeys"][dataset].index(key)
                                data[dataset][index].update(change["patch"])
                                bridge["rowVersions"][dataset][index] += 1
                            payload = dict(data=data, rowKeys=bridge["rowKeys"], rowVersions=bridge["rowVersions"])
                            route.fulfill(json=dict(saved=len(body["changes"]), payload=payload))
                        elif path.startswith("/api/ai/analysis"):
                            route.fulfill(json=dict(content=None, at=None))
                        else:
                            route.fulfill(json=dict(items=[], total=0, page=1, pageSize=20))
                    else:
                        route.fulfill(status=204)

                context.route("**/*", route_request)
                page.goto("http://pm-monthly.test/", wait_until="networkidle")
                assert not errors, errors

                def close_modal():
                    page.evaluate("closeModal()")

                def open_sheet(title):
                    page.locator('#nav .nv[data-k="data"]').click()
                    page.locator("a.glink").filter(has_text=title).click()

                money = page.evaluate("JSON.stringify({month:S.asOf,meta:D.meta,projects:D.projects})")
                writes = len([r for r in requests if r["path"] in ["/api/user-state", "/api/edits"]])
                page.locator("#btnExp").click()
                expect(page.locator("#modal h3")).to_contain_text("2026-10")
                page.locator("#reportMonth").fill("2026-09")
                page.locator("#reportMonth").dispatch_event("change")
                expect(page.locator("#modal h3")).to_contain_text("2026-09")
                expect(page.locator("#modal")).to_contain_text("财务数据截止：2026-08")
                expect(page.locator("#modal")).to_contain_text("非历史快照")
                page.screenshot(path=str(output / f"report-{width}.png"))
                for name in ["导出 Word（.doc）", "导出数据明细（.csv）"]:
                    with page.expect_download():
                        page.get_by_role("button", name=name, exact=True).click()
                page.wait_for_load_state("networkidle")
                assert downloads == ["月度工作报告_2026-09.doc", "月度报告数据明细_2026-09.csv"], downloads
                archives = [r["body"] for r in requests if r["path"] == "/api/files"]
                assert len(archives) == 2 and all("2026-09" in r["content"] and "2026-08" in r["content"] for r in archives)
                assert page.evaluate("JSON.stringify({month:S.asOf,meta:D.meta,projects:D.projects})") == money
                assert len([r for r in requests if r["path"] in ["/api/user-state", "/api/edits"]]) == writes
                close_modal()
                print(f"{width}: report/export/finance PASS", flush=True)

                open_sheet("问题闭环底单")
                button = page.locator(".gtbl tbody tr").nth(24).locator('[data-gk="resp"] + .msbtn')
                button.scroll_into_view_if_needed()
                button.evaluate("""e => {
                    const w=e.closest('.gwrap'), r=e.getBoundingClientRect(), b=w.getBoundingClientRect();
                    w.scrollTop += r.bottom-b.bottom+24;
                    w.scrollLeft = Math.max(w.scrollLeft, Math.min(80,w.scrollWidth-w.clientWidth));
                }""")
                before = page.locator(".gwrap").evaluate("e=>({top:e.scrollTop,left:e.scrollLeft})")
                assert before["left"] > 0, before
                button.click()
                panel = page.locator("#gridBox .msel.open .mpop")
                rect = panel.bounding_box()
                assert rect["x"] >= 0 and rect["y"] >= 0 and rect["x"]+rect["width"] <= width and rect["y"]+rect["height"] <= height
                checkbox = panel.locator('input[type="checkbox"]').first
                size = checkbox.evaluate("e=>({width:parseFloat(getComputedStyle(e).width),min:getComputedStyle(e).minWidth})")
                assert size["width"] <= 20 and size["min"] != "90px", size
                for person in ["测试人员159", "测试人员158"]:
                    label = panel.locator("label").filter(has_text=person)
                    label.scroll_into_view_if_needed()
                    label.click()
                    assert person in page.locator(".gtbl tbody tr").nth(24).locator('[data-gk="resp"]').input_value()
                    assert page.locator(".gwrap").evaluate("e=>({top:e.scrollTop,left:e.scrollLeft})") == before
                    assert panel.evaluate("e=>e.scrollTop") > 0
                selected = page.locator(".gtbl tbody tr").nth(24).locator('[data-gk="resp"]').input_value().split("、")
                assert len(selected) == 5 and len(set(selected)) == 5, selected
                assert not [r for r in requests if r["path"] == "/api/edits"]
                page.screenshot(path=str(output / f"picker-{width}.png"))
                page.locator("#pgTitle").click()
                expect(panel).to_be_hidden()
                assert page.locator(".gtbl tbody tr").nth(24).locator('[data-gk="resp"]').input_value().split("、") == selected
                expect(page.locator(".gstat")).to_contain_text("1 处改动未保存")
                button.click()
                expect(panel).to_be_visible()
                other_input = page.locator(".gtbl tbody tr").nth(24).locator('[data-gk="prog"]')
                other_input.click()
                expect(panel).to_be_hidden()
                expect(other_input).to_be_focused()
                assert not [r for r in requests if r["path"] == "/api/edits"]
                page.screenshot(path=str(output / f"picker-dismissed-{width}.png"))
                button.click()
                expect(panel).to_be_visible()
                print(f"{width}: outside click hides panel; selection/focus/reopen PASS", flush=True)
                page.get_by_role("button", name="放弃修改", exact=True).click()
                assert page.locator(".gtbl tbody tr").nth(24).locator('[data-gk="resp"]').input_value() == "张三、王五、名册外甲"
                # 放弃也属于外部点击；重新展开后选择一名并验证主键与版本。
                expect(panel).to_be_hidden()
                button.click()
                expect(panel).to_be_visible()
                panel.locator("label").filter(has_text="测试人员159").scroll_into_view_if_needed()
                panel.locator("label").filter(has_text="测试人员159").click()
                page.locator("#gsave button").last.click()
                page.wait_for_load_state("networkidle")
                changes = [r for r in requests if r["path"] == "/api/edits"][-1]["body"]["changes"]
                assert changes == [dict(dataset="issues", rowKey="issues-24", version=1,
                                        patch=dict(resp="张三、王五、名册外甲、测试人员159"))], changes

                dept_button = page.locator(".gtbl tbody tr").first.locator('[data-gk="respDept"] + .msbtn')
                dept_button.click()
                expect(panel).to_contain_text("跨部门长名称验证事业部")
                assert panel.locator('input[type="checkbox"]').first.evaluate("e=>parseFloat(getComputedStyle(e).width)") <= 20
                page.locator("#pgTitle").click()
                expect(panel).to_be_hidden()
                dept_button.click()
                expect(panel).to_be_visible()

                audits = []
                for title, field in [("项目主数据底单","owner"), ("进度计划底单","owner"),
                                     ("关键节点底单","owner"), ("风险预警底单","owner"), ("科室编制底单","director")]:
                    open_sheet(title)
                    control = page.locator(f'.gtbl [data-gk="{field}"]').first
                    assert control.evaluate("e=>e.tagName") == "SELECT", title
                    control.select_option("李四")
                    expect(control).to_have_value("李四")
                    page.get_by_role("button", name="放弃修改", exact=True).click()
                    # 新增表单仍复用原生人员下拉。
                    page.locator(".gbar button").filter(has_text="+ 新增").click()
                    expect(page.locator(f"#gn_{field}")).to_be_visible()
                    page.locator(f"#gn_{field}").select_option("李四")
                    close_modal()
                    audits.append(title)
                open_sheet("纠偏措施底单")
                assert page.locator('[data-gk="actOwner"]').evaluate("e=>e.tagName") == "INPUT"
                open_sheet("年度目标明细底单")
                assert page.locator('[data-gk="owner"]').count() == 0
                expect(page.locator(".gtbl")).to_contain_text("张三")
                for fn, selector in [("editProject('P1')","#ep_owner"), ("editRisk(D.risks[0])","#er_owner"),
                                     ("editDev('P1')","#ev_actOwner")]:
                    page.evaluate(fn)
                    expect(page.locator(selector)).to_have_value("张三")
                    page.locator(selector).select_option("李四")
                    close_modal()
                open_sheet("问题闭环底单")
                page.locator(".gbar button").filter(has_text="+ 新增").click()
                assert page.locator("#gn_resp").evaluate("e=>e.tagName") == "INPUT"
                close_modal()
                page.evaluate("newIssue()")
                expect(page.locator("#ni_resp")).to_be_visible()
                close_modal()
                page.evaluate("Object.assign(__BRIDGE__.bootstrap, {scope:'own',person:'张三'}); __BRIDGE__.bootstrap.flags.viewAll=false; buildScope()")
                expect(page.locator("#scopeWrap")).to_contain_text("本人项目：张三")
                assert page.locator("#selPer").count() == 0
                page.evaluate("__BRIDGE__.bootstrap.flags.viewAll=true; __BRIDGE__.bootstrap.scope='all'; buildScope()")
                page.locator('#nav .nv[data-k="progress"]').click()
                page.locator(".msel .msbtn").first.click()
                assert page.locator('.msel.open input[type="checkbox"]').first.evaluate("e=>parseFloat(getComputedStyle(e).width)") <= 20
                assert not errors, errors
                result = dict(viewport=f"{width}x{height}", checkbox=size,
                              checks="month/export/finance/picker-scroll/outside-dismiss/reopen/focus/save/discard/department/other-person-fields PASS",
                              native_selects=audits, page_errors=errors, intercepted_row_writes=len([r for r in requests if r["path"] == "/api/edits"]))
                results.append(result)
                print(json.dumps(result, ensure_ascii=False), flush=True)
                context.close()
        finally:
            browser.close()
    (output / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("BROWSER CHECK: 2 viewports passed; all API requests intercepted", flush=True)


if __name__ == "__main__":
    main()
