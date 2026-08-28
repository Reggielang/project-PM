# -*- coding: utf-8 -*-
"""Safely update F1 project owners from the 2026-08-27 project workbook.

Default mode is a read-only preflight.  ``--apply`` updates only records that
have one source row, a nonblank manager, one F1 match, and one resolvable
DingTalk userId.  Each update is fetched again and verified before the next
record is sent.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from etl import build_client  # noqa: E402
from yida.forms import TABLES  # noqa: E402


F1_CODE_FIELD = "textfield_zKZ8Xu3y"
F1_OWNER_FIELD = "employeeField_msypobk8"
EMPLOYEE_FIELD_IDS = (
    F1_OWNER_FIELD,
    "employeeField_mss9egan",
    "employeeField_mtbeup5e",
    "employeeField_mtbeup5f",
)


def _text(value):
    return str(value or "").strip()


def _source_file():
    candidates = [
        path for path in (ROOT.parent.parent / "assets").glob("*8*27*.xlsx")
        if "重复" not in path.name
    ]
    if len(candidates) != 1:
        raise RuntimeError(f"Expected exactly one 8月27日项目文件, got: {candidates}")
    return candidates[0]


def _read_source(path):
    worksheet = load_workbook(path, read_only=True, data_only=True).active
    headers = [_text(value) for value in next(worksheet.iter_rows(min_row=1, max_row=1, values_only=True))]
    try:
        code_index = headers.index("项目代码")
        manager_index = headers.index("项目经理")
    except ValueError as exc:
        raise RuntimeError("Source workbook must contain 项目代码 and 项目经理 columns.") from exc

    rows = []
    for row_number, values in enumerate(worksheet.iter_rows(min_row=2, values_only=True), 2):
        code = _text(values[code_index]).upper()
        if code:
            rows.append({"source_row": row_number, "project_code": code, "manager_name": _text(values[manager_index])})
    return rows


def _name_user_ids(instances):
    """Build a name-to-userId map from the current F1 EmployeeField values."""
    result = defaultdict(set)
    for instance in instances:
        data = instance.get("data") or {}
        for field_id in EMPLOYEE_FIELD_IDS:
            names = data.get(field_id) or []
            user_ids = data.get(field_id + "_id") or []
            if isinstance(names, str):
                names = [names]
            if isinstance(user_ids, str):
                user_ids = [user_ids]
            for name, user_id in zip(names, user_ids):
                name, user_id = _text(name), _text(user_id)
                if name and user_id:
                    result[name].add(user_id)
    return result


def build_plan(source_rows, f1_instances):
    """Classify every source code before any YiDa mutation is attempted."""
    source_by_code = defaultdict(list)
    for row in source_rows:
        source_by_code[row["project_code"]].append(row)
    f1_by_code = defaultdict(list)
    for instance in f1_instances:
        code = _text((instance.get("data") or {}).get(F1_CODE_FIELD)).upper()
        if code:
            f1_by_code[code].append(instance)
    name_user_ids = _name_user_ids(f1_instances)

    plan = []
    for code, rows in sorted(source_by_code.items()):
        manager_names = sorted({_text(row["manager_name"]) for row in rows})
        item = {"project_code": code, "source_rows": [row["source_row"] for row in rows], "manager_names": manager_names}
        if len(rows) > 1:
            item["status"] = "SOURCE_DUPLICATE"
        elif not rows[0]["manager_name"]:
            item["status"] = "SOURCE_BLANK_SKIP"
        elif not f1_by_code.get(code):
            item["status"] = "F1_UNMATCHED"
        elif len(f1_by_code[code]) > 1:
            item["status"] = "F1_DUPLICATE"
        else:
            data = f1_by_code[code][0].get("data") or {}
            manager_name = rows[0]["manager_name"]
            user_ids = sorted(name_user_ids.get(manager_name, ()))
            current_names = tuple(data.get(F1_OWNER_FIELD) or ())
            current_ids = tuple(data.get(F1_OWNER_FIELD + "_id") or ())
            item.update({
                "f1_instance_id": f1_by_code[code][0].get("inst_id"),
                "manager_name": manager_name,
                "current_names": list(current_names),
                "current_user_ids": list(current_ids),
            })
            if len(user_ids) == 0:
                item["status"] = "OWNER_UNRESOLVED"
            elif len(user_ids) > 1:
                item["status"] = "OWNER_AMBIGUOUS"
            elif current_names == (manager_name,) and current_ids == (user_ids[0],):
                item["status"] = "ALREADY_SAME"
            else:
                item.update({"status": "READY", "target_user_id": user_ids[0]})
        plan.append(item)
    return plan


def _verify_owner(client, instance_id, manager_name, user_id):
    """Read the updated F1 instance and reject a silent EmployeeField drop."""
    form_data = (client.fetch_inst(TABLES["F1"].uuid, instance_id).get("formData") or {})
    names = tuple(form_data.get(F1_OWNER_FIELD) or ())
    user_ids = tuple(form_data.get(F1_OWNER_FIELD + "_id") or ())
    return names == (manager_name,) and user_ids == (user_id,), list(names), list(user_ids)


def _write_audit(plan, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Update F1 项目负责人 from 项目信息表8月27日更新")
    parser.add_argument("--apply", action="store_true", help="perform verified YiDa writes; default is read-only")
    args = parser.parse_args(argv)

    client = build_client()
    plan = build_plan(_read_source(_source_file()), client.fetch_all(TABLES["F1"].uuid))
    counts = Counter(item["status"] for item in plan)
    print(json.dumps({"mode": "apply" if args.apply else "dry-run", "counts": counts}, ensure_ascii=False))
    if counts["READY"] != 39:
        raise RuntimeError(f"Preflight changed: expected 39 READY rows, got {counts['READY']}. Nothing was written.")

    if args.apply:
        for item in plan:
            if item["status"] != "READY":
                continue
            update = {
                F1_OWNER_FIELD: [item["manager_name"]],
                F1_OWNER_FIELD + "_id": [item["target_user_id"]],
            }
            status, body = client.put(TABLES["F1"].uuid, item["f1_instance_id"], update)
            if status != 200:
                raise RuntimeError(f"{item['project_code']}: PUT failed [{status}] {body[:300]}")
            time.sleep(0.4)
            verified, names, user_ids = _verify_owner(
                client, item["f1_instance_id"], item["manager_name"], item["target_user_id"]
            )
            item.update({"write_status": "VERIFIED" if verified else "VERIFY_FAILED", "readback_names": names, "readback_user_ids": user_ids})
            if not verified:
                raise RuntimeError(f"{item['project_code']}: EmployeeField read-back mismatch; stopped.")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output = ROOT.parent.parent / "_work" / f"f1_project_owner_update_{timestamp}.json"
    _write_audit(plan, output)
    print(f"audit={output}")


if __name__ == "__main__":
    main()
