# -*- coding: utf-8 -*-
"""宜搭权限只读快照、逐人核对与一次性 MySQL 迁移。"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from auth.legacy_yida_permissions import (
    PERMISSION_FIELD_ID,
    PERMISSION_FORM_UUID,
    ROLE_FIELD_ID,
    USER_ID_FIELD_ID,
    _text,
    _text_list,
    build_client,
    load_grants_from_instances,
)
from auth.permissions import ALL_PERMISSIONS, ROLE_TO_BOARD_ROLE, SCOPE_NONE
from auth.page_access import PAGE_ORDER
from db import engine


def _canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def roster_user_ids() -> set[str]:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT `user_id` FROM `board_roster_members`")
            return {str(row["user_id"]) for row in cur.fetchall()}
    finally:
        conn.close()


def build_snapshot(instances: list[dict], roster_ids: set[str]) -> dict:
    grants = load_grants_from_instances(instances)
    counts = Counter()
    unknown_roles = []
    unknown_permissions = []
    for index, instance in enumerate(instances):
        data = instance.get("data") or {}
        role = _text(data.get(ROLE_FIELD_ID))
        ids = _text_list(data.get(USER_ID_FIELD_ID))
        counts.update(ids)
        if role not in ROLE_TO_BOARD_ROLE:
            unknown_roles.append({"row": index, "role": role, "userIds": ids})
        unknown = sorted(set(_text_list(data.get(PERMISSION_FIELD_ID))) - set(ALL_PERMISSIONS))
        if unknown:
            unknown_permissions.append({"row": index, "permissions": unknown, "userIds": ids})
    effective = {
        user_id: {
            "role": grant.role,
            "boardRole": grant.board_role,
            "permissions": sorted(grant.permissions & frozenset(ALL_PERMISSIONS)),
            "scope": grant.scope,
            "boardPersonName": grant.display_name,
            "canViewLog": grant.can_view_log,
        }
        for user_id, grant in sorted(grants.items())
    }
    report = {
        "rawRowCount": len(instances),
        "effectiveUserCount": len(grants),
        "duplicateUserIds": {uid: count for uid, count in sorted(counts.items()) if count > 1},
        "unknownRoles": unknown_roles,
        "unknownPermissions": unknown_permissions,
        "missingNames": sorted(uid for uid, grant in grants.items() if not grant.display_name),
        "missingFromRoster": sorted(set(grants) - roster_ids),
        "effectiveAdminCount": sum(
            grant.role == "Admin" and grant.scope != SCOPE_NONE for grant in grants.values()
        ),
    }
    return {
        "formatVersion": 1,
        "formUuid": PERMISSION_FORM_UUID,
        "sourceSha256": hashlib.sha256(_canonical(instances).encode("utf-8")).hexdigest(),
        "instances": instances,
        "effective": effective,
        "report": report,
    }


def export_snapshot(path: Path, client=None) -> dict:
    if path.exists():
        raise FileExistsError(f"快照已存在，拒绝覆盖：{path}")
    source = client or build_client()
    snapshot = build_snapshot(source.fetch_all(PERMISSION_FORM_UUID), roster_user_ids())
    path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    return snapshot["report"]


def load_snapshot(path: Path) -> dict:
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    instances = snapshot["instances"]
    if snapshot.get("formatVersion") != 1 or snapshot.get("formUuid") != PERMISSION_FORM_UUID:
        raise ValueError("权限快照格式或表单编号不匹配")
    if snapshot.get("sourceSha256") != hashlib.sha256(_canonical(instances).encode("utf-8")).hexdigest():
        raise ValueError("权限快照原始实例校验失败")
    recalculated = build_snapshot(instances, set())
    if snapshot.get("effective") != recalculated["effective"]:
        raise ValueError("权限快照的逐人授权与原始实例不一致")
    if recalculated["report"]["effectiveAdminCount"] < 1:
        raise ValueError("快照中没有有效 Admin，拒绝迁移")
    if recalculated["report"]["unknownRoles"] or recalculated["report"]["missingNames"]:
        raise ValueError("快照含未知角色或缺失姓名，须先核对")
    return snapshot


def _expected_grant(user_id: str, item: dict) -> dict:
    pages = [page for page in PAGE_ORDER if page not in {"budget","capacity"} and (page != "log" or item["canViewLog"])]
    return {
        "user_id": user_id,
        "board_person_name": item["boardPersonName"],
        "role": item["role"],
        "permissions": item["permissions"],
        "allowed_pages": pages,
    }


def _stored_grant(row: dict) -> dict:
    return {
        "user_id": row["user_id"],
        "board_person_name": row["board_person_name"],
        "role": row["role"],
        "permissions": json.loads(row["permissions"]) if isinstance(row["permissions"], str) else row["permissions"],
        "allowed_pages": json.loads(row["allowed_pages"]) if isinstance(row["allowed_pages"], str) else row["allowed_pages"],
    }


def migrate_snapshot(snapshot: dict, connect=None) -> dict:
    """只插入不存在的授权；已存在但有差异即回滚，不覆盖管理页的修改。"""
    connect = connect or engine.get_conn
    conn = connect()
    locked = False
    inserted = 0
    matched = 0
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK('board_access_grants_write', 10) AS acquired")
            locked = cur.fetchone()["acquired"] == 1
            if not locked:
                raise RuntimeError("授权表正被修改，迁移未开始")
            for user_id, item in sorted(snapshot["effective"].items()):
                expected = _expected_grant(user_id, item)
                cur.execute("SELECT * FROM `board_access_grants` WHERE `user_id` = %s FOR UPDATE", (user_id,))
                row = cur.fetchone()
                if row is not None:
                    if _stored_grant(row) != expected:
                        raise ValueError(f"已有授权与快照不一致：{user_id}")
                    matched += 1
                    continue
                cur.execute(
                    "INSERT INTO `board_access_grants` "
                    "(`user_id`, `board_person_name`, `role`, `permissions`, `allowed_pages`, `updated_by`) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (user_id, expected["board_person_name"], expected["role"],
                     _canonical(expected["permissions"]), _canonical(expected["allowed_pages"]),
                     "permission-migration"),
                )
                inserted += 1
        conn.commit()
        return {"inserted": inserted, "matched": matched}
    except Exception:
        conn.rollback()
        raise
    finally:
        if locked:
            with conn.cursor() as cur:
                cur.execute("SELECT RELEASE_LOCK('board_access_grants_write')")
        conn.close()


def compare_snapshot(snapshot: dict, connect=None) -> dict:
    connect = connect or engine.get_conn
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_access_grants`")
            actual = {row["user_id"]: _stored_grant(row) for row in cur.fetchall()}
    finally:
        conn.close()
    expected = {uid: _expected_grant(uid, item) for uid, item in snapshot["effective"].items()}
    return {
        "expectedUsers": len(expected),
        "actualUsers": len(actual),
        "missing": sorted(set(expected) - set(actual)),
        "extra": sorted(set(actual) - set(expected)),
        "changed": sorted(uid for uid in set(expected) & set(actual) if expected[uid] != actual[uid]),
        "effectiveAdminCount": sum(
            row["role"] == "Admin" and any(
                permission in row["permissions"] for permission in
                ("查看全部项目", "查看本科室项目", "查看本人项目")
            ) for row in actual.values()
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="宜搭权限只读导出、迁移及差异核对")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("export").add_argument("output", type=Path)
    commands.add_parser("migrate").add_argument("snapshot", type=Path)
    commands.add_parser("check").add_argument("snapshot", type=Path)
    args = parser.parse_args()
    if args.command == "export":
        print(_canonical(export_snapshot(args.output)))
        return
    snapshot = load_snapshot(args.snapshot)
    if args.command == "migrate":
        engine.ensure_schema()
        print(_canonical(migrate_snapshot(snapshot)))
    print(_canonical(compare_snapshot(snapshot)))


if __name__ == "__main__":
    main()
