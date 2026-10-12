# -*- coding: utf-8 -*-
"""对运行在隔离 MySQL 的本地服务做权限管理页浏览器验收。"""
import json
import os
from uuid import uuid4

import pymysql
from playwright.sync_api import sync_playwright, expect

from auth.session import Principal, SESSION_COOKIE_NAME, encode_session


BASE = os.environ.get("PM_ACCESS_TEST_URL", "http://127.0.0.1:18765")


def cookie(user_id):
    return {
        "name": SESSION_COOKIE_NAME,
        "value": encode_session(Principal(user_id, user_id), secret="test-secret", max_age=3600),
        "url": BASE,
    }


def main():
    if not os.environ.get("PM_ACCESS_TEST_PORT"):
        raise RuntimeError("只允许在 PM_ACCESS_TEST_PORT 指定的隔离 MySQL 上执行")
    user_id = "browser-" + uuid4().hex[:12]
    conn = pymysql.connect(
        host="127.0.0.1", port=int(os.environ["PM_ACCESS_TEST_PORT"]),
        user="root", password=os.environ["PM_ACCESS_TEST_PASSWORD"],
        database="pm_access_test", autocommit=False,
    )
    with conn.cursor() as cur:
        cur.execute("SELECT `user_id`, `allowed_pages` FROM `board_access_grants` "
                    "WHERE `user_id` IN ('admin-a', 'admin-b')")
        original_pages = {uid: pages for uid, pages in cur.fetchall()}
        assert set(original_pages) == {"admin-a", "admin-b"}
        cur.execute("UPDATE `board_access_grants` SET `allowed_pages` = '[\"overview\"]' "
                    "WHERE `user_id` = 'admin-a'")
        cur.execute("UPDATE `board_access_grants` SET `allowed_pages` = '[]' "
                    "WHERE `user_id` = 'admin-b'")
        cur.execute("INSERT INTO `board_roster_members` "
                    "(`user_id`, `display_name`, `department_id`, `department_name`, "
                    "`inside_institute`, `snapshot_at`) VALUES (%s, %s, 1, %s, 1, NOW(6))",
                    (user_id, "Browser Person", "Browser Department"))
        cur.execute("SELECT `payload` FROM `board_dataset_rows` "
                    "WHERE `dataset` = 'meta' AND `row_key` = 'meta'")
        original_meta_row = cur.fetchone()
        original_meta = original_meta_row[0] if original_meta_row else None
        meta = {"asOf": "2026-08", "msName": {str(i): "M" + str(i) for i in range(1, 7)},
                "subtypes": {"制剂": [], "原料药": []}, "issueCats": [], "directors": {},
                "yearBudget": 0, "namedBudget": 0, "otherBudget": 0,
                "spendAll": 0, "spendProj": 0, "nonProj": 0}
        cur.execute("INSERT INTO `board_dataset_rows` "
                    "(`dataset`, `row_key`, `row_index`, `payload`) VALUES ('meta', 'meta', 0, %s) "
                    "ON DUPLICATE KEY UPDATE `payload` = VALUES(`payload`), `deleted_at` = NULL",
                    (json.dumps(meta, ensure_ascii=False),))
    conn.commit()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                admin = browser.new_context()
                admin.add_cookies([cookie("admin-a")])
                page = admin.new_page()
                response = page.goto(BASE + "/admin/permissions", wait_until="networkidle")
                assert response.status == 200
                expect(page.locator("h1")).to_have_text("权限管理")
                page.locator("#search").fill(user_id)
                expect(page.locator(".person")).to_have_count(1)
                page.locator(".person").click()
                expect(page.locator("#form")).to_be_visible()
                page.locator("#role").select_option("项目负责人")
                page.locator("#scope").select_option("own")
                page.locator('input[name="page"][value="progress"]').check()
                page.locator("#save").click()
                expect(page.locator("#status")).to_have_text("保存成功，权限已生效。")
                assert page.locator("#account").inner_text().startswith("userId: " + user_id)

                board = admin.new_page()
                board.goto(BASE + "/", wait_until="domcontentloaded")
                expect(board.locator("#admin-permissions-link")).to_be_visible()

                pmo = browser.new_context()
                pmo.add_cookies([cookie("pmo")])
                denied = pmo.new_page()
                assert denied.goto(BASE + "/admin/permissions").status == 403

                zero_page_admin = browser.new_context()
                zero_page_admin.add_cookies([cookie("admin-b")])
                zero_page = zero_page_admin.new_page()
                assert zero_page.goto(BASE + "/", wait_until="networkidle").status == 200
                assert zero_page.url.endswith("/admin/permissions")

                with conn.cursor() as cur:
                    cur.execute("DELETE FROM `board_roster_members` WHERE `user_id` = %s", (user_id,))
                conn.commit()
                page.locator("#search").fill(user_id)
                expect(page.locator(".person .badge")).to_have_text("未在花名册")
                page.locator(".person").click()
                expect(page.locator("#account")).to_contain_text("未在花名册")
                print("Admin 保存、零业务页进入、左栏入口、PMO 拒绝、离册授权查看：5 项通过")
            finally:
                browser.close()
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `board_access_grants` WHERE `user_id` = %s", (user_id,))
            cur.execute("DELETE FROM `board_roster_members` WHERE `user_id` = %s", (user_id,))
            for admin_id, pages in original_pages.items():
                cur.execute("UPDATE `board_access_grants` SET `allowed_pages` = %s "
                            "WHERE `user_id` = %s", (pages, admin_id))
            if original_meta is None:
                cur.execute("DELETE FROM `board_dataset_rows` "
                            "WHERE `dataset` = 'meta' AND `row_key` = 'meta'")
            else:
                cur.execute("UPDATE `board_dataset_rows` SET `payload` = %s "
                            "WHERE `dataset` = 'meta' AND `row_key` = 'meta'", (original_meta,))
        conn.commit()
        conn.close()


if __name__ == "__main__":
    main()
