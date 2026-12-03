# -*- coding: utf-8 -*-
"""Measure data-grid and project-create opening with a synthetic, read-only snapshot.

Start Vite on 127.0.0.1:5196, then run with --phase before or --phase after.
All API requests are intercepted; this script never writes business data.
"""
from __future__ import annotations

import argparse
import copy
import json
import platform
import statistics
import sys
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

from ant_business_browser_check import BASE, ROOT, fixture

sys.path.insert(0, str(ROOT / "05-驾驶舱" / "board"))
from data import datasets as dataset_rules

OUT = ROOT / "output" / "ant-design-frontend" / "grid-performance"


def snapshot():
    source = fixture()
    projects = source["data"]["projects"]
    for index in range(3, 77):
        row = copy.deepcopy(projects[0])
        row.update(code=f"P{index}", name=f"合成制剂项目{index}")
        projects.append(row)
    context = source["context"]
    context["rowKeys"]["projects"] = [row["code"] for row in projects]
    context["rowVersions"]["projects"] = [4] * len(projects)
    context["editableFields"]["projects"] = sorted(dataset_rules.editable_fields_for("projects", with_locked=True))
    context["fieldRules"].update(dataset_rules.FIELD_RULES)
    return source


def percentile(values, p):
    ordered = sorted(values)
    return round(ordered[max(0, int(len(ordered) * p + 0.999999) - 1)], 1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", required=True)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    source = snapshot()
    writes, unexpected, errors, network = [], [], [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900}, timezone_id="Asia/Shanghai")
        context.add_init_script("""window.__gridLongTasks=[];new PerformanceObserver(list=>{
            for(const entry of list.getEntries())window.__gridLongTasks.push({start:entry.startTime,duration:entry.duration});
        }).observe({entryTypes:['longtask']});""")
        page = context.new_page()
        page.set_default_timeout(30000)
        page.on("pageerror", lambda error: errors.append(str(error)))

        def api(route):
            request = route.request
            path = request.url.split("/api/", 1)[1].split("?", 1)[0]
            if request.method not in ("GET", "PUT"):
                writes.append((request.method, path))
                route.fulfill(status=500, json={"detail": "只读性能测试禁止业务写入"})
            elif path == "bootstrap":
                route.fulfill(json=source["context"]["bootstrap"])
            elif path == "ui-context":
                route.fulfill(json=source)
            elif path == "alerts":
                route.fulfill(json={"alerts": [], "counts": {"badge": 0}})
            elif path == "user-state" and request.method == "PUT":
                route.fulfill(json={"status": "saved"})
            else:
                unexpected.append((request.method, path))
                route.fulfill(status=500, json={"detail": "测试未配置该接口"})

        def request_finished(request):
            path = urlparse(request.url).path
            if not path.startswith("/api/"):
                return
            timing = request.timing
            network.append({"path": path.removeprefix("/api/"),
                            "method": request.method,
                            "duration_ms": round(timing["responseEnd"], 1)})

        page.route("http://127.0.0.1:5196/api/**", api)
        page.on("requestfinished", request_finished)
        page.goto(BASE + "#/data", wait_until="networkidle", timeout=90000)
        page.get_by_role("button", name="项目主数据底单").wait_for(state="visible")
        grid_times, modal_times, long_tasks = [], [], []
        for _ in range(10):
            start = page.evaluate("performance.now()")
            page.get_by_role("button", name="项目主数据底单").click()
            cell = page.get_by_role("textbox", name="项目名称 P1", exact=True)
            cell.wait_for(state="visible")
            cell.focus()
            end = page.evaluate("performance.now()")
            assert cell.is_enabled()
            grid_times.append(round(end - start, 1))
            long_tasks.append(page.evaluate("([a,b])=>window.__gridLongTasks.filter(x=>x.start>=a&&x.start<=b)", [start, end]))

            start = page.evaluate("performance.now()")
            page.get_by_role("button", name="+ 新增项目").click()
            modal = page.get_by_role("dialog")
            first = modal.get_by_role("textbox", name="项目代码 新增")
            first.wait_for(state="visible")
            first.focus()
            end = page.evaluate("performance.now()")
            assert first.is_enabled()
            modal_times.append(round(end - start, 1))
            long_tasks.append(page.evaluate("([a,b])=>window.__gridLongTasks.filter(x=>x.start>=a&&x.start<=b)", [start, end]))
            page.keyboard.press("Escape")
            modal.wait_for(state="hidden")
            page.get_by_role("button", name="← 底单列表").click()
            page.get_by_role("button", name="项目主数据底单").wait_for(state="visible")

        result = {
            "phase": args.phase, "browser": browser.version, "os": platform.platform(),
            "viewport": {"width": 1440, "height": 900}, "projects": len(source["data"]["projects"]),
            "editable_project_fields": len(source["context"]["editableFields"]["projects"]),
            "grid_ms": grid_times, "grid_median_ms": round(statistics.median(grid_times), 1),
            "grid_p95_ms": percentile(grid_times, 0.95),
            "modal_ms": modal_times, "modal_median_ms": round(statistics.median(modal_times), 1),
            "modal_p95_ms": percentile(modal_times, 0.95),
            "long_tasks": long_tasks, "network": network,
            "business_writes": writes, "unexpected_requests": unexpected, "page_errors": errors,
        }
        target = OUT / f"{args.phase}.json"
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({key: value for key, value in result.items() if key not in ("long_tasks", "network")}, ensure_ascii=True))
        print(f"metrics: {target}")
        browser.close()
    assert not writes and not unexpected and not errors


if __name__ == "__main__":
    main()
