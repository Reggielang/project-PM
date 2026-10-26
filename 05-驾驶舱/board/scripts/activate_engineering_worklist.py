# -*- coding: utf-8 -*-
"""工程部权限首次启用：默认预演，不修改成员，重复执行不恢复人工撤权。"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from auth.page_access import PAGE_ORDER
from auth.permissions import ALL_PERMISSIONS, PERM_EDIT_EXPORT, PERM_VIEW_OWN
from db import access, engine


BACKUP_DIR = Path(__file__).resolve().parents[1] / "_work" / "permissions"
ACTOR = "engineering-worklist-activation"
ACTION = "工程部能力启用"
ROLES = ("工程部", "Admin")


def _decode(value):
    return json.loads(value) if isinstance(value, str) else value


def plan(row: dict | None, active: bool = False) -> dict:
    before = {"permissions": _decode(row["permissions"]),
              "allowedPages": _decode(row["allowed_pages"])} if row else None
    permissions = before["permissions"] if before else [PERM_VIEW_OWN]
    pages = before["allowedPages"] if before else []
    after = before if active else {
        "permissions": [p for p in ALL_PERMISSIONS if p in permissions or p == PERM_EDIT_EXPORT],
        "allowedPages": [p for p in PAGE_ORDER if p in pages or p in {"engineering", "data"}],
    }
    return {"state": "active" if active or before == after else "ready",
            "policyVersion": row["version"] if row else None, "before": before, "after": after}


def _inspect(cur):
    cur.execute("SELECT 1 AS n FROM `board_action_log` WHERE `user_id`=%s AND `action`=%s LIMIT 1", (ACTOR,ACTION))
    active = cur.fetchone() is not None
    cur.execute("SELECT * FROM `board_role_policies` WHERE `role` IN ('工程部','Admin')")
    rows = {r["role"]: r for r in cur.fetchall()}
    if "Admin" not in rows:
        raise RuntimeError("Admin角色策略不存在，请先配置角色策略。")
    return rows, {"state": "active" if active else "ready", "activationRecorded": active,
                  "policies": {role: plan(rows.get(role),active) for role in ROLES}}


def inspect(conn_factory=None):
    conn = (conn_factory or engine.get_conn)()
    try:
        with conn.cursor() as cur:
            return _inspect(cur)[1]
    finally:
        conn.close()


def apply(expected_versions: dict, conn_factory=None, backup_dir=BACKUP_DIR):
    conn = (conn_factory or engine.get_conn)()
    locked = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s,10) AS acquired", (access.LOCK_NAME,))
            locked = cur.fetchone()["acquired"] == 1
            if not locked:
                raise RuntimeError("角色策略正在修改，请稍后重试。")
            rows, result = _inspect(cur)
            if result["activationRecorded"]:
                return result
            for role, policy in result["policies"].items():
                if policy["policyVersion"] != expected_versions.get(role):
                    raise access.GrantConflict(f"{role}策略已变化，请重新预演。")
            content = json.dumps(rows,ensure_ascii=False,sort_keys=True,default=str).encode("utf-8")
            digest = hashlib.sha256(content).hexdigest()
            backup_dir = Path(backup_dir)
            backup_dir.mkdir(parents=True,exist_ok=True)
            backup = backup_dir / f"engineering-worklist-before-{digest[:16]}.json"
            backup.write_bytes(content)
            for role, policy in result["policies"].items():
                after = policy["after"]
                permissions = json.dumps(after["permissions"],ensure_ascii=False)
                pages = json.dumps(after["allowedPages"],ensure_ascii=False)
                if role not in rows:
                    cur.execute("INSERT INTO `board_role_policies` "
                                "(`role`,`permissions`,`allowed_pages`,`issue_categories`,`updated_by`) VALUES (%s,%s,%s,'[]',%s)",
                                (role,permissions,pages,ACTOR))
                elif policy["before"] != after:
                    cur.execute("UPDATE `board_role_policies` SET `permissions`=%s,`allowed_pages`=%s,"
                                "`version`=`version`+1,`updated_by`=%s WHERE `role`=%s AND `version`=%s",
                                (permissions,pages,ACTOR,role,expected_versions[role]))
                    if cur.rowcount != 1:
                        raise access.GrantConflict(f"{role}策略已变化，请重新预演。")
            cur.execute("INSERT INTO `board_action_log` (`user_id`,`actor_name`,`action`,`detail`,`page`) VALUES (%s,%s,%s,%s,'权限管理')",
                        (ACTOR,"工程部启用",ACTION,json.dumps({**result,"backupSha256":digest},ensure_ascii=False)))
        conn.commit()
        return {**result,"state":"activated","activationRecorded":True,"backup":str(backup),"backupSha256":digest}
    except Exception:
        conn.rollback()
        raise
    finally:
        try:
            if locked:
                with conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)",(access.LOCK_NAME,))
        finally:
            conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true")
    args = parser.parse_args()
    result = inspect()
    if args.apply:
        result = apply({role:p["policyVersion"] for role,p in result["policies"].items()})
    print(json.dumps(result,ensure_ascii=False,default=str))


if __name__ == "__main__":
    main()
