# -*- coding: utf-8 -*-
"""逐人授权管理；每次写入与审计在同一 MySQL 事务。"""
from __future__ import annotations

import json

from auth.page_access import PAGE_ORDER
from auth.permissions import ALL_PERMISSIONS, ROLE_TO_BOARD_ROLE, grant_from_row
from db import engine


LOCK_NAME = "board_access_grants_write"
VIEW_PERMISSIONS = frozenset(("查看全部项目", "查看本科室项目", "查看本人项目"))


class GrantConflict(RuntimeError):
    pass


class LastAdminError(RuntimeError):
    pass


class GrantInputError(ValueError):
    pass


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _grant_record(row):
    if row is None:
        return None
    grant = grant_from_row(row)
    return {
        "userId": grant.user_id,
        "boardPersonName": grant.display_name,
        "role": grant.role,
        "boardRole": grant.board_role,
        "permissions": sorted(grant.permissions),
        "allowedPages": [page for page in PAGE_ORDER if page in grant.allowed_pages],
        "effectivePages": list(grant.effective_pages),
        "scope": grant.scope,
        "version": row["version"],
        "updatedBy": row["updated_by"],
        "updatedAt": str(row["updated_at"]),
    }


def list_people(query: str = "") -> list[dict]:
    """花名册去重后与授权合并；离职/暂不在册账号仍显示。"""
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `user_id`, `display_name`, `department_name` "
                        "FROM `board_roster_members` ORDER BY `user_id`, `department_id`")
            roster_rows = cur.fetchall()
            cur.execute("SELECT * FROM `board_access_grants`")
            grant_rows = cur.fetchall()
    finally:
        conn.close()
    people = {}
    for row in roster_rows:
        person = people.setdefault(row["user_id"], {
            "userId": row["user_id"], "displayName": row["display_name"],
            "departments": [], "inRoster": True, "grant": None,
        })
        department = row["department_name"]
        if department and department not in person["departments"]:
            person["departments"].append(department)
    for row in grant_rows:
        person = people.setdefault(row["user_id"], {
            "userId": row["user_id"], "displayName": row["board_person_name"],
            "departments": [], "inRoster": False, "grant": None,
        })
        person["grant"] = _grant_record(row)
    needle = query.strip().casefold()
    return [person for person in sorted(people.values(), key=lambda item: (item["displayName"], item["userId"]))
            if not needle or needle in person["displayName"].casefold()
            or needle in person["userId"].casefold()][:100]


def get_person(user_id: str) -> dict | None:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `display_name`, `department_name` FROM `board_roster_members` "
                        "WHERE `user_id` = %s ORDER BY `department_id`", (user_id,))
            roster_rows = cur.fetchall()
            cur.execute("SELECT * FROM `board_access_grants` WHERE `user_id` = %s", (user_id,))
            grant = cur.fetchone()
    finally:
        conn.close()
    if not roster_rows and not grant:
        return None
    return {
        "userId": user_id,
        "displayName": roster_rows[0]["display_name"] if roster_rows else grant["board_person_name"],
        "departments": list(dict.fromkeys(row["department_name"] for row in roster_rows)),
        "inRoster": bool(roster_rows),
        "grant": _grant_record(grant),
    }


def _validate(user_id: str, role: str, permissions: list[str], pages: list[str], name: str):
    if not user_id or len(user_id) > 191:
        raise GrantInputError("企业 userId 无效。")
    if role not in ROLE_TO_BOARD_ROLE:
        raise GrantInputError("角色无效。")
    if not name.strip() or len(name) > 191:
        raise GrantInputError("看板匹配姓名无效。")
    if len(permissions) != len(set(permissions)) or set(permissions) - set(ALL_PERMISSIONS):
        raise GrantInputError("权限代码无效。")
    if len(pages) != len(set(pages)) or set(pages) - set(PAGE_ORDER):
        raise GrantInputError("页面代码无效。")


def _effective_admin_exists(cur) -> bool:
    cur.execute("SELECT `permissions` FROM `board_access_grants` WHERE `role` = 'Admin'")
    for row in cur.fetchall():
        permissions = row["permissions"]
        if isinstance(permissions, str):
            permissions = json.loads(permissions)
        if VIEW_PERMISSIONS.intersection(permissions):
            return True
    return False


