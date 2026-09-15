# -*- coding: utf-8 -*-
"""Propagate 项目负责人 + 项目负责科室 from F1 to F4/F5, matched by project code.

F1 is the source of truth.  For every F4/F5 instance whose project code matches an
F1 row, the F1 owner (EmployeeField) and department (DepartmentSelectField) are
written to the target row.

Safety (see memory yida-api-quirks #8/#9, empirically re-verified 2026-09-04):
- The components PUT endpoint CLEARS any field absent from the payload, so each
  write sends the target's FULL current formData and overrides only owner + dept.
- EmployeeField/DepartmentSelectField persist only when the ID array is written to
  BOTH the base key and the ``_id`` companion (userId for owner, departmentId for
  dept); Yida re-derives the display name.
- Every write is read back: the owner/dept ``_id`` must match, and NO other field
  may change.  A collateral change (the wipe footgun) aborts the whole run and the
  affected row is restored from its pre-write state.  A silent drop with no
  collateral damage is recorded and the run continues.

Default mode is a read-only preflight; ``--apply`` performs the verified writes.
A full fetch_all snapshot of F1/F4/F5 is always written first for recovery.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from etl import build_client  # noqa: E402
from yida.forms import TABLES  # noqa: E402

WORK = ROOT.parent / "_work"

F1_CODE, F1_OWNER, F1_DEPT = "textfield_zKZ8Xu3y", "employeeField_msypobk8", "departmentSelectField_mss9egam"
TARGETS = {
    "F4": {"code": "selectField_mss9z58f", "owner": "employeeField_msr8w7ml", "dept": "departmentSelectField_msr8w7mq"},
    "F5": {"code": "selectField_mtjivixx", "owner": "employeefield_CkXxJKOL", "dept": "departmentSelectField_mssnilzf"},
}


def _norm_code(value):
    if isinstance(value, dict):
        value = value.get("value")
    return str(value or "").strip().upper()


def _as_list(value):
    if value in (None, "", []):
        return []
    return value if isinstance(value, list) else [value]


def _ids(value):
    return [str(x) for x in _as_list(value)]


def build_f1_index(f1_instances):
    """code -> {owner_ids, dept_ids, inst_id}; flags name/id length anomalies."""
    index, anomalies = {}, []
    for instance in f1_instances:
        data = instance.get("data") or {}
        code = _norm_code(data.get(F1_CODE))
        if not code:
            continue
        owner_names, owner_ids = _as_list(data.get(F1_OWNER)), _ids(data.get(F1_OWNER + "_id"))
        dept_names, dept_ids = _as_list(data.get(F1_DEPT)), _ids(data.get(F1_DEPT + "_id"))
        if len(owner_names) != len(owner_ids) or len(dept_names) != len(dept_ids):
            anomalies.append({"code": code, "owner_names": owner_names, "owner_ids": owner_ids,
                              "dept_names": dept_names, "dept_ids": dept_ids})
        if code in index:
            anomalies.append({"code": code, "issue": "duplicate F1 code"})
        index[code] = {"inst_id": instance.get("inst_id"), "owner_ids": owner_ids, "dept_ids": dept_ids}
    return index, anomalies


def build_plan(client, f1_index):
    """Classify every F4/F5 instance without mutating anything."""
    plan = []
    for table_key, fields in TARGETS.items():
        for instance in client.fetch_all(TABLES[table_key].uuid):
            data = instance.get("data") or {}
            code = _norm_code(data.get(fields["code"]))
            cur_owner_ids = _ids(data.get(fields["owner"] + "_id"))
            cur_dept_ids = _ids(data.get(fields["dept"] + "_id"))
            row = {"table": table_key, "inst_id": instance.get("inst_id"), "code": code,
                   "cur_owner_ids": cur_owner_ids, "cur_dept_ids": cur_dept_ids}
            source = f1_index.get(code)
            if not code:
                row["status"] = "TARGET_BLANK_CODE"
            elif source is None:
                row["status"] = "F1_UNMATCHED"
            elif not source["owner_ids"] and not source["dept_ids"]:
                row["status"] = "SRC_EMPTY_SKIP"
            else:
                row["tgt_owner_ids"], row["tgt_dept_ids"] = source["owner_ids"], source["dept_ids"]
                owner_same = set(cur_owner_ids) == set(source["owner_ids"]) and len(cur_owner_ids) == len(source["owner_ids"])
                dept_same = set(cur_dept_ids) == set(source["dept_ids"]) and len(cur_dept_ids) == len(source["dept_ids"])
                row["status"] = "ALREADY_SAME" if (owner_same and dept_same) else "READY"
            plan.append(row)
    return plan


def _core_fields(form_data, skip):
    """All fields except the owner/dept targets and volatile ``_value`` displays."""
    return {k: v for k, v in form_data.items() if k not in skip and not k.endswith("_value")}


def _collateral_changed(before_core, after_core):
    """Keys whose real value changed. Yida normalizes empty fields between None/""/[]
    on save; those transitions are not data loss. A non-empty value changing (the
    field-wipe footgun) still counts."""
    def empty(value):
        return value in (None, "", [], {})
    changed = []
    for key in set(before_core) | set(after_core):
        b, a = before_core.get(key), after_core.get(key)
        if empty(b) and empty(a):
            continue
        if b != a:
            changed.append(key)
    return changed


def apply_row(client, row, delay=0.4):
    """Full-payload write of one row; verify _id round-trip and zero collateral change."""
    fields = TARGETS[row["table"]]
    uuid = TABLES[row["table"]].uuid
    owner, dept = fields["owner"], fields["dept"]
    skip = {owner, owner + "_id", dept, dept + "_id"}

    before = client.fetch_inst(uuid, row["inst_id"]).get("formData") or {}
    payload = copy.deepcopy(before)
    payload[owner] = list(row["tgt_owner_ids"])
    payload[owner + "_id"] = list(row["tgt_owner_ids"])
    payload[dept] = list(row["tgt_dept_ids"])
    payload[dept + "_id"] = list(row["tgt_dept_ids"])

    status, body = client.put(uuid, row["inst_id"], payload)
    if status != 200:
        row["write_status"] = "PUT_FAILED"
        row["detail"] = f"[{status}] {body[:200]}"
        return row
    time.sleep(delay)
    after = client.fetch_inst(uuid, row["inst_id"]).get("formData") or {}

    owner_ok = _ids(after.get(owner + "_id")) == row["tgt_owner_ids"]
    dept_ok = _ids(after.get(dept + "_id")) == row["tgt_dept_ids"]
    before_core, after_core = _core_fields(before, skip), _core_fields(after, skip)
    collateral = _collateral_changed(before_core, after_core)

    if collateral:
        # The wipe footgun: restore this row and abort the whole run.
        client.put(uuid, row["inst_id"], before)
        time.sleep(delay)
        row["write_status"] = "COLLATERAL_ABORT"
        row["collateral"] = collateral[:20]
        raise RuntimeError(
            f"{row['table']} {row['code']}: {len(collateral)} non-target fields changed; "
            f"row restored, run aborted. fields={collateral[:20]}")

    row["write_status"] = "VERIFIED" if (owner_ok and dept_ok) else "VERIFY_FAILED_SILENT_DROP"
    row["owner_ok"], row["dept_ok"] = owner_ok, dept_ok
    return row


def _snapshot(client, tag):
    WORK.mkdir(parents=True, exist_ok=True)
    payload = {"fetched_at": tag}
    for key in ("F1", "F4", "F5"):
        payload[key] = client.fetch_all(TABLES[key].uuid)
    path = WORK / f"f4f5_before_owner_dept_{tag}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description="F1 项目负责人/负责科室 → F4/F5（按项目代码）")
    parser.add_argument("--apply", action="store_true", help="执行已通过预检的写入；默认只读预检")
    args = parser.parse_args(argv)

    client = build_client()
    tag = datetime.now().strftime("%Y%m%d_%H%M%S")
    snapshot = _snapshot(client, tag)

    f1_index, anomalies = build_f1_index(client.fetch_all(TABLES["F1"].uuid))
    plan = build_plan(client, f1_index)
    counts = Counter(r["status"] for r in plan)
    by_table = {t: dict(Counter(r["status"] for r in plan if r["table"] == t)) for t in TARGETS}
    print(json.dumps({"mode": "apply" if args.apply else "dry-run", "counts": dict(counts),
                      "by_table": by_table, "f1_anomalies": len(anomalies)}, ensure_ascii=False))
    if anomalies:
        raise RuntimeError(f"F1 owner/dept 数据异常，已停止：{json.dumps(anomalies, ensure_ascii=False)[:500]}")

    if args.apply:
        for row in plan:
            if row["status"] == "READY":
                apply_row(client, row)
        written = Counter(r.get("write_status") for r in plan if r["status"] == "READY")
        print(json.dumps({"written": dict(written)}, ensure_ascii=False))

    audit = WORK / f"f4f5_owner_dept_sync_{tag}.json"
    audit.write_text(json.dumps({"mode": "apply" if args.apply else "dry-run", "snapshot": str(snapshot),
                                 "counts": dict(counts), "by_table": by_table,
                                 "f1_anomalies": anomalies, "plan": plan}, ensure_ascii=False, indent=2),
                     encoding="utf-8")
    print(f"snapshot={snapshot}")
    print(f"audit={audit}")


if __name__ == "__main__":
    main()
