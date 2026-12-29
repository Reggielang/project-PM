# -*- coding: utf-8 -*-
"""角色策略与成员归属管理；每次写入与审计在同一 MySQL 事务。"""
from __future__ import annotations

import json

from auth.page_access import ENGINEERING_ROLES, IT_ROLES, MANAGEMENT_PAGES, PAGE_ORDER, RELATED_PAGES
from auth.permissions import ALL_PERMISSIONS, ROLE_TO_BOARD_ROLE, capacity_allowed, grant_from_row
from data.datasets import ENUM_RULES
from db import engine


LOCK_NAME = "board_access_grants_write"
VIEW_PERMISSIONS = frozenset(("查看全部项目", "查看本科室项目", "查看本人项目"))
MEMBER_SELECT = (
    "SELECT g.`user_id`, g.`board_person_name`, g.`role`, g.`version`, "
    "g.`updated_by`, g.`updated_at`, p.`permissions`, p.`allowed_pages`, "
    "p.`issue_categories` "
    "FROM `board_access_grants` g LEFT JOIN `board_role_policies` p "
    "ON p.`role` = g.`role`"
)


class GrantConflict(RuntimeError):
    pass


class LastAdminError(RuntimeError):
    pass


class GrantInputError(ValueError):
    pass


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _list(value):
    return json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value


def _grant_record(row):
    if row is None:
        return None
    if row["permissions"] is None or row["allowed_pages"] is None:
        return {
            "userId": row["user_id"], "boardPersonName": row["board_person_name"],
            "role": row["role"], "boardRole": ROLE_TO_BOARD_ROLE.get(row["role"]),
            "permissions": [], "allowedPages": [], "effectivePages": [],
            "issueCategories": None,
            "scope": "none", "version": row["version"], "validPolicy": False,
        }
    grant = grant_from_row(row)
    return {
        "userId": grant.user_id,
        "boardPersonName": grant.display_name,
        "role": grant.role,
        "boardRole": grant.board_role,
        "permissions": sorted(grant.permissions),
        "allowedPages": [page for page in PAGE_ORDER if page in grant.allowed_pages],
        "issueCategories": (None if grant.issue_categories is None else
                            sorted(grant.issue_categories)),
        "effectivePages": list(grant.effective_pages),
        "scope": grant.scope,
        "version": row["version"],
        "validPolicy": True,
        "updatedBy": row["updated_by"],
        "updatedAt": str(row["updated_at"]),
    }


def _policy_record(row, member_count=0):
    if row is None:
        return None
    return {
        "role": row["role"], "boardRole": ROLE_TO_BOARD_ROLE[row["role"]],
        "permissions": _list(row["permissions"]),
        "allowedPages": [page for page in PAGE_ORDER if page in _list(row["allowed_pages"])],
        "issueCategories": _list(row["issue_categories"]),
        "version": row["version"], "memberCount": member_count,
        "updatedBy": row["updated_by"], "updatedAt": str(row["updated_at"]),
    }


