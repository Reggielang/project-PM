# -*- coding: utf-8 -*-
"""新前端基础交互验收，所有API由合成快照接管，不连接业务服务。"""
from __future__ import annotations

import copy
from ant_visual_capture import capture_state, visual_cases
import json
import re
import csv
from io import StringIO
from openpyxl import Workbook
from io import BytesIO
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
FRONTEND = ROOT / "05-驾驶舱" / "frontend"
OUT = ROOT / "output" / "ant-design-frontend" / "foundation"
BASE = "http://127.0.0.1:5196/static/ui/"


def issue_department_checks(page, current, writes, archives):
    row = current["data"]["issues"][0]
    original = row["respDept"]
    before = len(writes)
    dept = page.get_by_role("combobox", name="责任部门 I1")
    clean = page.get_by_text("改动会先攒着，点保存才写入数据库")
    save = page.get_by_role("button", name="保存（1处）")
    options = page.locator(".ant-select-dropdown:visible .ant-select-tree-title")
    domestic = options.filter(has_text=re.compile("^国内注册部$"))

    dept.click()
    expect(domestic).to_have_count(1)
    expect(page.locator(".ant-select-dropdown:visible .ant-select-tree-checkbox-checked")).to_have_count(3)
    expect(options.filter(has_text="国际注册")).to_have_count(0)
    page.keyboard.press("Escape")
    expect(clean).to_be_visible()
    dept.click()
    domestic.click()
    page.get_by_label("搜索底单").click()
    page.get_by_role("button", name="放弃修改").click()
    expect(clean).to_be_visible()

    # 恢复时顺序发生变化，进度草稿必须保留，导出仍取已保存原文。
    page.get_by_role("textbox", name="进度 I1").fill("55")
    dept.click()
    domestic.click()
    expect(page.get_by_text("2 处改动未保存（1 行）")).to_be_visible()
    page.get_by_label("搜索底单").click()
    with page.expect_download():
        page.get_by_role("button", name="⬇ 导出 Excel", exact=True).click()
    exported = list(csv.reader(StringIO(archives[-1]["content"])))
    assert original in exported[1] and "55" not in exported[1], exported
    dept.click()
    domestic.click()
    page.get_by_label("搜索底单").click()
    expect(save).to_be_visible()
    assert len(writes) == before
    save.click()
    expect(clean).to_be_visible()
    assert writes[before:] == [{"changes": [{"dataset": "issues", "rowKey": "I1", "version": 9, "patch": {"prog": 55}}]}]
    assert row["respDept"] == original

    dept.click()
    domestic.click()
    page.get_by_label("搜索底单").click()
    save.click()
    expect(clean).to_be_visible()
    assert len(writes) == before + 2
    assert writes[-1]["changes"] == [{"dataset": "issues", "rowKey": "I1", "version": 10,
                                      "patch": {"respDept": "汇宇制药-质量部、汇宇制药-化学研究一室"}}]
    assert set(row["resp"].split("、")) == {"李四", "张三", "王五"}


