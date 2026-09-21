# -*- coding: utf-8 -*-
"""把底单里落在值域外的枚举值洗成标准值。

网格编辑对枚举字段做了硬校验（``data/datasets.py`` 的 ``ENUM_RULES``）。锁之前必须先
把存量洗干净，否则那几行一旦被人碰到，这个字段就再也存不回去——改同一行的别的字段
不受影响（patch 只带改动的字段），但这个字段自己被卡死，而且报错信息指向的是他没动过的列。

``CLEANUP`` 里的映射都是人确认过的，不是猜的。映射不到的值一律原样留着并报出来：
宁可让人再看一眼，也不能替业务拍板把一行数据改成另一个意思。

默认只看不写。确认无误后加 --commit，覆盖前自动存快照，回退用 restore_snapshot.py。

    python scripts/normalize_enums.py
    python scripts/normalize_enums.py --commit
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from data.datasets import ENUM_RULES, MULTI_SEP          # noqa: E402
from db import engine                                    # noqa: E402


# 「脏值 → 标准值」。2026-09-21 全库扫描后与人逐条确认：
#   issues.status「持续跟进」1 行（BU275）——进度 30%，详情写着「持续跟进各个环节，
#   确保项目按期完成」，实质就是还没闭环，归到「进行中」。
# 同一次扫描里另外几处（projects.sub 的「固体制剂」、projects.src 的「欧美客户」「客户」）
# 经确认是**有效业务取值**，已收进 ENUM_RULES 的值域，不在这里洗。
CLEANUP: dict[str, dict[str, str]] = {
    "issues.status": {"持续跟进": "进行中"},
}


def outside(dataset: str, field: str, value) -> list[str]:
    """这个值里有哪几项不在值域内；多选按顿号拆开逐项看。"""
    rule = ENUM_RULES.get(f"{dataset}.{field}")
    if not rule or value is None or value == "" or not isinstance(value, str):
        return []
    allowed = tuple(rule.get("values") or ())
    parts = [p.strip() for p in value.split(MULTI_SEP)] if rule.get("multi") else [value]
    return [p for p in parts if p and p not in allowed]


def cleaned(dataset: str, field: str, value: str) -> str | None:
    """按 CLEANUP 洗一遍；一项都洗不动就返回 None。"""
    table = CLEANUP.get(f"{dataset}.{field}") or {}
    rule = ENUM_RULES.get(f"{dataset}.{field}") or {}
    parts = value.split(MULTI_SEP) if rule.get("multi") else [value]
    after = [table.get(p.strip(), p.strip()) for p in parts]
    text = MULTI_SEP.join(x for x in after if x) if rule.get("multi") else after[0]
    return text if text != value else None


def main() -> int:
    parser = argparse.ArgumentParser(description="枚举字段：值域外的取值洗成标准值")
    parser.add_argument("--commit", action="store_true", help="真的写库")
    args = parser.parse_args()

    datasets = sorted({key.split(".")[0] for key in ENUM_RULES})
    rows = engine.fetch_dataset_rows_with_keys(tuple(datasets))

    updates: dict[str, dict[str, dict]] = {}     # dataset → row_key → patch
    leftover: list[tuple[str, str, str, str]] = []
    checked = 0

    for key, rule in sorted(ENUM_RULES.items()):
        dataset, field = key.split(".", 1)
        for row_key, row in rows.get(dataset, []):
            checked += 1
            value = row.get(field)
            bad = outside(dataset, field, value)
            if not bad:
                continue
            fixed = cleaned(dataset, field, str(value))
            if fixed is not None and not outside(dataset, field, fixed):
                updates.setdefault(dataset, {}).setdefault(row_key, {})[field] = fixed
            else:
                leftover.append((dataset, row_key, field, str(value)))

    print(f"扫了 {len(ENUM_RULES)} 个枚举字段、{checked} 个格子")
    print(f"要洗 {sum(len(v) for v in updates.values())} 行；洗不动的 {len(leftover)} 处")

    for dataset, per_row in sorted(updates.items()):
        before = dict(rows.get(dataset, []))
        for row_key, patch in sorted(per_row.items()):
            for field, after in patch.items():
                print(f"    {dataset}.{field:<10} [{row_key}]  "
                      f"{before[row_key].get(field)!r} → {after!r}")

    if leftover:
        print("\n洗不动、原样留着的（值域里没有、CLEANUP 里也没有，要人看一眼）：")
        for dataset, row_key, field, value in leftover[:20]:
            print(f"    {dataset}.{field:<10} [{row_key}]  {value!r}")
        print("  这些值会让对应的行在网格里改不动这一列——要么补进 ENUM_RULES 的值域，"
              "要么补一条 CLEANUP 映射。")

    if not updates:
        print("\n没有要洗的。")
        return 1 if leftover else 0
    if not args.commit:
        print("\n只看不写。确认无误后加 --commit。")
        return 0

    for dataset, per_row in sorted(updates.items()):
        before_rows = [row for _key, row in rows.get(dataset, [])]
        snapshot = json.dumps(before_rows, ensure_ascii=False)
        engine.save_file(
            "snapshot", f"枚举归一前快照_{dataset}.json", dataset=dataset,
            content_text=snapshot, content_xlsx=None, row_count=len(before_rows),
            created_by="normalize-enums", created_by_name="枚举值归一脚本",
            content_hash=hashlib.sha256(snapshot.encode("utf-8")).hexdigest(),
        )
        written = engine.merge_payload_fields(dataset, per_row, "normalize-enums")
        print(f"\n{dataset}：已存覆盖前快照，写入 {written} 行")

    again = engine.fetch_dataset_rows_with_keys(tuple(datasets))
    left = [
        (key.split(".")[0], row_key, key.split(".")[1], row.get(key.split(".")[1]))
        for key in ENUM_RULES
        for row_key, row in again.get(key.split(".")[0], [])
        if outside(key.split(".")[0], key.split(".")[1], row.get(key.split(".")[1]))
    ]
    print(f"回读复算：值域外的还剩 {len(left)} 处（应为 0）{left[:5] if left else ''}")
    return 1 if left else 0


if __name__ == "__main__":
    raise SystemExit(main())
