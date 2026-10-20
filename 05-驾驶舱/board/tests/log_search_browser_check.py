# -*- coding: utf-8 -*-
"""隔离 MySQL + 本机 Edge：真实页面、真实历史查询与下载。"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import socket
import threading
import tempfile
import time
from urllib.request import urlopen
import uuid

import uvicorn
from fastapi import Request
from playwright.sync_api import sync_playwright, expect

import config
from api import deps, routes_auth
from api.main import app
from auth.identity import DepartmentResolver
from auth.permissions import ALL_PERMISSIONS, BoardGrant
from auth.session import SESSION_COOKIE_NAME, Principal, encode_session
from db import engine
from tests.test_api import FakeDirectory


def main():
    host = os.environ.get("PM_ACCESS_TEST_HOST", "127.0.0.1")
    assert host in {"127.0.0.1", "localhost"} and os.environ.get("PM_ACCESS_TEST_PORT")
    config.MYSQL.update(host=host, port=int(os.environ["PM_ACCESS_TEST_PORT"]), user="root",
                        password=os.environ["PM_ACCESS_TEST_PASSWORD"], db="pm_access_test")
    config.BOARD_AUTH_ENABLED = True
    config.BOARD_SESSION_SECRET = "log-browser-test-secret"
    config.BOARD_SESSION_SECURE = False
    logging.getLogger().setLevel(logging.ERROR)
    engine.ensure_schema()
    run = uuid.uuid4().hex[:8]
    uid = "log-browser-" + run
    old_name, name, filler_name = "历史操作人-" + run, "张-" + run, "李-" + run
    seed_rows = [(uid, old_name, "2026/1/1 00:00:00", "最近800条以外的历史记录")]
    seed_rows += [(uid, name, "2026/1/9 09:00:00", "同日记录" + str(i)) for i in range(45)]
    seed_rows += [(uid, filler_name, "2026/10/20 10:00:00", "近期记录" + str(i)) for i in range(850)]
    conn = engine.get_conn()
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO `board_action_log` "
                        "(`user_id`,`actor_name`,`acted_at`,`action`,`detail`) VALUES (%s,%s,%s,'登录',%s)", seed_rows)
        cur.execute("INSERT INTO `board_dataset_rows` (`dataset`,`row_key`,`payload`) VALUES ('meta',%s,%s)",
                    (uid, json.dumps({"asOf":"2026-10","msName":{},
                                      "subtypes":{"制剂":[],"原料药":[]},"issueCats":[],"directors":[]})))
    conn.commit()
    conn.close()
    grant = BoardGrant(user_id=uid, display_name="浏览器测试-" + run, role="Admin", board_role="Admin",
                       permissions=frozenset(ALL_PERMISSIONS))
    deps.PERMISSIONS = FakeDirectory({uid: grant})
    deps.DEPARTMENTS = DepartmentResolver(resolver=lambda ids: [
        {"user_id": uid, "department_name": "测试室", "lookup_status": "OK"}])
    principal = Principal(uid, grant.display_name, (uid,))
    routes_auth._record_login(principal, Request({"type": "http", "headers": [], "client": ("127.0.0.1", 12345)}),
                              "隔离浏览器登录验证")
    with engine.get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM `board_action_log`")
            count_before = cur.fetchone()["n"]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", access_log=False))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            with urlopen(base + "/healthz", timeout=1):
                break
        except OSError:
            time.sleep(.1)
    else:
        raise RuntimeError("隔离测试服务器未启动")
    output = Path(tempfile.mkdtemp(prefix="pm-log-search-browser-"))
    errors, console_errors, steps = [], [], []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(viewport={"width":1440, "height":950}, accept_downloads=True)
            token = encode_session(principal, secret=config.BOARD_SESSION_SECRET, max_age=3600)
            context.add_cookies([{"name":SESSION_COOKIE_NAME, "value":token, "url":base}])
            page = context.new_page()
            page.set_default_timeout(8000)
            page.on("pageerror", lambda error: errors.append(error.stack))
            page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
            page.goto(base, wait_until="networkidle")
            page.locator('#nav .nv[data-k="log"]').click()
            expect(page.locator('#wrap h3')).to_contain_text(str(count_before))
            expect(page.locator('#wrap tbody tr')).to_have_count(20)
            steps.append("真实接口首屏：全部可见历史总数与20条分页")
            page.locator('#logActor').fill(old_name)
            page.locator('#logActor').press('Enter')
            expect(page.locator('#wrap tbody tr')).to_have_count(1)
            expect(page.locator('#wrap tbody')).to_contain_text("最近800条以外")
            page.locator('#logStartDate').fill('2026-01-01')
            page.locator('#logEndDate').fill('2026-01-01')
            page.get_by_role('button', name='查询', exact=True).click()
            expect(page.locator('#wrap tbody tr')).to_have_count(1)
            steps.append("回车姓名与同日组合查询找到最近800条之外记录")
            page.locator('#logStartDate').fill('2026-01-09')
            page.locator('#logEndDate').fill('2026-01-09')
            page.locator('#logActor').fill(name)
            page.get_by_role('button', name='查询', exact=True).click()
            expect(page.locator('.log-pager')).to_contain_text('共 45 条')
            page.get_by_role('button', name='下一页 ›', exact=True).click()
            expect(page.locator('.log-pager')).to_contain_text('2 / 3')
            page.get_by_role('button', name='下一页 ›', exact=True).click()
            expect(page.locator('#wrap tbody tr')).to_have_count(5)
            page.get_by_role('button', name='按时间排序', exact=True).click()
            expect(page.locator('.log-pager')).to_contain_text('1 / 3')
            expect(page.locator('#logActor')).to_have_value(name)
            steps.append("组合筛选45条：20/20/5分页，排序回第一页且保留条件")
            page.locator('#logReset').click()
            expect(page.locator('#logActor')).to_have_value('')
            expect(page.locator('#logStartDate')).to_have_value('')
            expect(page.locator('#logEndDate')).to_have_value('')
            expect(page.locator('#wrap tbody tr')).to_have_count(20)
            page.get_by_role('button', name='按时间排序', exact=True).click()
            expect(page.locator('#wrap tbody tr').first).to_contain_text('历史操作人')
            steps.append("重置清空条件，全历史时间升序跨页排序")
            page.locator('#logActor').fill('不存在-' + run)
            page.get_by_role('button', name='查询', exact=True).click()
            expect(page.get_by_text('无符合条件的日志。', exact=True)).to_be_visible()
            expect(page.locator('#logActor')).to_be_visible()
            page.locator('#logStartDate').fill('2026-10-21')
            page.locator('#logEndDate').fill('2026-10-20')
            page.get_by_role('button', name='查询', exact=True).click()
            expect(page.get_by_role('alert')).to_contain_text('开始日期不能晚于结束日期')
            page.locator('#logReset').click()
            expect(page.locator('#wrap tbody tr')).to_have_count(20)
            steps.append("无匹配保留控件，反向日期明确拒绝")
            page.evaluate("""() => { window.logLoadingSeen = false;
                new MutationObserver(() => { if (document.querySelector('#wrap [role=status]')?.textContent.includes('加载中'))
                    window.logLoadingSeen = true; }).observe(document.getElementById('wrap'), {childList:true,subtree:true}); }""")
            def fail_query(route):
                route.fulfill(status=503, content_type='application/json', body=json.dumps({"detail":"隔离测试查询失败"}))
            page.route('**/api/action-log?*', fail_query)
            page.get_by_role('button', name='查询', exact=True).click()
            expect(page.get_by_role('alert')).to_contain_text('隔离测试查询失败')
            assert page.evaluate('window.logLoadingSeen')
            page.unroute('**/api/action-log?*', fail_query)
            page.get_by_role('button', name='查询', exact=True).click()
            expect(page.locator('#wrap tbody tr')).to_have_count(20)
            steps.append("加载状态出现；模拟503有错误提示并能用真实接口重试")
            pending = []
            page.route('**/api/action-log?*', lambda route: pending.append(route))
            page.get_by_role('button', name='查询', exact=True).click()
            page.wait_for_timeout(100)
            page.locator('#nav .nv[data-k="overview"]').click()
            for route in pending:
                route.continue_()
            page.unroute('**/api/action-log?*')
            expect(page.locator('#pgTitle')).to_have_text('项目总览')
            page.wait_for_timeout(150)
            expect(page.locator('#pgTitle')).to_have_text('项目总览')
            page.locator('#nav .nv[data-k="log"]').click()
            expect(page.locator('#wrap tbody tr')).to_have_count(20)
            steps.append("请求期间切换页签，迟到响应不覆盖其他页面")
            with page.expect_download() as download_info:
                page.get_by_role('button', name='导出已加载日志', exact=True).click()
            download = download_info.value
            assert download.suggested_filename.startswith('系统操作日志_')
            csv_path = output / 'loaded-logs.csv'
            download.save_as(str(csv_path))
            content = csv_path.read_bytes().decode('utf-8-sig')
            assert filler_name in content and old_name not in content
            steps.append("原导出下载成功，仍仅含首屏已加载日志")
            for width in [1440,1024,768,320]:
                page.set_viewport_size({"width":width,"height":950})
                page.locator('#logActor').scroll_into_view_if_needed()
                for selector in ['#logStartDate','#logEndDate','#logActor','#logReset']:
                    box = page.locator(selector).bounding_box()
                    assert box and box['x'] >= 0 and box['x'] + box['width'] <= width + 1, (width,selector,box)
                (output / f'log-search-{width}.png').write_bytes(page.screenshot(full_page=True))
            steps.append("1440/1024/768/320px搜索控件均位于视口内")
            assert not errors, errors
            unexpected = [e for e in console_errors if '503' not in e]
            assert not unexpected, unexpected
            browser.close()
        with engine.get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT COUNT(*) AS n FROM `board_action_log`')
                assert cur.fetchone()['n'] == count_before
        steps.append("查询、重置、翻页和排序未增加或改写日志；登录留痕仍可读")
        report = {"status":"passed","steps":steps,"page_errors":errors,
                  "unexpected_console_errors":unexpected,"screenshots":str(output)}
        (output / 'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False,indent=2))
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        # 仅删除本轮在已断言的本机隔离库中创建的日志，避免污染后续全历史计数测试。
        with engine.get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM `board_action_log` WHERE `user_id` = %s", (uid,))
                cur.execute("DELETE FROM `board_dataset_rows` WHERE `dataset` = 'meta' AND `row_key` = %s", (uid,))
            conn.commit()


if __name__ == '__main__':
    main()
