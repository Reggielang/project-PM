# -*- coding: utf-8 -*-
"""Check 15-row data-grid pagination and controls with intercepted API responses."""
from __future__ import annotations

import copy
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from ant_grid_performance_browser_check import BASE, ROOT, snapshot

OUT = ROOT / "output" / "ant-design-frontend" / "grid-performance"


def main():
    source = snapshot()
    tasks = source["data"]["tasks"]
    for index in range(2, 18):
        row = copy.deepcopy(tasks[0])
        row["work"] = f"合成任务{index}"
        tasks.append(row)
    source["context"]["rowKeys"]["tasks"] = [f"T{index}" for index in range(1, 18)]
    source["context"]["rowVersions"]["tasks"] = [4] * len(tasks)
    writes, unexpected, errors = [], [], []
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(30000)
        page.on("pageerror", lambda error: errors.append(str(error)))

        def api(route):
            request = route.request
            path = request.url.split("/api/", 1)[1].split("?", 1)[0]
            if path == "bootstrap":
                result = source["context"]["bootstrap"]
            elif path == "ui-context":
                result = source
            elif path == "alerts":
                result = {"alerts": [], "counts": {"badge": 0}}
            elif path == "user-state" and request.method == "PUT":
                result = {"status": "saved"}
            elif path == "edits" and request.method == "POST":
                writes.append(request.post_data_json)
                result = {"ok": True}
            else:
                unexpected.append((request.method, path))
                route.fulfill(status=500, json={"detail": "测试未配置该接口"})
                return
            route.fulfill(json=result)

        page.route("http://127.0.0.1:5196/api/**", api)
        page.goto(BASE + "#/data", wait_until="networkidle", timeout=90000)
        page.get_by_role("button", name="项目主数据底单").click()
        rows = page.locator(".dataset-grid tbody tr.ant-table-row")
        expect(rows).to_have_count(15)
        assert rows.first.locator("td").first.inner_text() == "1"
        assert rows.last.locator("td").first.inner_text() == "15"
        assert page.locator(".dataset-grid .ant-table-body").count() == 0
        page.screenshot(path=str(OUT / "grid-projects-1280.png"), full_page=True)

        name = page.get_by_role("textbox", name="项目名称 P1", exact=True)
        name.fill("跨页草稿")
        for _ in range(5):
            page.locator(".dataset-grid .ant-pagination-next").click()
        expect(rows).to_have_count(1)
        assert rows.first.locator("td").first.inner_text() == "76"
        expect(rows.first).to_contain_text("P76")
        for _ in range(5):
            page.locator(".dataset-grid .ant-pagination-prev").click()
        expect(name).to_have_value("跨页草稿")
        page.get_by_role("button", name="放弃修改").click()
        expect(name).not_to_have_value("跨页草稿")

        page.locator(".dataset-grid th").filter(has_text="项目代码").click()
        page.locator(".dataset-grid th").filter(has_text="项目代码").click()
        expect(rows.first).to_contain_text("P76")
        page.get_by_role("textbox", name="搜索底单").fill("P76")
        expect(rows).to_have_count(1)
        page.get_by_role("textbox", name="搜索底单").fill("")

        owner = page.get_by_role("combobox", name="负责人 P76", exact=True)
        owner.click()
        expect(page.locator(".ant-select-dropdown:visible")).to_be_visible()
        page.keyboard.press("Escape")
        page.get_by_label("选择项目启动时间 P76").click()
        expect(page.locator(".ant-picker-dropdown:visible")).to_be_visible()
        page.keyboard.press("Escape")
        page.set_viewport_size({"width": 768, "height": 900})
        page.screenshot(path=str(OUT / "grid-projects-768.png"), full_page=True)
        assert page.locator(".dataset-grid .ant-table-content").evaluate("e=>e.scrollWidth>e.clientWidth")
        assert page.get_by_role("button", name="保存", exact=True).is_visible()

        page.get_by_role("button", name="← 底单列表").click()
        page.get_by_role("button", name="进度计划底单").click()
        expect(rows).to_have_count(15)
        page.locator(".dataset-grid .ant-pagination-next").click()
        expect(rows).to_have_count(2)
        assert rows.last.locator("td").first.inner_text() == "17"
        expect(rows.last).to_contain_text("合成任务17")
        assert page.locator(".dataset-grid .ant-table-body").count() == 0
        page.get_by_role("button", name="← 底单列表").click()
        page.locator(".data-source-list tbody button").first.wait_for(state="visible")
        titles = page.locator(".data-source-list tbody button").all_text_contents()
        assert len(titles) == 13, titles
        for title in titles:
            page.get_by_role("button", name=title).click()
            expect(page.locator(".dataset-grid")).to_be_visible()
            assert page.locator(".dataset-grid tbody tr.ant-table-row").count() <= 15, title
            assert page.locator(".dataset-grid .ant-table-body").count() == 0, title
            page.get_by_role("button", name="← 底单列表").click()

        source["context"]["allowedDatasets"] = ["projects"]
        source["context"]["writableDatasets"] = []
        page.reload(wait_until="networkidle")
        restricted = page.locator(".data-source-list tbody button").all_text_contents()
        assert restricted == ["项目主数据底单"], restricted
        page.goto(BASE + "#/data/issues", wait_until="networkidle")
        expect(page.get_by_text("没有可访问的底单")).to_be_visible()
        assert page.locator(".dataset-grid").count() == 0
        browser.close()
    assert not writes and not unexpected and not errors, (writes, unexpected, errors)
    print("projects 76 rows: 15/15/15/15/15/1; tasks 17 rows: 15/2; all 13 sheets and restricted access passed; business writes: 0")
    print(f"screenshots: {OUT / 'grid-projects-1280.png'}, {OUT / 'grid-projects-768.png'}")


if __name__ == "__main__":
    main()
