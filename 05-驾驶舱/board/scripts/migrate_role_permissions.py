# -*- coding: utf-8 -*-
"""把已核对的 54 条逐人授权迁到七个统一角色策略。"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from auth.page_access import PAGE_ORDER
from auth.permissions import ALL_PERMISSIONS, ROLE_TO_BOARD_ROLE, grant_from_row
from db import engine


LOCK_NAME = "board_access_grants_write"
BACKUP_DIR = Path(__file__).resolve().parents[1] / "_work" / "permissions"
IT_EDIT = frozenset(("查看本人项目", "编辑/导出", "导出月度报告"))
IT_READ = frozenset(("查看本人项目",))
IT_POLICY = (frozenset(("查看本人项目", "编辑/导出")), frozenset(("issues",)))
IT_ISSUE_CATEGORIES = frozenset(("IT", "AI相关"))


def _list(value):
    return json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value


def _profile(row):
    return frozenset(_list(row["permissions"])), frozenset(_list(row["allowed_pages"]))


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _normalized(profile):
    permissions, pages = profile
    return ([code for code in ALL_PERMISSIONS if code in permissions],
            [page for page in PAGE_ORDER if page in pages])


def _load_rows(cur):
    cur.execute("SELECT * FROM `board_access_grants` ORDER BY `user_id`")
    return cur.fetchall()


def _plan(rows):
    if len(rows) != 54:
        raise ValueError(f"预期 54 名授权人员，实际 {len(rows)} 名；请重新核对迁移范围。")
    grouped = defaultdict(list)
    for row in rows:
        if row["role"] not in ROLE_TO_BOARD_ROLE or row["role"] == "IT部":
            raise ValueError("存在未知或已迁移角色，请重新核对。")
        grouped[row["role"]].append(row)
    expected_counts = {"Admin": 2, "董事长": 1, "所长": 7,
                       "PMO": 3, "科室主任": 8, "项目负责人": 33}
    if {role: len(grouped[role]) for role in expected_counts} != expected_counts:
        raise ValueError("角色人数与已确认的 54 人快照不同，请重新核对。")
    policies = {}
    it_users = []
    for role, members in grouped.items():
        profiles = Counter(_profile(row) for row in members)
        if role != "项目负责人":
            if len(profiles) != 1:
                raise ValueError(f"{role} 存在逐人策略差异，请重新核对。")
            policies[role] = next(iter(profiles))
            continue
        full = [(profile, count) for profile, count in profiles.items() if profile[1] != frozenset(("issues",))]
        if len(full) != 1 or full[0][1] != 29 or profiles.get((IT_EDIT, frozenset(("issues",)))) != 3 or profiles.get((IT_READ, frozenset(("issues",)))) != 1:
            raise ValueError("项目负责人策略不再是 29+3+1，停止迁移。")
        policies[role] = full[0][0]
        it_users = [row["user_id"] for row in members if _profile(row)[1] == frozenset(("issues",))]
    if len(policies) != 6 or len(it_users) != 4:
        raise ValueError("角色或 IT部候选人数不符。")
    policies["IT部"] = IT_POLICY
    return policies, it_users


def inspect(conn_factory=engine.get_conn):
    conn = conn_factory()
    try:
        with conn.cursor() as cur:
            rows = _load_rows(cur)
            cur.execute("SELECT COUNT(*) AS n FROM information_schema.tables "
                        "WHERE table_schema = DATABASE() AND table_name = 'board_role_policies'")
            has_table = cur.fetchone()["n"] == 1
            policies = []
            if has_table:
                cur.execute("SELECT `role`, `permissions`, `allowed_pages` FROM `board_role_policies`")
                policies = cur.fetchall()
    finally:
        conn.close()
    if policies:
        roles = Counter(row["role"] for row in rows)
        if len(rows) != 54 or len(policies) != 7 or roles["IT部"] != 4:
            raise ValueError("角色策略表已有数据且状态不符，停止迁移。")
        return {"state": "already_migrated", "users": len(rows), "roles": len(policies),
                "itMembers": roles["IT部"]}
    policies, it_users = _plan(rows)
    return {"state": "ready", "users": len(rows), "roles": len(policies),
            "itMembers": len(it_users), "unchangedMembers": len(rows) - len(it_users)}


def apply(conn_factory=engine.get_conn, backup_dir=BACKUP_DIR):
    if inspect(conn_factory)["state"] == "already_migrated":
        return inspect(conn_factory)
    engine.ensure_schema()
    conn = conn_factory()
    locked = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", (LOCK_NAME,))
            locked = cur.fetchone()["acquired"] == 1
            if not locked:
                raise RuntimeError("授权表正被修改，请稍后重试。")
            rows = _load_rows(cur)
            policies, it_users = _plan(rows)
            cur.execute("SELECT COUNT(*) AS n FROM `board_role_policies`")
            if cur.fetchone()["n"]:
                raise RuntimeError("角色策略已有数据，停止重复迁移。")
            backup = [{key: value.isoformat() if isinstance(value, datetime) else value
                       for key, value in row.items()} for row in rows]
            content = _json({"formatVersion": 1, "rows": backup}).encode("utf-8")
            digest = hashlib.sha256(content).hexdigest()
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup_path = backup_dir / f"role-permissions-before-{digest[:12]}.json"
            if backup_path.exists():
                if backup_path.read_bytes() != content:
                    raise RuntimeError("同名备份内容不同，停止迁移。")
            else:
                backup_path.write_bytes(content)
            for role, profile in policies.items():
                permissions, pages = _normalized(profile)
                cur.execute(
                    "INSERT INTO `board_role_policies` "
                    "(`role`, `permissions`, `allowed_pages`, `issue_categories`, `updated_by`) "
                    "VALUES (%s, %s, %s, %s, 'role-migration')",
                    (role, _json(permissions), _json(pages),
                     _json(["IT", "AI相关"]) if role == "IT部" else None),
                )
            cur.execute(
                "UPDATE `board_access_grants` SET `role` = 'IT部' "
                "WHERE `user_id` IN (%s, %s, %s, %s)", tuple(it_users),
            )
            for role, profile in policies.items():
                permissions, pages = _normalized(profile)
                cur.execute(
                    "UPDATE `board_access_grants` SET `permissions` = %s, `allowed_pages` = %s "
                    "WHERE `role` = %s",
                    (_json(permissions), _json(pages), role),
                )
            cur.execute(
                "SELECT g.`user_id`, g.`board_person_name`, g.`role`, "
                "p.`permissions`, p.`allowed_pages`, p.`issue_categories` "
                "FROM `board_access_grants` g "
                "JOIN `board_role_policies` p ON p.`role` = g.`role`"
            )
            after = {row["user_id"]: grant_from_row(row) for row in cur.fetchall()}
            if len(after) != len(rows):
                raise RuntimeError("迁移后成员数不一致。")
            changed = 0
            for row in rows:
                before = grant_from_row(row)
                actual = after[row["user_id"]]
                expected_role = "IT部" if row["user_id"] in it_users else before.role
                expected_profile = IT_POLICY if row["user_id"] in it_users else _profile(row)
                if (actual.role != expected_role or actual.display_name != before.display_name or
                        (actual.permissions, actual.allowed_pages) != expected_profile or
                        actual.issue_categories != (IT_ISSUE_CATEGORIES if row["user_id"] in it_users else None)):
                    raise RuntimeError("迁移后有效权限与计划不一致。")
                changed += actual != before
            if changed != 4:
                raise RuntimeError("预期恰好 4 人有效授权变化。")
            cur.execute(
                "INSERT INTO `board_action_log` "
                "(`user_id`, `actor_name`, `action`, `detail`, `page`) "
                "VALUES ('role-migration', 'role-migration', '角色权限迁移', %s, '权限管理')",
                (_json({"users": len(rows), "itMembers": len(it_users),
                        "unchangedMembers": len(rows) - changed,
                        "backupSha256": digest, "backupFile": backup_path.name}),),
            )
        conn.commit()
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
    return {**inspect(conn_factory), "unchangedMembers": len(rows) - changed,
            "changedMembers": changed, "backup": str(backup_path), "backupSha256": digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true", help="只读预检")
    action.add_argument("--apply", action="store_true", help="备份并迁移")
    args = parser.parse_args()
    result = apply() if args.apply else inspect()
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
