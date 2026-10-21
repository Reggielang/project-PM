# -*- coding: utf-8 -*-
"""截图回归：实际页面配置下发后，筛选两行并把问题进度保存为数字。"""
from __future__ import annotations

from pathlib import Path
import sys
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

BOARD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BOARD))
from data.board_html import read_static, render_board
from data.datasets import field_error
from tests.monthly_report_browser_check import fixture


def main():
    data, bridge = fixture()
    for slot, i in enumerate((5, 24)):
        data["issues"][i].update(cat="设备管理", desc=f"设备管理问题{i}", prog=90 if slot == 0 else 60,
                                 status="已闭环" if slot == 0 else "进行中")
    edits = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel="msedge")
        try:
            page = browser.new_page(viewport=dict(width=1600, height=900))
            page.set_default_timeout(8000)
            page.on("dialog", lambda d: d.accept())

            def respond(route):
                req = route.request
                path = urlparse(req.url).path
                if path == "/":
                    route.fulfill(content_type="text/html", body=render_board(data, bridge))
                elif path.startswith("/static/"):
                    source = read_static(path.rsplit("/", 1)[-1])
                    route.fulfill(content_type=source[1], body=source[0])
                elif path == "/api/edits":
                    body = req.post_data_json
                    edits.append(body)
                    for change in body["changes"]:
                        for field, value in change["patch"].items():
                            error = field_error(change["dataset"], field, value)
                            if error:
                                route.fulfill(status=422, json=dict(detail=f"这些值填得不对：{field} {error}"))
                                return
                    for change in body["changes"]:
                        dataset, key = change["dataset"], change["rowKey"]
                        index = bridge["rowKeys"][dataset].index(key)
                        data[dataset][index].update(change["patch"])
                        bridge["rowVersions"][dataset][index] += 1
                    route.fulfill(json=dict(saved=len(body["changes"]), payload=dict(
                        data=data, rowKeys=bridge["rowKeys"], rowVersions=bridge["rowVersions"])))
                elif path.startswith("/api/ai/analysis"):
                    route.fulfill(json=dict(content=None, at=None))
                else:
                    route.fulfill(json=dict(items=[], total=0))

            page.route("**/*", respond)
            page.goto("http://pm-values.test/", wait_until="networkidle")
            page.locator("a.glink").filter(has_text="问题闭环底单").click()
            page.locator("#gq").fill("设备管理")
            expect(page.locator(".gtbl tbody tr")).to_have_count(2)
            control = page.locator('.gtbl [data-gk="prog"]').first
            control.fill("100")
            control.press("Tab")
            with page.expect_request(lambda r: urlparse(r.url).path == "/api/edits"):
                page.locator("#gsave button").last.click()
            change = edits[-1]["changes"][0]
            value = change["patch"]["prog"]
            error = field_error("issues", "prog", value)
            print(f"progress={value!r}; JSON type={type(value).__name__}; server validation={error or 'PASS'}", flush=True)
            assert not error, f"截图错误已复现：prog {error}"
            assert type(value) in (int, float) and value == 100
            assert change["rowKey"] == "issues-5" and change["version"] == 1, change
            expect(page.locator(".gstat")).to_contain_text("改动会先攒着")
            expect(page.locator('.gtbl [data-gk="prog"]').first).to_have_value("100")
            output = BOARD / "_work" / "monthly-report-check"
            output.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(output / "progress-save.png"))
            print("FILTERED PROGRESS SAVE: PASS; 2 rows; prog=100 (number); version=1", flush=True)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
