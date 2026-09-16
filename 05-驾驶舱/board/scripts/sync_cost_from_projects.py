# -*- coding: utf-8 -*-
"""把成本底单的金额列对齐到项目主数据底单。

成本底单（``cost``）和项目主数据底单（``projects``）是两份独立的源数据，
两边都有立项总预算 / 累计支出 / 年度预算 / 年度支出四列。历史数据里成本底单
这四列有缺口（14 个项目缺立项总预算、6 个缺年度预算），导致「导出成本底单」
和「导出项目主数据底单」同一个项目的金额对不上。

口径：**项目主数据为准**，成本底单的这四列从它取值。

    python scripts/sync_cost_from_projects.py            # 预检，不写库
    python scripts/sync_cost_from_projects.py --apply    # 真正写库

只改能按项目代码一一对应上的行；成本底单里那些更细的成本代码（CR287、
MT002-1 这类项目主数据里没有的）原样保留，也不会为项目主数据独有的代码
补行——项目主数据把 CR287/CA288、MT002-2/3 合并成一个代码，成本底单里
是拆开记的，补行会和已有的分行重复计数。

写库前会存一份覆盖前快照到 ``board_files``，回退用 ``restore_snapshot.py``。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from db import engine  # noqa: E402

DATASET = "cost"
SOURCE = "projects"
# 成本底单除项目代码外的全部列，见 V6 的 IMPMAP['成本底单']。
FIELDS = ("totB", "totS", "yrB", "yrS")
LABELS = {"totB": "立项总预算", "totS": "累计支出", "yrB": "年度预算", "yrS": "年度支出"}


def plan(grouped):
    projects = {row.get("code"): row for _key, row in grouped.get(SOURCE, [])}
    rows = grouped.get(DATASET, [])
    prepared, patches, conflicts = [], [], []
    for key, row in rows:
        source = projects.get(row.get("code"))
        if source is None:
            prepared.append((key, row))
            continue
        updated = dict(row)
        for field in FIELDS:
            old, new = row.get(field), source.get(field)
            if old == new:
                continue
            # 成本底单有值、项目主数据是另一个值 —— 覆盖会丢数，先报出来别闷头写。
            if old is not None:
                conflicts.append((row.get("code"), field, old, new))
            updated[field] = new
            patches.append((row.get("code"), field, old, new))
        prepared.append((key, updated))
    missing = [code for code in projects if code not in {r.get("code") for _k, r in rows}]
    return prepared, patches, conflicts, missing


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="真正写库；不加只做预检")
    args = parser.parse_args()

    grouped = engine.fetch_dataset_rows_with_keys()
    prepared, patches, conflicts, missing = plan(grouped)

    print(f"{SOURCE} {len(grouped.get(SOURCE, []))} 行 | {DATASET} {len(grouped.get(DATASET, []))} 行")
    print(f"待补齐 {len(patches)} 处：")
    for code, field, old, new in patches:
        print(f"   {code:<20} {LABELS[field]:<6} {old} -> {new}")
    if conflicts:
        print(f"\n⚠ {len(conflicts)} 处成本底单原本有值且与项目主数据不同，会被覆盖：")
        for code, field, old, new in conflicts:
            print(f"   {code:<20} {LABELS[field]:<6} {old} -> {new}")
    if missing:
        print(f"\n项目主数据独有、成本底单里没有对应行的 {len(missing)} 个代码（不补行）：{'、'.join(missing)}")

    if not args.apply:
        print("\n预检结束，未写库。确认无误后加 --apply。")
        return 0
    if not patches:
        print("\n没有需要补齐的行，未写库。")
        return 0

    previous = [row for _key, row in grouped.get(DATASET, [])]
    snapshot = json.dumps(previous, ensure_ascii=False)
    digest = hashlib.sha256(snapshot.encode("utf-8")).hexdigest()
    if engine.latest_snapshot_hash(DATASET) != digest:
        engine.save_file(
            "snapshot",
            f"覆盖前快照_{DATASET}.json",
            dataset=DATASET,
            content_text=snapshot,
            content_xlsx=None,
            row_count=len(previous),
            created_by="script:sync_cost_from_projects",
            created_by_name="成本底单对齐脚本",
            content_hash=digest,
        )
        print("\n已存覆盖前快照，可用 restore_snapshot.py 回退。")

    written = engine.replace_dataset(DATASET, prepared, updated_by="script:sync_cost_from_projects")
    print(f"已写入 {DATASET} {written} 行。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
