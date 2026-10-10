# -*- coding: utf-8 -*-
"""隔离 MySQL + Edge 浏览器的关键指标手工集成检查。"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
import base64
from urllib.request import urlopen

import uvicorn
from playwright.sync_api import sync_playwright

import config
from api import deps
from api.main import app
from auth.identity import DepartmentResolver
from auth.permissions import BoardGrant, PERM_EDIT_EXPORT, PERM_VIEW_ALL
from auth.session import SESSION_COOKIE_NAME, Principal, encode_session
from db import engine
from tests.test_api import FakeDirectory


def main():
    assert os.environ.get("PM_KM_TEST_DB") == "1"
    assert config.MYSQL["host"] == "127.0.0.1" and config.MYSQL["db"] == "pm_km_test"
    logging.getLogger().setLevel(logging.ERROR)
    code = "BROWSER" + uuid.uuid4().hex[:8].upper()
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO `board_dataset_rows` "
                        "(`dataset`, `row_key`, `payload`) VALUES ('projects', %s, %s)",
                        ("project-" + code, json.dumps({"code": code, "name": "Browser test",
                                                       "owner": "Tester", "team": ["Tester"]})))
        conn.commit()
    finally:
        conn.close()

    grant = BoardGrant(user_id="uid-1", display_name="Tester", role="项目负责人",
                       board_role="项目负责人",
                       permissions=frozenset((PERM_VIEW_ALL, PERM_EDIT_EXPORT)))
    deps.PERMISSIONS = FakeDirectory({"uid-1": grant})
    deps.DEPARTMENTS = DepartmentResolver(resolver=lambda ids: [
        {"user_id": next(iter(ids)), "department_name": "Test dept", "lookup_status": "OK"}
    ])
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=38765,
                                           log_level="error", access_log=False))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = "http://127.0.0.1:38765"
    for _ in range(100):
        try:
            with urlopen(base + "/healthz", timeout=1) as response:
                if response.status == 200:
                    break
        except Exception:
            time.sleep(.1)
    else:
        raise RuntimeError("测试服务器未启动")

    errors = []
    steps = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(accept_downloads=True, viewport={"width": 1440, "height": 950})
            token = encode_session(Principal("uid-1", "Tester", ("uid-1",)),
                                   secret=config.BOARD_SESSION_SECRET, max_age=3600)
            context.add_cookies([{"name": SESSION_COOKIE_NAME, "value": token, "url": base}])
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("dialog", lambda dialog: dialog.accept())
            requests = []
            page.on("request", lambda request: requests.append(request.url))
            page.goto(base, wait_until="domcontentloaded")
            assert not any("/api/km/" + module + "?" in url for url in requests
                           for module in ("ref", "bn", "eq", "mat", "mth", "frm", "pv",
                                          "nc", "be", "stb", "dos", "rp", "dev", "fda")), requests
            steps.append("首屏未装载专项台账")
            page.locator('#nav .nv[data-k="km"]').click()
            page.locator("#kmProjInput").fill(code)
            page.locator('#kmProjList .kmopt[data-code="' + code + '"]').click()
            modules = ["ref", "bn", "eq", "mat", "mth", "frm", "pv", "nc",
                       "be", "stb", "dos", "rp", "dev", "fda"]
            for module in modules:
                page.locator('#kmMatrix .kmc[data-k="' + module + '"]').click()
                page.locator('#kmLedger .kmx-att[data-row-key=""][data-section-key=""]').wait_for()
                assert page.locator('#kmLedger .kmx-att[data-row-key=""][data-section-key=""] input[type=file]').count() == 1
            steps.append("14 个专项空台账均显示公共附件")

            page.locator('#kmMatrix .kmc[data-k="eq"]').click()
            page.locator('#kmAdd').click()
            chain_dates = page.locator('#modal #kmChain input.kmdate')
            assert chain_dates.count() == 12
            assert all(chain_dates.nth(i).get_attribute('type') == 'date' for i in range(12))
            assert page.locator('#modal [data-f="need_date"]').get_attribute('type') == 'date'
            assert page.locator('#modal [data-f="promise_date"]').get_attribute('type') == 'date'
            chain_dates.first.fill('2026-10-10')
            assert chain_dates.first.input_value() == '2026-10-10'
            page.evaluate("window.closeModal()")
            page.locator('#kmMatrix .kmc[data-k="ref"]').click()
            page.locator('#kmAdd').click()
            assert page.locator('#modal [data-derived="1"]').get_attribute('type') == 'date'
            page.evaluate("window.closeModal()")
            steps.append("采购进度链及台账日期为日期选择框")

            page.locator('#kmMatrix .kmc[data-k="nc"]').click()
            public = page.locator('#kmLedger .kmx-att[data-row-key=""][data-section-key=""]').first
            content = b"%PDF-1.4\nBrowser fixture"
            public.locator('input[type=file]').set_input_files({
                "name":"evidence.pdf", "mimeType":"application/pdf", "buffer":content})
            public.get_by_text("evidence.pdf").wait_for()
            with page.expect_download() as download_info:
                public.get_by_text("下载").click()
            download = download_info.value
            assert download.suggested_filename == "evidence.pdf"
            assert download.path().read_bytes() == content
            public.locator('[data-att-delete]').click()
            public.get_by_text("暂无附件").wait_for()
            png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=")
            public.locator('input[type=file]').set_input_files({
                "name":"preview.png", "mimeType":"image/png", "buffer":png})
            public.get_by_text("preview.png").wait_for()
            with page.expect_popup() as popup_info:
                public.get_by_text("预览").click()
            popup = popup_info.value
            popup.wait_for_load_state()
            preview_response = context.request.get(popup.url)
            assert preview_response.status == 200 and preview_response.body() == png
            popup.close()
            public.locator('[data-att-delete]').click()
            public.get_by_text("暂无附件").wait_for()
            steps.append("空专项 PDF 下载与图片预览、删除")

            page.locator('#kmAdd').click()
            page.locator('#modal [data-f="name"]').fill("毒理研究")
            page.locator('#modal [data-f="note"]').fill("剂量组 A；异常发现 B；风险 C")
            page.locator('#kmSave').click()
            page.get_by_text("剂量组 A；异常发现 B；风险 C").wait_for()
            page.locator('#kmLedger .kmrow').first.click()
            assert page.locator('#modal [data-f="note"]').input_value() == "剂量组 A；异常发现 B；风险 C"
            page.evaluate("window.closeModal()")
            steps.append("既有非临床备注保存、表格显示与打开读回")

            page.locator('#kmMatrix .kmc[data-k="frm"]').click()
            page.locator('#kmxFormType').select_option(label="简单制剂")
            page.locator('[data-formula="synthesis_route"]').fill("A→B")
            page.locator('#kmxAddStep').click()
            page.locator('[data-step="0"][data-step-field="equation"]').fill("A→B")
            page.locator('#kmxSaveFormula').click()
            page.get_by_text("处方档案已保存").wait_for(timeout=5000)
            assert page.locator('[data-step="0"][data-step-field="equation"]').input_value() == "A→B"
            step_box = page.locator('#kmLedger .kmx-att[data-section-key^="step:"]').first
            step_box.locator('input[type=file]').set_input_files({
                "name":"step.pdf", "mimeType":"application/pdf", "buffer":content})
            step_box.get_by_text("step.pdf").wait_for()
            page.reload(wait_until="domcontentloaded")
            page.locator('#nav .nv[data-k="km"]').click()
            page.locator("#kmProjInput").fill(code)
            page.locator('#kmProjList .kmopt[data-code="' + code + '"]').click()
            page.locator('#kmMatrix .kmc[data-k="frm"]').click()
            page.locator('#kmLedger .kmx-att[data-section-key^="step:"]').first.get_by_text("step.pdf").wait_for()
            assert page.locator('[data-step="0"][data-step-field="equation"]').input_value() == "A→B"
            page.locator('#kmxGenerate').click()
            page.wait_for_function("document.querySelectorAll('#kmLedger .kmrow').length === 10")
            page.locator('[data-restore]').first.click()
            page.wait_for_function("document.querySelectorAll('#kmLedger .kmrow').length === 0")
            steps.append("处方档案、反应步骤及章节附件刷新读回；10 项生成和恢复")

            page.locator('#kmMatrix .kmc[data-k="stb"]').click()
            page.locator('#kmAdd').click()
            page.locator('#modal [data-f="type"]').fill("加速")
            page.locator('#modal [data-f="spec"]').fill("1mg")
            page.locator('#kmSave').click()
            page.wait_for_function("document.querySelectorAll('#kmLedger .kmrow').length === 1")
            page.locator('#kmxAddLimit').click()
            page.locator('#modal [data-limit="metric"]').fill("含量")
            page.locator('#modal [data-limit="unit"]').fill("%")
            page.locator('#modal [data-limit="warning_upper"]').fill("105")
            page.locator('#modal [data-limit="shelf_upper"]').fill("110")
            page.locator('#kmxModalSave').click()
            page.locator('#kmxAddPoint').click()
            page.locator('#modal [data-point="batch"]').fill("B1")
            page.locator('#modal [data-point="metric"]').fill("含量")
            page.locator('#modal [data-point="unit"]').fill("%")
            page.locator('#modal [data-point="month"]').fill("0")
            page.locator('#modal [data-point="value"]').fill("105")
            page.locator('#kmxModalSave').click()
            page.locator('.kmx-chart').wait_for()
            assert "警戒 P2" in page.locator('#kmLedger').inner_text()
            assert "105" in page.locator('#kmLedger').inner_text()
            page.locator('#kmxAnalysis').click()
            page.locator('#modal [data-analysis="anomaly"]').fill("上升")
            page.locator('#modal [data-analysis="cause"]').fill("待复核")
            page.locator('#modal [data-analysis="action"]').fill("复测")
            page.locator('#kmxModalSave').click()
            page.get_by_text("待复核").wait_for()
            steps.append("稳定性条件、限度、检测点、图表、异常原因保存")

            for module, count in (("dos",12),("dev",41)):
                page.locator('#kmMatrix .kmc[data-k="' + module + '"]').click()
                page.locator('#kmxGenerate').click()
                page.wait_for_function("document.querySelectorAll('#kmLedger .kmrow').length === " + str(count))
                if module == "dos":
                    page.locator('#kmLedger .kmrow').first.click()
                    rowbox = page.locator('#modal .kmx-att[data-row-key]')
                    rowbox.locator('input[type=file]').set_input_files({
                        "name":"row.pdf", "mimeType":"application/pdf", "buffer":content})
                    rowbox.get_by_text("row.pdf").wait_for()
                    page.evaluate("window.closeModal()")
                if module == "dev":
                    page.locator('#kmLedger .kmrow').first.click()
                    for field in ('plan', 'actual'):
                        assert page.locator('#modal [data-f="' + field + '"]').get_attribute('type') == 'date'
                    page.locator('#modal [data-f="plan"]').fill('2026-12-01')
                    page.locator('#modal [data-f="actual"]').fill('2026-12-02')
                    page.locator('#kmSave').click()
                    page.locator('#kmLedger .kmrow').first.click()
                    assert page.locator('#modal [data-f="plan"]').input_value() == '2026-12-01'
                    assert page.locator('#modal [data-f="actual"]').input_value() == '2026-12-02'
                    page.evaluate("window.closeModal()")
                steps.append(module + " 标准清单 " + str(count) + " 项")

            page.locator('#kmMatrix .kmc[data-k="fda"]').click()
            for field in ('notify_date', 'insp_date', 'actual_date'):
                assert page.locator('[data-fda="' + field + '"]').get_attribute('type') == 'date'
            page.locator('[data-fda="inspection_type"]').select_option(label="PAI 批准前检查")
            page.locator('[data-fda="status"]').select_option(label="准备中")
            page.locator('[data-fda="notify_date"]').fill("2026-10-09")
            page.locator('[data-fda="insp_date"]').fill("2026-11-01")
            page.locator('[data-fda="actual_date"]').fill("2026-11-03")
            page.locator('#kmxSaveFda').click()
            page.get_by_text("检查信息已保存").wait_for()
            assert [page.locator('[data-fda="' + field + '"]').input_value()
                    for field in ('notify_date', 'insp_date', 'actual_date')] == [
                        '2026-10-09', '2026-11-01', '2026-11-03']
            page.locator('#kmxGenerate').click()
            page.wait_for_function("document.querySelectorAll('#kmLedger .kmrow').length === 15")
            assert page.locator('[data-fda="inspection_type"]').input_value() == "PAI 批准前检查"
            steps.append("FDA 检查信息读回与 15 项风险清单")
            assert not errors, errors
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    print("project", code)
    for step in steps:
        print("PASS", step)
    print("page_errors", len(errors))


if __name__ == "__main__":
    main()
