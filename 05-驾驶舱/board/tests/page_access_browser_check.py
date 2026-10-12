# -*- coding: utf-8 -*-
"""隔离 MySQL 下逐页检查导航、动态页启动和失权回退。"""
import json
import os

import pymysql
from playwright.sync_api import sync_playwright

from auth.page_access import PAGE_ORDER
from tests.permission_page_browser_check import BASE, cookie


def main():
    if not os.environ.get("PM_ACCESS_TEST_PORT"):
        raise RuntimeError("只允许在 PM_ACCESS_TEST_PORT 指定的隔离 MySQL 上执行")
    conn = pymysql.connect(
        host="127.0.0.1", port=int(os.environ["PM_ACCESS_TEST_PORT"]),
        user="root", password=os.environ["PM_ACCESS_TEST_PASSWORD"],
        database="pm_access_test", autocommit=False,
    )
    with conn.cursor() as cur:
        cur.execute("SELECT `role`, `allowed_pages` FROM `board_role_policies` "
                    "WHERE `role` IN ('Admin', 'PMO', '项目负责人')")
        old_pages = {role: pages for role, pages in cur.fetchall()}
        assert set(old_pages) == {"Admin", "PMO", "项目负责人"}
        cur.execute("SELECT 1 FROM `board_access_grants` WHERE `user_id` = 'browser-ordinary'")
        assert cur.fetchone() is None
        cur.execute("INSERT INTO `board_access_grants` "
                    "(`user_id`, `board_person_name`, `role`, `permissions`, "
                    "`allowed_pages`, `updated_by`) VALUES (%s, %s, %s, %s, %s, %s)",
                    ("browser-ordinary", "Browser Ordinary", "项目负责人",
                     '["查看本人项目"]', '["log"]', "browser-test"))
        cur.execute("SELECT `payload` FROM `board_dataset_rows` "
                    "WHERE `dataset` = 'meta' AND `row_key` = 'meta'")
        old_meta_row = cur.fetchone()
        old_meta = old_meta_row[0] if old_meta_row else None
        meta = {
            "asOf": "2026-08", "msName": {str(i): "M" + str(i) for i in range(1, 7)},
            "subtypes": {"制剂": [], "原料药": []}, "issueCats": [], "directors": {},
            "budgetScope": "", "yearBudget": 0, "namedBudget": 0, "otherBudget": 0,
            "spendAll": 0, "spendProj": 0, "nonProj": 0,
            "pwGroup": 0, "pwNamed": 0, "pwNonProj": 0,
        }
        cur.execute("INSERT INTO `board_dataset_rows` "
                    "(`dataset`, `row_key`, `row_index`, `payload`) VALUES ('meta', 'meta', 0, %s) "
                    "ON DUPLICATE KEY UPDATE `payload` = VALUES(`payload`), `deleted_at` = NULL",
                    (json.dumps(meta, ensure_ascii=False),))
    conn.commit()

    def set_pages(role, pages):
        with conn.cursor() as cur:
            cur.execute("UPDATE `board_role_policies` SET `allowed_pages` = %s "
                        "WHERE `role` = %s", (json.dumps(pages), role))
        conn.commit()

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                for key in PAGE_ORDER:
                    set_pages("Admin", [key])
                    context = browser.new_context()
                    context.add_cookies([cookie("admin-a")])
                    page = context.new_page()
                    errors = []
                    page.on("pageerror", lambda exc: errors.append(str(exc)))
                    response = page.goto(BASE + "/", wait_until="networkidle")
                    assert response.status == 200, (key, response.status)
                    state = page.evaluate("""() => ({
                        page: window.S && window.S.page,
                        nav: Array.from(document.querySelectorAll('#nav .nv'), x => x.dataset.k),
                        admin: !!document.querySelector('#admin-permissions-link'),
                        visible: document.documentElement.style.visibility !== 'hidden'
                    })""")
                    assert state == {"page": key, "nav": [key], "admin": True,
                                     "visible": True}, (key, state)
                    assert not errors, (key, errors)
                    context.close()

                set_pages("Admin", ["overview", "cost"])
                context = browser.new_context()
                context.add_cookies([cookie("admin-a")])
                response = context.request.put(BASE + "/api/user-state",
                                               data={"state": {"page": "cost"}})
                assert response.status == 200, response.text()
                set_pages("Admin", ["overview"])
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(BASE + "/", wait_until="networkidle")
                assert page.evaluate("window.S.page") == "overview"
                assert not errors, errors
                context.close()

                set_pages("PMO", ["log"])
                set_pages("项目负责人", ["log"])
                context = browser.new_context()
                context.add_cookies([cookie("pmo")])
                page = context.new_page()
                assert page.goto(BASE + "/", wait_until="networkidle").status == 200
                assert page.evaluate("window.S.page") == "log"
                assert page.locator("#admin-permissions-link").count() == 0
                context.close()

                context = browser.new_context()
                context.add_cookies([cookie("browser-ordinary")])
                assert context.request.get(BASE + "/").status == 403
                context.close()
            finally:
                browser.close()
    finally:
        for user_id, pages in old_pages.items():
            set_pages(user_id, json.loads(pages))
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_access_grants` WHERE `user_id` = 'browser-ordinary'")
            if old_meta is None:
                cur.execute("DELETE FROM `board_dataset_rows` "
                            "WHERE `dataset` = 'meta' AND `row_key` = 'meta'")
            else:
                cur.execute("UPDATE `board_dataset_rows` SET `payload` = %s "
                            "WHERE `dataset` = 'meta' AND `row_key` = 'meta'", (old_meta,))
        conn.commit()
        conn.close()
    print("九页单页导航、动态页进入、失权回退、PMO 日志、普通人日志拒绝：12 项通过")


if __name__ == "__main__":
    main()
