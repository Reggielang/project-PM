# -*- coding: utf-8 -*-
"""增补IT工程页面权限，默认只预演，不修改人员归属或问题类别。"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from auth.page_access import PAGE_ORDER
from auth.permissions import ALL_PERMISSIONS, PERM_EDIT_EXPORT
from db import access, engine


BACKUP_DIR = Path(__file__).resolve().parents[1] / "_work" / "permissions"


def _read(cur):
    cur.execute("SELECT * FROM `board_role_policies` WHERE `role` = 'IT部'")
    row = cur.fetchone()
    if row is None:
        raise RuntimeError("IT部角色策略不存在，请先配置角色策略。")
    return row


def plan(row):
    decode = lambda v: json.loads(v) if isinstance(v, str) else v
    permissions = decode(row["permissions"])
    pages = decode(row["allowed_pages"])
    after_permissions = [p for p in ALL_PERMISSIONS if p in permissions or p == PERM_EDIT_EXPORT]
    after_pages = [p for p in PAGE_ORDER if p in pages or p in {"it", "data"}]
    return {"state": "ready" if set(permissions) != set(after_permissions) or set(pages) != set(after_pages)
            else "active", "policyVersion": row["version"],
            "before": {"permissions": permissions, "allowedPages": pages},
            "after": {"permissions": after_permissions, "allowedPages": after_pages}}


def inspect(conn_factory=None):
    conn = (conn_factory or engine.get_conn)()
    try:
        with conn.cursor() as cur:
            return plan(_read(cur))
    finally:
        conn.close()


def apply(expected_version: int, conn_factory=None, backup_dir=BACKUP_DIR):
    conn = (conn_factory or engine.get_conn)()
    locked = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", (access.LOCK_NAME,))
            locked = cur.fetchone()["acquired"] == 1
            if not locked:
                raise RuntimeError("角色策略正在修改，请稍后重试。")
            row = _read(cur)
            if row["version"] != expected_version:
                raise access.GrantConflict("IT部策略已变化，请重新预演。")
            result = plan(row)
            if result["state"] == "active":
                return result
            content = json.dumps(row, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
            digest = hashlib.sha256(content).hexdigest()
            backup_dir = Path(backup_dir)
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup = backup_dir / f"it-engineering-before-{digest[:16]}.json"
            backup.write_bytes(content)
            after = result["after"]
            permissions = json.dumps(after["permissions"], ensure_ascii=False)
            pages = json.dumps(after["allowedPages"], ensure_ascii=False)
            cur.execute(
                "UPDATE `board_role_policies` SET `permissions` = %s, `allowed_pages` = %s, "
                "`version` = `version` + 1, `updated_by` = 'it-engineering-activation' "
                "WHERE `role` = 'IT部' AND `version` = %s", (permissions, pages, expected_version))
            if cur.rowcount != 1:
                raise access.GrantConflict("IT部策略已变化，请重新预演。")
            cur.execute("UPDATE `board_access_grants` SET `permissions` = %s, `allowed_pages` = %s "
                        "WHERE `role` = 'IT部'", (permissions, pages))
            cur.execute(
                "INSERT INTO `board_action_log` (`user_id`, `actor_name`, `action`, `detail`, `page`) "
                "VALUES ('it-engineering-activation', 'IT工程启用', '角色权限增补', %s, '权限管理')",
                (json.dumps({**result, "backupSha256": digest}, ensure_ascii=False),))
        conn.commit()
        return {**result, "state": "active", "backup": str(backup)}
    except Exception:
        conn.rollback()
        raise
    finally:
        try:
            if locked:
                with conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)", (access.LOCK_NAME,))
        finally:
            conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    result = inspect()
    if args.apply:
        result = apply(result["policyVersion"])
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
