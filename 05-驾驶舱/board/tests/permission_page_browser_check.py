# -*- coding: utf-8 -*-
"""在隔离 MySQL 的本地服务上验收角色管理页和 IT部左栏。"""
import json
import os

import pymysql
from playwright.sync_api import sync_playwright, expect

from auth.permissions import ROLE_TO_BOARD_ROLE
from auth.session import Principal, SESSION_COOKIE_NAME, encode_session


BASE = os.environ.get("PM_ACCESS_TEST_URL", "http://127.0.0.1:18765")


def cookie(user_id):
    return {
        "name": SESSION_COOKIE_NAME,
        "value": encode_session(Principal(user_id, user_id), secret="test-secret", max_age=3600),
        "url": BASE,
    }


def seed():
    conn = pymysql.connect(
        host="127.0.0.1", port=int(os.environ["PM_ACCESS_TEST_PORT"]),
        user="root", password=os.environ["PM_ACCESS_TEST_PASSWORD"],
        database="pm_access_test", charset="utf8mb4", autocommit=False,
    )
    with conn.cursor() as cur:
        cur.execute("DELETE FROM `board_access_grants`")
        cur.execute("DELETE FROM `board_role_policies`")
        cur.execute("DELETE FROM `board_roster_members`")
        for role in ROLE_TO_BOARD_ROLE:
            if role == "Admin":
                permissions, pages = ["查看全部项目"], ["overview", "log"]
            elif role == "IT部":
                permissions, pages = ["查看本人项目", "编辑/导出"], ["issues"]
            else:
                permissions, pages = ["查看本人项目"], ["overview"]
            cur.execute(
                "INSERT INTO `board_role_policies` "
                "(`role`, `permissions`, `allowed_pages`, `issue_categories`) "
                "VALUES (%s, %s, %s, %s)",
                (role, json.dumps(permissions, ensure_ascii=False), json.dumps(pages),
                 json.dumps(["IT", "AI相关"], ensure_ascii=False) if role == "IT部" else None),
            )
        for user_id, name, role in (("admin-a", "管理员甲", "Admin"),
                                    ("pmo", "项目管理员", "PMO"),
                                    ("it-a", "IT甲", "IT部"),
                                    ("owner-a", "项目甲", "项目负责人")):
            cur.execute(
                "INSERT INTO `board_roster_members` "
                "(`user_id`, `display_name`, `department_id`, `department_name`, "
                "`inside_institute`, `snapshot_at`) VALUES (%s, %s, 1, '研究所', 1, NOW(6))",
                (user_id, name),
            )
            cur.execute("SELECT `permissions`, `allowed_pages` FROM `board_role_policies` WHERE `role` = %s", (role,))
            permissions, pages = cur.fetchone()
            cur.execute(
                "INSERT INTO `board_access_grants` "
                "(`user_id`, `board_person_name`, `role`, `permissions`, `allowed_pages`) "
                "VALUES (%s, %s, %s, %s, %s)",
                (user_id, name, role, permissions, pages),
            )
        cur.execute(
            "INSERT INTO `board_roster_members` "
            "(`user_id`, `display_name`, `department_id`, `department_name`, "
            "`inside_institute`, `snapshot_at`) VALUES ('new-colleague', '新同事', 1, '研究所', 1, NOW(6))"
        )
        meta = {"asOf": "2026-08", "msName": {str(i): "M" + str(i) for i in range(1, 7)},
                "subtypes": {"制剂": [], "原料药": []}, "issueCats": [], "directors": {},
                "yearBudget": 0, "namedBudget": 0, "otherBudget": 0,
                "spendAll": 0, "spendProj": 0, "nonProj": 0}
        cur.execute(
            "INSERT INTO `board_dataset_rows` "
            "(`dataset`, `row_key`, `row_index`, `payload`) VALUES ('meta', 'meta', 0, %s) "
            "ON DUPLICATE KEY UPDATE `payload` = VALUES(`payload`), `deleted_at` = NULL",
            (json.dumps(meta, ensure_ascii=False),),
        )
        for dataset, key, payload in (
            ("projects", "browser-other-project", {"code": "browser-P2", "owner": "其他人"}),
            ("issues", "browser-it", {"code": "browser-P2", "cat": "IT", "desc": "browser-cross-project-it"}),
            ("issues", "browser-hidden", {"code": "browser-P2", "cat": "质量管理", "desc": "browser-hidden-category"}),
        ):
            cur.execute(
                "INSERT INTO `board_dataset_rows` "
                "(`dataset`, `row_key`, `row_index`, `payload`) VALUES (%s, %s, 0, %s) "
                "ON DUPLICATE KEY UPDATE `payload` = VALUES(`payload`), `deleted_at` = NULL",
                (dataset, key, json.dumps(payload, ensure_ascii=False)),
            )
    conn.commit()
    conn.close()