def main():
    console_errors = []
    OUT.mkdir(parents=True, exist_ok=True)
    source = json.loads((FRONTEND / "src/test/board-fixture.json").read_text(encoding="utf-8"))
    current = copy.deepcopy(source)
    writes = []
    unexpected = []
    errors = []
    audit = []
    operations = []
    archives = []
    conflict = False
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(15000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on('console', lambda message: console_errors.append(message.text) if message.type == 'error' else None)

        def api(route):
            request = route.request
            path = request.url.split("/api/", 1)[1].split("?", 1)[0]
            if path == "bootstrap":
                route.fulfill(json=current["context"]["bootstrap"])
            elif path == "ui-context":
                route.fulfill(json=current)
            elif path == "alerts":
                route.fulfill(json={"alerts": [], "counts": {"badge": 0}})
            elif path == "user-state" and request.method == "PUT":
                current["context"]["state"] = request.post_data_json["state"]
                route.fulfill(json={"status": "saved"})
            elif path == "log" and request.method == "POST":
                audit.extend(request.post_data_json["entries"])
                route.fulfill(json={"saved": len(request.post_data_json["entries"])})
            elif path == "files" and request.method == "POST":
                archives.append(request.post_data_json)
                route.fulfill(json={"fileId": len(archives)})
            elif path.startswith("files/"):
                content = archives[int(path.split('/')[1]) - 1]['content']
                workbook = Workbook(); sheet = workbook.active
                for row in csv.reader(StringIO(content)): sheet.append(row)
                buffer = BytesIO(); workbook.save(buffer)
                route.fulfill(body=buffer.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            elif path == "edits" and request.method == "POST":
                body = request.post_data_json
                writes.append(body)
                if conflict:
                    route.fulfill(status=409, json={"detail": "这一行已被其他人修改"})
                    return
                for change in body["changes"]:
                    dataset = change["dataset"]
                    position = current["context"]["rowKeys"][dataset].index(change["rowKey"])
                    assert change["version"] == current["context"]["rowVersions"][dataset][position]
                    current["data"][dataset][position].update(change["patch"])
                    current["context"]["rowVersions"][dataset][position] += 1
                    current["context"]["datasetTokens"][dataset] = "after-save"
                route.fulfill(json={"ok": True})
            else:
                unexpected.append((request.method, path))
                route.fulfill(status=500, json={"detail": "测试未配置该接口"})

        page.route("http://127.0.0.1:5196/api/**", api)
        page.goto(BASE + "#/data/projects", wait_until="networkidle", timeout=90000)
        # 首先检查实际渲染结果，再操作稳定的可访问名称。
        page.screenshot(path=str(OUT / "initial.png"), full_page=True)
        expect(page.get_by_role("menu", name="业务导航")).to_be_visible()
        expect(page.get_by_text("财务数据截止 2026-09")).to_be_visible()
        expect(page.get_by_text("合成用户", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="保存", exact=True)).to_be_disabled()
        for width, height in ((1440, 900), (1280, 800), (768, 900)):
            page.set_viewport_size({"width": width, "height": height})
            expect(page.get_by_role("textbox", name="项目名称 P1")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "宽表撑开了整页"
            expect(page.get_by_role("button", name="保存", exact=True)).to_be_visible()
            assert page.locator(".dataset-grid .ant-table-content").evaluate("el => el.scrollWidth > el.clientWidth"), "宽表缺少容器内滚动"
            page.screenshot(path=str(OUT / f"grid-{width}.png"), full_page=True)
        page.set_viewport_size({"width": 1440, "height": 900})
        name = page.get_by_role("textbox", name="项目名称 P1")
        name.fill("浏览器草稿")
        expect(page.get_by_text("1 处改动未保存（1 行）")).to_be_visible()
        assert writes == []
        page.get_by_role("menuitem", name="数据中心", exact=True).click()
        expect(page.get_by_role("dialog")).to_contain_text("有尚未保存的改动")
        capture_state(page, OUT, "leave-with-draft-confirm")
        page.get_by_role("button", name="继续编辑").click()
        expect(name).to_have_value("浏览器草稿")
        expect(page).to_have_url(BASE + "#/data/projects")
        page.get_by_role("button", name="保存（1处）").click()
        expect(page.get_by_text("改动会先攒着，点保存才写入数据库")).to_be_visible()
        assert len(writes) == 1
        assert writes[0]["changes"][0]["patch"] == {"name": "浏览器草稿"}
        conflict = True
        name.fill("冲突草稿")
        page.get_by_role("button", name="保存（1处）").click()
        expect(page.get_by_text("保存失败，填写内容已保留：这一行已被其他人修改")).to_be_visible()
        expect(name).to_have_value("冲突草稿")
        assert len(writes) == 2
        page.screenshot(path=str(OUT / "conflict.png"), full_page=True)
        page.get_by_role("button", name="放弃修改").click()
        expect(name).to_have_value("浏览器草稿")
        # 跨页隐藏的草稿与当前页草稿同批提交，仍携带各自读取版本。
        conflict = False
        current = copy.deepcopy(source)
        current["data"]["projects"] = [dict(source["data"]["projects"][0], code=f"P{i}", name=f"合成项目{i:02d}") for i in range(1, 57)]
        current["context"]["rowKeys"]["projects"] = [f"P{i}" for i in range(1, 57)]
        current["context"]["rowVersions"]["projects"] = list(range(4, 60))
        page.reload(wait_until="networkidle")
        page.get_by_role("textbox", name="项目名称 P1", exact=True).fill("隐藏行草稿")
        page.locator(".dataset-grid .ant-pagination-item-4").click()
        page.get_by_role("textbox", name="项目名称 P53", exact=True).fill("跨页草稿")
        expect(page.get_by_text("2 处改动未保存（2 行）")).to_be_visible()
        page.get_by_role("button", name="保存（2处）").click()
        expect(page.get_by_text("改动会先攒着，点保存才写入数据库")).to_be_visible()
        assert len(writes) == 3
        assert {(item["rowKey"], item["version"]) for item in writes[-1]["changes"]} == {("P1", 4), ("P53", 56)}
        # 多责任人值增选一人不会丢掉原有人员，也不自动保存。
        current = copy.deepcopy(source)
        current["data"]["issues"] = [{"cat": "IT", "code": "P1", "desc": "合成问题", "resp": "李四、王五", "respDept": "国内注册、质量部、国内注册部、化学研究一室", "prog": 20}]
        current["data"]["people"] = [{"name": name} for name in ("张三", "李四", "王五")]
        current["context"]["allowedDatasets"].append("issues")
        current["context"]["writableDatasets"].append("issues")
        paths = [["汇宇制药"]] + [["汇宇制药", name] for name in ("国内注册部", "质量部", "化学研究一室")]
        current["context"]["issueDepartments"] = {
            "paths": paths, "aliases": {**{p[-1]: "-".join(p) for p in paths}, "国内注册": "汇宇制药-国内注册部"}}
        current["context"]["editableFields"]["issues"] = ["resp", "respDept", "prog"]
        current["context"]["fieldRules"]["prog"] = {"kind": "num", "min": 0, "max": 100}
        current["data"]["meta"]["issueCats"] = ["IT"]
        current["context"]["rowKeys"]["issues"] = ["I1"]
        current["context"]["rowVersions"]["issues"] = [8]
        page.goto(BASE + "#/data/issues", wait_until="networkidle")
        page.reload(wait_until="networkidle")
        page.screenshot(path=str(OUT / "issues-multi.png"), full_page=True)
        page.get_by_role("combobox", name="责任人 I1").click()
        page.get_by_text("张三", exact=True).click()
        page.get_by_label("搜索底单").click()
        assert len(writes) == 3
        page.get_by_role("button", name="保存（1处）").click()
        expect(page.get_by_text("改动会先攒着，点保存才写入数据库")).to_be_visible()
        assert len(writes) == 4
        assert set(writes[-1]["changes"][0]["patch"]["resp"].split("、")) == {"李四", "王五", "张三"}
        assert list(writes[-1]["changes"][0]["patch"]) == ["resp"]
        assert len(audit) == 4
        assert all(entry["who"] == "合成用户" for entry in audit)
        readonly = copy.deepcopy(current)
        issue_department_checks(page, current, writes, archives)
        current = readonly
        current["context"]["writableDatasets"].remove("issues")
        page.reload(wait_until="networkidle")
        expect(page.get_by_role("combobox", name="责任部门 I1")).to_have_count(0)
        expect(page.get_by_text(current["data"]["issues"][0]["respDept"], exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="保存", exact=True)).to_be_disabled()
        assert len(writes) == 6
        # 导出覆盖所有匹配页，仍使用已保存值，不带网格草稿。
        current = copy.deepcopy(source)
        current['data']['projects'] = [dict(source['data']['projects'][0], code=f'P{i}', name=f'合成项目{i:02d}') for i in range(1, 57)]
        current['context']['rowKeys']['projects'] = [f'P{i}' for i in range(1, 57)]
        current['context']['rowVersions']['projects'] = list(range(4, 60))
        page.goto(BASE + '#/data/projects', wait_until='networkidle'); page.reload(wait_until='networkidle')
        page.get_by_role('textbox', name='项目名称 P1', exact=True).fill('不应导出的草稿')
        page.get_by_label('搜索底单').fill('合成项目')
        with page.expect_download() as download:
            page.get_by_role('button', name='⬇ 导出 Excel', exact=True).click()
        assert download.value.suggested_filename.endswith('.xlsx')
        exported = list(csv.reader(StringIO(archives[-1]['content'])))
        assert len(exported) == 57 and '不应导出的草稿' not in archives[-1]['content']
        assert all(f'P{i}' in archives[-1]['content'] for i in range(1, 57))
        assert len(writes) == 6
        assert errors == [], errors
        assert unexpected == [], unexpected
        browser.close()
    report = {"checks": ["中文布局", "服务端身份", "三种窗口尺寸", "显式保存", "行版本", "取消离开保留草稿", "409保留输入", "放弃恢复", "跨页隐藏草稿", "多人选择保留", "责任部门原文导出及恢复草稿", "进度与部门分开保存", "问题底单只读", "筛选跨页全部已保存数据留档及Excel下载"],
              "visual_cases":visual_cases,"writes_to_synthetic_handler": len(writes), "unexpected_requests": unexpected, "page_errors": errors}
    (OUT / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Ant Design foundation browser checks: PASS")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
