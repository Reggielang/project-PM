# -*- coding: utf-8 -*-
"""Check that populated date/month grid cells show no duplicate text in calendar buttons."""
from __future__ import annotations

from playwright.sync_api import expect, sync_playwright

from ant_business_browser_check import BASE, fixture

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "output" / "ant-design-frontend" / "grid-date-display"
sys.path.insert(0, str(ROOT / "05-驾驶舱" / "board"))
from data import datasets as dataset_rules


def main():
    source = fixture()
    context = source["context"]
    context["fieldRules"].update(dataset_rules.FIELD_RULES)
    for dataset in context["allowedDatasets"]:
        if dataset not in dataset_rules.DATASET_NAMES:
            continue
        context["editableFields"][dataset] = sorted(dataset_rules.editable_fields_for(dataset, with_locked=True))
        rows = source["data"].get(dataset, [])
        if not rows:
            continue
        for field in context["editableFields"][dataset]:
            rule = context["fieldRules"].get(f"{dataset}.{field}", context["fieldRules"].get(field, {}))
            if rule.get("kind") in ("date", "month"):
                rows[0][field] = "2026-12" if rule["kind"] == "month" else "2026-12-02"

    errors, unexpected, writes, details = [], [], [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1600, "height": 1000})
        page.set_default_timeout(30000)
        page.on("pageerror", lambda error: errors.append(str(error)))

        def api(route):
            request = route.request
            path = request.url.split("/api/", 1)[1].split("?", 1)[0]
            if request.method not in ("GET", "PUT"):
                writes.append((request.method, path))
                route.fulfill(status=500, json={"detail": "只读显示检查禁止业务写入"})
            elif path == "bootstrap":
                route.fulfill(json=context["bootstrap"])
            elif path == "ui-context":
                route.fulfill(json=source)
            elif path == "alerts":
                route.fulfill(json={"alerts": [], "counts": {"badge": 0}})
            elif path == "user-state" and request.method == "PUT":
                route.fulfill(json={"status": "saved"})
            else:
                unexpected.append((request.method, path))
                route.fulfill(status=500, json={"detail": "测试未配置该接口"})

        page.route("http://127.0.0.1:5196/api/**", api)
        page.goto(BASE + "#/data", wait_until="networkidle", timeout=90000)
        expect(page.locator(".data-source-list tbody button").first).to_be_visible()
        titles = page.locator(".data-source-list tbody button").all_text_contents()
        assert len(titles) == 13, titles
        OUT.mkdir(parents=True, exist_ok=True)
        for index, title in enumerate(titles):
            page.get_by_role("button", name=title).click()
            expect(page.locator(".dataset-grid")).to_be_visible()
            picker = page.locator(".dataset-grid .calendar-trigger")
            for picker_index in range(picker.count()):
                control = picker.nth(picker_index).locator(".ant-picker-input input")
                value = control.input_value()
                if not value:
                    continue
                raw = picker.nth(picker_index).evaluate("e=>e.parentElement.querySelector(':scope > input')?.value")
                style = control.evaluate("e=>({color:getComputedStyle(e).color,opacity:getComputedStyle(e).opacity,width:e.getBoundingClientRect().width})")
                details.append({"sheet": title, "value": value, **style})
                assert raw == value, (title, raw, value)
                assert style["color"] == "rgba(0, 0, 0, 0)" or style["opacity"] == "0", (title, value, style)
            if index == 2:
                page.screenshot(path=str(OUT / "date-after.png"), full_page=True)
                first = picker.first
                first.click()
                expect(page.locator(".ant-picker-dropdown:visible")).to_be_visible()
                page.keyboard.press("Escape")
            page.get_by_role("button", name="← 底单列表").click()
            expect(page.locator(".data-source-list")).to_be_visible()
        browser.close()
    assert not errors and not unexpected and not writes, (errors, unexpected, writes)
    assert details
    dates = sum(len(item["value"]) == 10 for item in details)
    months = sum(len(item["value"]) == 7 for item in details)
    assert dates and months, (dates, months)
    print(f"sheets={len(titles)} populated_calendar_inputs={len(details)} dates={dates} months={months} text_hidden=all raw_values_intact=all calendar_popup=ok business_writes=0")


if __name__ == "__main__":
    main()