def list_roles() -> list[dict]:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_role_policies`")
            policies = {row["role"]: row for row in cur.fetchall()}
            cur.execute("SELECT `role`, COUNT(*) AS n FROM `board_access_grants` GROUP BY `role`")
            counts = {row["role"]: row["n"] for row in cur.fetchall()}
    finally:
        conn.close()
    return [_policy_record(policies[role], counts.get(role, 0)) if role in policies else {
        "role": role, "boardRole": ROLE_TO_BOARD_ROLE[role],
        "memberCount": counts.get(role, 0), "missingPolicy": True,
    } for role in ROLE_TO_BOARD_ROLE]


def list_members(role: str) -> list[dict]:
    if role not in ROLE_TO_BOARD_ROLE:
        raise GrantInputError("角色无效。")
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(MEMBER_SELECT + " WHERE g.`role` = %s ORDER BY g.`board_person_name`, g.`user_id`", (role,))
            rows = cur.fetchall()
            cur.execute("SELECT `user_id`, `display_name`, `department_name` "
                        "FROM `board_roster_members` ORDER BY `user_id`, `department_id`")
            roster = cur.fetchall()
    finally:
        conn.close()
    people = {}
    for row in roster:
        person = people.setdefault(row["user_id"], {
            "displayName": row["display_name"], "departments": [],
        })
        if row["department_name"] not in person["departments"]:
            person["departments"].append(row["department_name"])
    return [{
        "userId": row["user_id"],
        "displayName": people[row["user_id"]]["displayName"] if row["user_id"] in people else row["board_person_name"],
        "boardPersonName": row["board_person_name"],
        "departments": people[row["user_id"]]["departments"] if row["user_id"] in people else [],
        "inRoster": row["user_id"] in people,
        "version": row["version"],
    } for row in rows]


def list_people(query: str = "") -> list[dict]:
    """花名册去重后与授权合并；离职/暂不在册账号仍显示。"""
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `user_id`, `display_name`, `department_name` "
                        "FROM `board_roster_members` ORDER BY `user_id`, `department_id`")
            roster_rows = cur.fetchall()
            cur.execute(MEMBER_SELECT)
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
            cur.execute(MEMBER_SELECT + " WHERE g.`user_id` = %s", (user_id,))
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


def _validate(user_id: str, role: str, name: str):
    if not user_id or len(user_id) > 191:
        raise GrantInputError("企业 userId 无效。")
    if role not in ROLE_TO_BOARD_ROLE:
        raise GrantInputError("角色无效。")
    if not name.strip() or len(name) > 191:
        raise GrantInputError("看板匹配姓名无效。")


def _validate_policy(role: str, permissions: list[str], pages: list[str],
                     issue_categories: list[str] | None):
    if role not in ROLE_TO_BOARD_ROLE:
        raise GrantInputError("角色无效。")
    if len(permissions) != len(set(permissions)) or set(permissions) - set(ALL_PERMISSIONS):
        raise GrantInputError("权限代码无效。")
    if len(pages) != len(set(pages)) or set(pages) - set(PAGE_ORDER):
        raise GrantInputError("页面代码无效。")
    if role == "科室副主任" and set(permissions).intersection(VIEW_PERMISSIONS) - {"查看本科室项目"}:
        raise GrantInputError("科室副主任仅可查看本科室项目。")
    if role in {"IT部", "工程部"} and {"budget", "capacity"}.intersection(pages):
        raise GrantInputError("专属角色不能授权预算或承接预测。")
    if role == "PMO" and (set(pages) - RELATED_PAGES or set(permissions) - VIEW_PERMISSIONS):
        raise GrantInputError("关联业务负责人仅可查看项目总览、项目进度、问题闭环、风险预警。")
    if role == "项目管理" and (set(pages) - MANAGEMENT_PAGES or set(permissions) - VIEW_PERMISSIONS - {"编辑/导出"}):
        raise GrantInputError("项目管理仅可授予业务页面及编辑/导出权限。")
    if "capacity" in pages and not capacity_allowed(role, pages, permissions):
        raise GrantInputError("承接预测须符合角色项目范围，项目管理以外的角色还需人员效率。")
    if role == "董事长" and {"engineering", "it"}.intersection(pages) and "查看全部项目" not in permissions:
        raise GrantInputError("董事长需具备全项目查看范围才能查看工程部和IT工程。")
    if "engineering" in pages and role not in ENGINEERING_ROLES:
        raise GrantInputError("工程部页面仅供工程部、董事长和管理员使用。")
    if "it" in pages and role not in IT_ROLES:
        raise GrantInputError("IT工程页面仅供IT部、董事长和管理员使用。")
    if issue_categories is not None and (len(issue_categories) != len(set(issue_categories)) or
                                         set(issue_categories) - set(ENUM_RULES["issues.cat"]["values"])):
        raise GrantInputError("问题类别无效。")


def _effective_admin_exists(cur) -> bool:
    cur.execute("SELECT `permissions` FROM `board_role_policies` WHERE `role` = 'Admin'")
    policy = cur.fetchone()
    if not policy or not VIEW_PERMISSIONS.intersection(_list(policy["permissions"])):
        return False
    cur.execute("SELECT 1 FROM `board_access_grants` WHERE `role` = 'Admin' LIMIT 1")
    return cur.fetchone() is not None


def _check_actor(cur, actor_id: str):
    cur.execute(
        "SELECT g.`role`, p.`permissions` FROM `board_access_grants` g "
        "JOIN `board_role_policies` p ON p.`role` = g.`role` "
        "WHERE g.`user_id` = %s FOR UPDATE", (actor_id,),
    )
    actor = cur.fetchone()
    if not actor or actor["role"] != "Admin" or not VIEW_PERMISSIONS.intersection(_list(actor["permissions"])):
        raise PermissionError("当前人员已无 Admin 权限。")


def change_grant(
    actor_id: str, target_id: str, expected_version: int, *,
    role: str | None = None, board_person_name: str | None = None,
    delete: bool = False, actor_name: str = "", ip: str = "",
) -> dict | None:
    """成员加入、转移或撤权；旧逐人权限列仅作核对副本。"""
    if not target_id or len(target_id) > 191 or expected_version < 0:
        raise GrantInputError("目标账号或版本无效。")
    if not delete:
        if role is None or board_person_name is None:
            raise GrantInputError("授权字段不完整。")
        _validate(target_id, role, board_person_name)
    conn = engine.get_conn()
    locked = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", (LOCK_NAME,))
            locked = cur.fetchone()["acquired"] == 1
            if not locked:
                raise GrantConflict("授权表正被修改，请稍后重试。")
            _check_actor(cur, actor_id)
            cur.execute(MEMBER_SELECT + " WHERE g.`user_id` = %s FOR UPDATE", (target_id,))
            before_row = cur.fetchone()
            current_version = int(before_row["version"]) if before_row else 0
            if current_version != expected_version:
                raise GrantConflict("授权已由其他管理员修改，请刷新后重试。")
            if not delete and role == "所长":
                # 与成员更新共用同一把授权锁，避免两个管理员同时任命。
                cur.execute("SELECT user_id FROM board_access_grants WHERE role='所长' "
                            "AND user_id<>%s LIMIT 1 FOR UPDATE", (target_id,))
                if cur.fetchone():
                    raise GrantConflict("所长仅限一人。请先将现任所长转至其他角色。")
            if delete:
                if before_row is None:
                    raise GrantConflict("授权已撤销，请刷新后重试。")
                cur.execute("DELETE FROM `board_access_grants` WHERE `user_id` = %s", (target_id,))
                after = None
            else:
                cur.execute("SELECT * FROM `board_role_policies` WHERE `role` = %s", (role,))
                policy = cur.fetchone()
                if policy is None:
                    raise GrantInputError("角色策略不存在。")
                if before_row is None:
                    cur.execute("SELECT 1 FROM `board_roster_members` WHERE `user_id` = %s LIMIT 1",
                                (target_id,))
                    if cur.fetchone() is None:
                        raise GrantInputError("新授权人员不在花名册中。")
                normalized_permissions = _list(policy["permissions"])
                normalized_pages = _list(policy["allowed_pages"])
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
                cur.execute(MEMBER_SELECT + " WHERE g.`user_id` = %s", (target_id,))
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


def change_role_policy(
    actor_id: str, role: str, expected_version: int, *,
    permissions: list[str], allowed_pages: list[str], issue_categories: list[str] | None = None,
    actor_name: str = "", ip: str = "",
) -> dict:
    """保存一份角色策略，立即覆盖该角色全部成员的有效授权。"""
    if expected_version < 1:
        raise GrantInputError("角色策略版本无效。")
    _validate_policy(role, permissions, allowed_pages, issue_categories)
    conn = engine.get_conn()
    locked = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", (LOCK_NAME,))
            locked = cur.fetchone()["acquired"] == 1
            if not locked:
                raise GrantConflict("授权表正被修改，请稍后重试。")
            _check_actor(cur, actor_id)
            cur.execute("SELECT * FROM `board_role_policies` WHERE `role` = %s FOR UPDATE", (role,))
            before_row = cur.fetchone()
            if before_row is None:
                raise GrantInputError("角色策略不存在。")
            if int(before_row["version"]) != expected_version:
                raise GrantConflict("角色权限已由其他管理员修改，请刷新后重试。")
            before = _policy_record(before_row)
            normalized_permissions = [code for code in ALL_PERMISSIONS if code in permissions]
            normalized_pages = [page for page in PAGE_ORDER if page in allowed_pages]
            normalized_categories = (None if issue_categories is None else
                                     [cat for cat in ENUM_RULES["issues.cat"]["values"]
                                      if cat in issue_categories])
            cur.execute(
                "UPDATE `board_role_policies` SET `permissions` = %s, `allowed_pages` = %s, "
                "`issue_categories` = %s, `version` = `version` + 1, "
                "`updated_by` = %s WHERE `role` = %s",
                (_json(normalized_permissions), _json(normalized_pages),
                 None if normalized_categories is None else _json(normalized_categories), actor_id, role),
            )
            cur.execute(
                "UPDATE `board_access_grants` SET `permissions` = %s, `allowed_pages` = %s "
                "WHERE `role` = %s",
                (_json(normalized_permissions), _json(normalized_pages), role),
            )
            if not _effective_admin_exists(cur):
                raise LastAdminError("必须保留至少一名有项目查看范围的 Admin。")
            cur.execute("SELECT * FROM `board_role_policies` WHERE `role` = %s", (role,))
            after = _policy_record(cur.fetchone())
            cur.execute(
                "INSERT INTO `board_action_log` "
                "(`user_id`, `actor_name`, `action`, `detail`, `page`, `ip`) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (actor_id, actor_name[:64], "角色权限保存",
                 _json({"role": role, "before": before, "after": after}),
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
