# -*- coding: utf-8 -*-
"""权限/系统日志合成API浏览器验收；不修改真实角色和成员。"""
import copy
from ant_visual_capture import capture_state, visual_cases
import json
from pathlib import Path
import re
from urllib.parse import urlparse, parse_qs, unquote

from playwright.sync_api import expect, sync_playwright
from ant_business_browser_check import fixture, BASE, ROOT

OUT = ROOT / "output/ant-design-frontend/permissions-log"


def main():
    console_errors = []
    OUT.mkdir(parents=True, exist_ok=True)
    source = fixture()
    source["context"]["bootstrap"]["allowedPages"] = []
    source["context"]["bootstrap"]["canManagePermissions"] = True
    source["context"]["bootstrap"]["flags"]["viewLog"] = True
    source["context"]["log"] = [{"t": "2026-10-01", "who": "原加载操作人", "pg": "项目总览", "act": "读取", "det": "合成原始日志"}]
    roles = [{"role": name, "memberCount": 2, "version": 7, "permissions": ["查看全部项目", "编辑/导出"],
              "allowedPages": ["it", "issues"] if name == "IT部" else ["overview", "log"], "issueCategories": None}
             for name in ["Admin", "IT部", "PMO", "项目管理", "董事长", "所长", "项目负责人"]]
    person = {"userId": "synth-user", "displayName": "合成成员", "inRoster": True, "departments": ["合成科室"],
              "grant": {"role": "Admin", "version": 8, "boardPersonName": "合成成员(2)"}}
    calls, writes, errors, unexpected = [], [], [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on('console', lambda message: console_errors.append(message.text) if message.type == 'error' else None)

        def api(route):
            request = route.request; parsed = urlparse(request.url); path = unquote(parsed.path)
            calls.append((request.method, path, parsed.query))
            payload = request.post_data_json if request.method in ("POST", "PUT") else None
            status = 200; result = {}
            if path == "/api/bootstrap": result = source["context"]["bootstrap"]
            elif path == "/api/ui-context": result = source
            elif path == "/api/admin/permissions/meta": result = {"roles": [role["role"] for role in roles], "permissions": [], "pages": ["overview", "issues", "risk", "staff", "budget", "capacity", "it", "engineering", "data", "log"], "issueCategories": ["IT", "AI相关"]}
            elif path == "/api/admin/roles": result = {"roles": roles}
            elif path.endswith("/members"): result = {"members": [person]}
            elif path.startswith("/api/admin/roles/") and request.method == "PUT":
                role = next(row for row in roles if row["role"] == path.rsplit("/", 1)[1])
                assert payload["expectedVersion"] == role["version"]
                role.update(payload); role["version"] += 1
                writes.append((path, copy.deepcopy(payload))); result = {"role": role}
            elif path == "/api/admin/permissions": result = {"people": [person] if parse_qs(parsed.query).get("q") == ["合成"] else []}
            elif path == "/api/admin/permissions/synth-user":
                if request.method == "GET": result = person
                else:
                    writes.append((path, copy.deepcopy(payload)))
                    status = 409; result = {"detail": "不能撤销最后一个Admin" if request.method == "DELETE" else "成员版本冲突"}
            elif path == "/api/action-log":
                params = parse_qs(parsed.query)
                assert params.get("sort", ["id"])[0] in ["id", "t", "who", "ip", "pg", "act", "det"]
                result = {"items": [{"id": 100, "t": "2026-11-01", "who": "合成查询操作人", "ip": "127.0.0.1", "pg": "项目总览", "act": "合成操作", "det": "完整合成详情 <img src=x>"}], "page": int(params.get("page", ["1"])[0]), "pageSize": 50, "total": 101}
            elif path == "/api/user-state": result = {"saved": True}
            else: unexpected.append((request.method, path)); status = 500; result = {"detail": "未配置合成API"}
            route.fulfill(status=status, json=result)

        page.route("http://127.0.0.1:5196/api/**", api)
        try:
            page.goto(BASE)
            expect(page.get_by_role("heading", name="角色权限管理")).to_be_visible()
            expect(page.get_by_role("button", name="保存角色权限")).to_be_visible()
            assert not any(path == "/api/ui-context" for _, path, _ in calls), "无业务页面Admin不应读取业务快照"
            assert not writes
            for label, exclusive, annual in [
                ("关联业务负责人", False, False), ("项目管理", False, True),
                ("董事长", True, True), ("所长", False, True), ("项目负责人", False, True),
            ]:
                page.get_by_role("button", name=re.compile(label + r"\s*2\s*人")).click()
                for text, enabled in (("IT项目（总览、工程）", exclusive), ("工程部", exclusive),
                                      ("项目预算", annual), ("承接预测", annual)):
                    box = expect(page.get_by_role("checkbox", name=text, exact=True))
                    box.to_be_enabled() if enabled else box.to_be_disabled()
                if label == "关联业务负责人":
                    expect(page.get_by_role("checkbox", name="编辑/导出")).to_be_disabled()
                if label == "项目管理":
                    expect(page.get_by_role("checkbox", name="人员效率")).to_be_disabled()
                    expect(page.get_by_role("checkbox", name="编辑/导出")).to_be_enabled()
            assert not writes
            page.get_by_role("button", name=re.compile(r"IT部\s*2\s*人")).click()
            expect(page.get_by_role("checkbox", name="IT项目（总览、工程）", exact=True)).to_be_enabled()
            expect(page.get_by_role("checkbox", name="工程部", exact=True)).to_be_disabled()
            page.get_by_role("checkbox", name=re.compile("不限类别$")).uncheck()
            for width in (1440, 1280, 768):
                page.set_viewport_size({"width": width, "height": 1000}); page.screenshot(path=str(OUT / f"permissions-{width}.png"), full_page=True)
            page.get_by_role("button", name="保存角色权限", exact=True).click()
            expect(page.get_by_role("dialog", name="角色权限已保存")).to_be_visible()
            capture_state(page, OUT, "role-save-feedback")
            page.get_by_role("button", name="知道了", exact=True).click()
            assert writes[0][1]["issueCategories"] == [] and writes[0][1]["expectedVersion"] == 7
            page.get_by_role("textbox", name="搜索人员").fill("合成")
            expect(page.get_by_role("button", name="合成成员 · synth-user").last).to_be_visible()
            page.get_by_role("button", name="合成成员 · synth-user").last.click()
            member = page.get_by_role("region", name="成员授权 · 合成成员", exact=True)
            member.get_by_role("textbox", name="看板匹配姓名").fill("合成成员(3)")
            member.get_by_role("button", name="保存成员", exact=True).click()
            expect(member.get_by_text("成员版本冲突", exact=True)).to_be_visible()
            expect(member.get_by_role("textbox", name="看板匹配姓名")).to_have_value("合成成员(3)")
            assert writes[-1][1]["expectedVersion"] == 8
            member.get_by_role("button", name="撤销授权", exact=True).click()
            confirm = page.get_by_role("dialog", name="确定撤销 synth-user 的驾驶舱授权？")
            expect(confirm).to_be_visible()
            capture_state(page, OUT, "revoke-member-confirm")
            confirm.get_by_role("button", name=re.compile(r"取\s*消")).click()
            assert len(writes) == 2
            member.get_by_role("button", name="撤销授权", exact=True).click()
            page.get_by_role("dialog", name="确定撤销 synth-user 的驾驶舱授权？").get_by_role("button", name="撤销授权", exact=True).click()
            expect(member.get_by_text("不能撤销最后一个Admin", exact=True)).to_be_visible()
            member.get_by_role("button", name=re.compile(r"取\s*消")).click()
            source["context"]["bootstrap"]["allowedPages"] = ["log"]
            page.close()
            page = browser.new_page(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on('console', lambda message: console_errors.append(message.text) if message.type == 'error' else None)
            page.route("http://127.0.0.1:5196/api/**", api)
            page.goto(BASE + "#/log")
            expect(page.get_by_text("合成查询操作人", exact=True)).to_be_visible()
            log_requests = len([item for item in calls if item[1] == "/api/action-log"])
            page.get_by_role("textbox", name="操作人", exact=True).fill("指定姓名")
            assert len([item for item in calls if item[1] == "/api/action-log"]) == log_requests
            page.get_by_role("button", name=re.compile(r"查\s*询")).click()
            expect(page.get_by_text("合成查询操作人", exact=True)).to_be_visible()
            assert any(parse_qs(query).get("actor") == ["指定姓名"] for _, path, query in calls if path == "/api/action-log")
            expect(page.get_by_role("cell", name="完整合成详情 <img src=x>", exact=True)).to_be_visible()
            assert page.locator('main img').count() == 0
            with page.expect_download() as download_info: page.get_by_role("button", name="导出已加载日志", exact=True).click()
            download = download_info.value; path = OUT / download.suggested_filename; download.save_as(path)
            content = path.read_text(encoding="utf-8-sig")
            assert "原加载操作人" in content and "合成查询操作人" not in content
            for label, expected_page in [('末页 »',3),('上一页',2),('« 首页',1),('下一页',2)]:
                page.get_by_role('button',name=label,exact=True).click()
                expect(page.get_by_text('合成查询操作人',exact=True)).to_be_visible()
                query=[query for _,path,query in calls if path=='/api/action-log'][-1]
                assert parse_qs(query).get('page') == [str(expected_page)]
                assert parse_qs(query).get('actor') == ['指定姓名']
            for direction in ['desc','asc']:
                page.get_by_role('columnheader',name='时间',exact=True).click()
                expect(page.get_by_text('合成查询操作人',exact=True)).to_be_visible()
                query=parse_qs([query for _,path,query in calls if path=='/api/action-log'][-1])
                assert query['page']==['1'] and query['sort']==['t'] and query['direction']==[direction]
                assert query['actor']==['指定姓名']
            capture_state(page, OUT, 'log-populated')
            assert not errors and not unexpected, (errors, unexpected)
            result = {"checks": ["无业务页面Admin管理入口", "打开零写入", "类别空选与不限不同", "IT双页共用授权和工程独立", "成员409保留输入", "撤销取消零写入", "最后Admin错误反馈", "日志服务端显式检索", "原首页/前后页/末页及条件保持", "排序先降序再升序并回首页", "完整日志安全文本", "原已加载日志导出", "三种宽度"], "visual_cases":visual_cases,"synthetic_writes": len(writes), "page_errors": errors, "console_errors": console_errors, "unexpected_requests": unexpected}
            (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            print("Ant Design permissions and log browser checks: PASS"); print(json.dumps(result, ensure_ascii=False))
        except Exception:
            page.screenshot(path=str(OUT / "failure.png"), full_page=True); raise
        finally: browser.close()


if __name__ == "__main__": main()