def main():
    if not os.environ.get("PM_ACCESS_TEST_PORT"):
        raise RuntimeError("只允许在 PM_ACCESS_TEST_PORT 指定的隔离 MySQL 上执行")
    seed()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        try:
            admin = browser.new_context()
            admin.add_cookies([cookie("admin-a")])
            page = admin.new_page()
            response = page.goto(BASE + "/admin/permissions", wait_until="networkidle")
            assert response.status == 200
            expect(page.locator("h1")).to_have_text("角色权限管理")
            expect(page.locator("#roles .role")).to_have_count(7)
            page.get_by_role("button", name="IT部 1 人").click()
            expect(page.locator("#role-title")).to_have_text("IT部")
            expect(page.locator("#scope")).to_have_value("own")
            expect(page.locator("#issue-scope-note")).to_be_visible()
            expect(page.locator('input[name="page"][value="issues"]')).to_be_checked()
            expect(page.locator('input[name="operation"][value="编辑/导出"]')).to_be_checked()
            expect(page.locator("#all-issue-categories")).not_to_be_checked()
            expect(page.locator('input[name="issue-category"][value="IT"]')).to_be_checked()
            expect(page.locator('input[name="issue-category"][value="AI相关"]')).to_be_checked()
            expect(page.locator("#members .person")).to_have_count(1)

            page.locator("#search").fill("新同事")
            expect(page.locator("#search-results .person")).to_have_count(1)
            page.locator("#search-results .person").click()
            expect(page.locator("#member-role")).to_have_value("IT部")
            page.locator("#save-member").click()
            expect(page.locator("#members .person")).to_have_count(2)
            expect(page.locator("#status")).to_contain_text("成员已保存")

            page.locator("#search").fill("项目甲")
            expect(page.locator("#search-results .person")).to_have_count(1)
            page.locator("#search-results .person").click()
            expect(page.locator("#member-role")).to_have_value("项目负责人")
            page.locator("#member-role").select_option("IT部")
            page.locator("#save-member").click()
            expect(page.locator("#members .person")).to_have_count(3)
            expect(page.locator("#status")).to_contain_text("当前角色：IT部")

            page.locator('input[name="operation"][value="编辑/导出"]').uncheck()
            page.locator('input[name="issue-category"][value="AI相关"]').uncheck()
            page.locator("#save-role").click()
            dialog = page.locator("#save-role-dialog")
            expect(dialog).to_be_visible()
            expect(dialog).to_contain_text("角色权限已保存")
            expect(dialog).to_contain_text("3 名成员已生效")
            expect(page.locator("#status")).to_have_text("")
            dialog.get_by_role("button", name="知道了").click()
            expect(dialog).not_to_be_visible()
            expect(page.locator('input[name="issue-category"][value="IT"]')).to_be_checked()
            expect(page.locator('input[name="issue-category"][value="AI相关"]')).not_to_be_checked()
            it = browser.new_context()
            it.add_cookies([cookie("it-a")])
            board = it.new_page()
            board.add_init_script("localStorage.setItem('pmc_state_v4', JSON.stringify({page:'issues', role:'项目负责人', f:{cat:'质量管理'}}))")
            board_response = board.goto(BASE + "/", wait_until="networkidle")
            assert board_response.status == 200
            expect(board.locator("#nav .nv")).to_have_count(1)
            expect(board.locator("#nav .nv")).to_have_attribute("data-k", "issues")
            expect(board.locator("#selRole")).to_have_text("IT部")
            expect(board.get_by_text("browser-cross-project-it")).to_have_count(1)
            expect(board.get_by_text("browser-hidden-category")).to_have_count(0)
            bootstrap = it.request.get(BASE + "/api/bootstrap").json()
            assert bootstrap["allowedPages"] == ["issues"]
            assert bootstrap["issueAllProjects"] is True
            assert bootstrap["flags"]["edit"] is False
            assert it.request.get(BASE + "/api/km/meta").status == 403
            assert it.request.get(BASE + "/api/admin/roles").status == 403
            pmo = browser.new_context()
            pmo.add_cookies([cookie("pmo")])
            assert pmo.request.get(BASE + "/admin/permissions").status == 403
            print("角色列表、成员搜索加入及转移、角色权限保存、IT部跨项目问题可见、类别与数据拒绝、非 Admin 拒绝：8 项通过")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
