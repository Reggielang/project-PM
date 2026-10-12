# -*- coding: utf-8 -*-
"""给已完成角色迁移的现库启用 IT部问题类别权限。"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

from db import engine


LOCK_NAME = "board_access_grants_write"
BACKUP_DIR = Path(__file__).resolve().parents[1] / "_work" / "permissions"
IT_CATEGORIES = ["IT", "AI相关"]


def _decode(value):
    return json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _columns(cur):
    cur.execute("SHOW COLUMNS FROM `board_role_policies`")
    return {row["Field"] for row in cur.fetchall()}


def _check(cur, has_categories):
    fields = "`role`, `permissions`, `allowed_pages`, `version`, `updated_by`, `updated_at`"
    if has_categories:
        fields += ", `issue_categories`"
    cur.execute(f"SELECT {fields} FROM `board_role_policies` WHERE `role` = 'IT部'")
    policy = cur.fetchone()
    if policy is None:
        raise RuntimeError("IT部角色策略不存在。")
    cur.execute("SELECT COUNT(*) AS n FROM `board_access_grants` WHERE `role` = 'IT部'")
    members = cur.fetchone()["n"]
    if members != 4:
        raise RuntimeError(f"IT部成员预期 4 人，实际 {members} 人；停止自动迁移。")
    if set(_decode(policy["permissions"])) != {"查看本人项目", "编辑/导出"} or \
            _decode(policy["allowed_pages"]) != ["issues"]:
        raise RuntimeError("IT部现有项目范围、操作或页面策略与已确认方案不符。")
    categories = _decode(policy["issue_categories"]) if has_categories else None
    if categories is not None and set(categories) != set(IT_CATEGORIES):
        raise RuntimeError("IT部已经配置了其他问题类别；停止自动覆盖。")
    return policy, categories, members


def inspect(conn_factory=engine.get_conn):
    conn = conn_factory()
    try:
        with conn.cursor() as cur:
            has_categories = "issue_categories" in _columns(cur)
            policy, categories, members = _check(cur, has_categories)
            return {"state": "active" if categories is not None else "ready",
                    "columnPresent": has_categories, "itMembers": members,
                    "policyVersion": policy["version"], "issueCategories": categories}
    finally:
        conn.close()


def apply(conn_factory=engine.get_conn, backup_dir=BACKUP_DIR):
    conn = conn_factory()
    locked = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", (LOCK_NAME,))
            locked = cur.fetchone()["acquired"] == 1
            if not locked:
                raise RuntimeError("授权表正被修改，请稍后重试。")
            if "issue_categories" not in _columns(cur):
                cur.execute("ALTER TABLE `board_role_policies` ADD COLUMN `issue_categories` JSON NULL")
            policy, categories, members = _check(cur, True)
            if categories is not None:
                return {"state": "active", "itMembers": members,
                        "policyVersion": policy["version"], "issueCategories": categories}
            backup = {key: value.isoformat() if isinstance(value, datetime) else value
                      for key, value in policy.items()}
            content = _json({"rolePolicyBefore": backup, "itMembers": members}).encode("utf-8")
            digest = hashlib.sha256(content).hexdigest()
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup_path = backup_dir / f"it-issue-categories-before-{digest[:12]}.json"
            if backup_path.exists():
                if backup_path.read_bytes() != content:
                    raise RuntimeError("同名备份内容不同，停止迁移。")
            else:
                backup_path.write_bytes(content)
            cur.execute(
                "UPDATE `board_role_policies` SET `issue_categories` = %s, "
                "`version` = `version` + 1, `updated_by` = 'issue-category-migration' "
                "WHERE `role` = 'IT部' AND `version` = %s AND `issue_categories` IS NULL",
                (_json(IT_CATEGORIES), policy["version"]),
            )
            if cur.rowcount != 1:
                raise RuntimeError("IT部策略已变化，停止迁移。")
            cur.execute(
                "INSERT INTO `board_action_log` "
                "(`user_id`, `actor_name`, `action`, `detail`, `page`) "
                "VALUES ('issue-category-migration', 'issue-category-migration', "
                "'角色数据权限迁移', %s, '权限管理')",
                (_json({"role": "IT部", "before": None, "after": IT_CATEGORIES,
                        "itMembers": members, "backupSha256": digest,
                        "backupFile": backup_path.name}),),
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
    return {**inspect(conn_factory), "backup": str(backup_path), "backupSha256": digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true", help="只读预检")
    action.add_argument("--apply", action="store_true", help="备份并启用 IT部类别权限")
    args = parser.parse_args()
    result = apply() if args.apply else inspect()
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
