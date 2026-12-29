# -*- coding: utf-8 -*-
"""月报和AI浏览器验收；全部API使用合成响应，不连接模型或业务库。"""
from __future__ import annotations

import copy
import csv
import io
import json
from pathlib import Path
import re
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

from ant_business_browser_check import fixture, BASE, ROOT

OUT = ROOT / "output/ant-design-frontend/report-ai"


def main():
    console_errors = []
    OUT.mkdir(parents=True, exist_ok=True)
    source = fixture()
    source["context"]["bootstrap"]["flags"]["exportMonthly"] = True
    from datetime import datetime
    from zoneinfo import ZoneInfo
    # 让待校验的特殊字符始终出现在当前报告月，避免日期变化后样例落到报告窗口外。
    source["data"]["goals"][0].update(goal='申报 <script>不执行</script>',
                                       fin=datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-01"))
    source["context"]["defaultMonth"] = "2026-09"
    calls, archives, logs, errors, unexpected = [], [], [], [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on('console', lambda message: console_errors.append(message.text) if message.type == 'error' else None)

        def api(route):
            request = route.request
            path = urlparse(request.url).path
            calls.append((request.method, path))
            payload = request.post_data_json if request.method in ("POST", "PUT") else None
            result = None
            if path == "/api/bootstrap": result = source["context"]["bootstrap"]
            elif path == "/api/ui-context": result = source
            elif path == "/api/user-state": result = {"saved": True}
            elif path == "/api/ai/analysis": result = {}
            elif path == "/api/alerts": result = {"alerts": [], "counts": {}}
            elif path == "/api/ai/analyze":
                assert payload["refresh"] is True and len(payload["prompt"]) <= 8000
                assert payload["asOf"] == "2026-09"
                result = {"content": "<img src=x onerror=alert(1)>\n【督办】合成建议", "at": "2026-11-06T02:00:00Z"}
            elif path == "/api/ai/chat":
                assert len(payload["context"]) <= 60000 and len(payload["history"]) <= 12
                assert payload["context"].index("合成主任") < payload["context"].index("P1|合成制剂项目")
                fail = payload["question"] == "合成中断问题"
                if not fail:
                    assert all("未完成片段" not in turn["content"] for turn in payload["history"])
                text = "未完成片段" if fail else "## 合成回答\n- **重点** P1\n- \n\n|项目|动作|\n|---|---|\n|P1|<img src=x onerror=alert(1)>|"
                body = "".join("event: delta\ndata: " + json.dumps({"text": text[i:i+3]}, ensure_ascii=False) + "\n\n" for i in range(0, len(text), 3))
                if not fail: body += 'event: done\ndata: {"chars":100}\n\n'
                route.fulfill(status=200, content_type="text/event-stream; charset=utf-8", body=body)
                return
            elif path == "/api/files":
                assert payload["category"] == "report"
                archives.append(copy.deepcopy(payload)); result = {"fileId": len(archives)}
            elif path == "/api/log": logs.extend(payload["entries"]); result = {"saved": len(payload["entries"])}
            else: unexpected.append((request.method, path)); route.fulfill(status=500, json={"detail": "未配置合成响应"}); return
            route.fulfill(status=200, json=result)

        page.route("http://127.0.0.1:5196/api/**", api)
        try:
            page.goto(BASE + "#/overview")
            expect(page.get_by_role("button", name="重新分析", exact=True)).to_be_enabled()
            assert not any(method == "POST" and path.startswith("/api/ai/") for method, path in calls)
            page.get_by_role("button", name="月度报告", exact=True).click()
            report = page.get_by_role("dialog", name=re.compile(r"研发项目月度工作报告"))
            month = report.get_by_role("textbox", name="报告月份").input_value()
            assert month != "2026-09"
            expect(report.get_by_text("按当前记录生成，非历史快照", exact=True)).to_be_visible()
            for width in (1440, 1280, 768):
                page.set_viewport_size({"width": width, "height": 1000})
                page.screenshot(path=str(OUT / f"report-{width}.png"), full_page=True)
            for button, suffix in (("导出 Word（.doc）", ".doc"), ("导出数据明细（.csv）", ".csv")):
                with page.expect_download() as download_info: report.get_by_role("button", name=button, exact=True).click()
                download = download_info.value
                assert month in download.suggested_filename and download.suggested_filename.endswith(suffix)
                download.save_as(OUT / download.suggested_filename)
            assert len(archives) == 2
            # Edge下载的.doc受本机DLP透明加密，交给Word原生打开检查，不在Python解码密文。
            doc = archives[0]["content"]
            assert f"研发项目月度工作报告（{month}）" in doc
            assert "&lt;script&gt;不执行&lt;/script&gt;" in doc and "<script>" not in doc
            csv_content = (OUT / archives[1]["filename"]).read_text(encoding="utf-8-sig")
            csv_rows = list(csv.reader(io.StringIO(csv_content)))
            assert csv_rows[2][1] == month and "2026-09" in csv_content and "NaN" not in csv_content
            assert csv_content == archives[1]["content"]
            report.locator(".ant-modal-close").click()
            page.get_by_role("button", name="月度报告", exact=True).click()
            expect(page.get_by_role("textbox", name="报告月份")).to_have_value(month)
            page.get_by_role("dialog", name=re.compile(r"研发项目月度工作报告")).locator(".ant-modal-close").click()
            page.set_viewport_size({"width": 1440, "height": 1000})
            page.get_by_role("button", name="重新分析", exact=True).click()
            expect(page.get_by_text(re.compile("合成建议"))).to_be_visible()
            assert page.locator("main img").count() == 0
            page.get_by_role("button", name="AI 助手", exact=True).click()
            chat = page.get_by_role("dialog", name=re.compile("AI 助手"))
            for question in ("合成中断问题", "合成完整问题"):
                chat.get_by_role("textbox", name="向AI提问").fill(question)
                chat.get_by_role("button", name=re.compile(r"发\s*送")).click()
                expect(chat.get_by_role("textbox", name="向AI提问")).to_be_enabled()
            expect(chat.get_by_text("未完成", exact=True)).to_be_visible()
            expect(chat.get_by_role("heading", name="合成回答", exact=True)).to_be_visible()
            expect(chat.get_by_role("table")).to_contain_text("<img src=x onerror=alert(1)>")
            assert chat.locator("img,script").count() == 0
            chat.get_by_role('textbox',name='向AI提问').fill('未发送草稿')
            chat.locator('.ai-chat-examples button').first.click()
            expect(chat.get_by_role('heading',name='合成回答',exact=True)).to_have_count(2)
            expect(chat.get_by_role('textbox',name='向AI提问')).to_have_value('未发送草稿')

            for width in (1440, 1280, 768):
                page.set_viewport_size({"width": width, "height": 1000})
                page.screenshot(path=str(OUT / f"chat-{width}.png"), full_page=True)
            assert len([item for item in calls if item == ("POST", "/api/ai/analyze")]) == 1
            assert len([item for item in calls if item == ("POST", "/api/ai/chat")]) == 3
            assert not unexpected and not errors, (unexpected, errors)
            result = {"checks": ["月报预览三种宽度", "报告月份独立", "Word和CSV真实下载", "下载与留档内容一致", "当前记录说明", "无自动模型请求", "显式分析一次", "流式Markdown安全文本", "中断不进入历史", "示例点击即发送且保留草稿", "AI抽屉三种宽度"],
                      "archives": [item["filename"] for item in archives], "audit_entries": len(logs), "page_errors": errors, "console_errors": console_errors, "unexpected_requests": unexpected}
            (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            print("Ant Design report and AI browser checks: PASS")
            print(json.dumps(result, ensure_ascii=False))
        except Exception:
            page.screenshot(path=str(OUT / "failure.png"), full_page=True)
            print(json.dumps({"errors": errors, "unexpected": unexpected}, ensure_ascii=False))
            raise
        finally: browser.close()


if __name__ == "__main__": main()