def change_grant(
    actor_id: str, target_id: str, expected_version: int, *,
    role: str | None = None, permissions: list[str] | None = None,
    allowed_pages: list[str] | None = None, board_person_name: str | None = None,
    delete: bool = False, actor_name: str = "", ip: str = "",
) -> dict | None:
    """串行检查当前 Admin、版本、最后 Admin，并原子记录前后差异。"""
    if not target_id or len(target_id) > 191 or expected_version < 0:
        raise GrantInputError("目标账号或版本无效。")
    if not delete:
        if role is None or permissions is None or allowed_pages is None or board_person_name is None:
            raise GrantInputError("授权字段不完整。")
        _validate(target_id, role, permissions, allowed_pages, board_person_name)
    conn = engine.get_conn()
    locked = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", (LOCK_NAME,))
            locked = cur.fetchone()["acquired"] == 1
            if not locked:
                raise GrantConflict("授权表正被修改，请稍后重试。")
            cur.execute("SELECT * FROM `board_access_grants` WHERE `user_id` = %s FOR UPDATE", (actor_id,))
            actor_row = cur.fetchone()
            if actor_row is None or actor_row["role"] != "Admin" or grant_from_row(actor_row).scope == "none":
                raise PermissionError("当前人员已无 Admin 权限。")
            cur.execute("SELECT * FROM `board_access_grants` WHERE `user_id` = %s FOR UPDATE", (target_id,))
            before_row = cur.fetchone()
            current_version = int(before_row["version"]) if before_row else 0
            if current_version != expected_version:
                raise GrantConflict("授权已由其他管理员修改，请刷新后重试。")
            if delete:
                if before_row is None:
                    raise GrantConflict("授权已撤销，请刷新后重试。")
                cur.execute("DELETE FROM `board_access_grants` WHERE `user_id` = %s", (target_id,))
                after = None
            else:
                if before_row is None:
                    cur.execute("SELECT 1 FROM `board_roster_members` WHERE `user_id` = %s LIMIT 1",
                                (target_id,))
                    if cur.fetchone() is None:
                        raise GrantInputError("新授权人员不在花名册中。")
                normalized_permissions = sorted(permissions)
                normalized_pages = [page for page in PAGE_ORDER if page in allowed_pages]
                if before_row is None:
                    cur.execute(
                        "INSERT INTO `board_access_grants` "
                        "(`user_id`, `board_person_name`, `role`, `permissions`, `allowed_pages`, `updated_by`) "
                        "VALUES (%s, %s, %s, %s, %s, %s)",
                        (target_id, board_person_name.strip(), role, _json(normalized_permissions),
                         _json(normalized_pages), actor_id),
                    )
                else:
                    cur.execute(
                        "UPDATE `board_access_grants` SET `board_person_name` = %s, `role` = %s, "
                        "`permissions` = %s, `allowed_pages` = %s, `version` = `version` + 1, "
                        "`updated_by` = %s WHERE `user_id` = %s",
                        (board_person_name.strip(), role, _json(normalized_permissions),
                         _json(normalized_pages), actor_id, target_id),
                    )
                cur.execute("SELECT * FROM `board_access_grants` WHERE `user_id` = %s", (target_id,))
                after = _grant_record(cur.fetchone())
            if not _effective_admin_exists(cur):
                raise LastAdminError("必须保留至少一名有项目查看范围的 Admin。")
            before = _grant_record(before_row)
            cur.execute(
                "INSERT INTO `board_action_log` "
                "(`user_id`, `actor_name`, `action`, `detail`, `page`, `ip`) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (actor_id, actor_name[:64], "权限撤销" if delete else "权限保存",
                 _json({"targetUserId": target_id, "before": before, "after": after}),
                 "权限管理", ip[:45] or None),
            )
        conn.commit()
        return after
    except Exception:
        conn.rollback()
        raise
    finally:
        try:
            if locked:
                with conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)", (LOCK_NAME,))
        finally:
            conn.close()
