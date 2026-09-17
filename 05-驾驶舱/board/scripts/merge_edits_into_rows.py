# -*- coding: utf-8 -*-
"""把编辑覆盖层合并进底单行，让「一条记录只有一个当前值」。

原来的模型是两层：``board_dataset_rows`` 存基线、``board_row_edits`` 存覆盖层，
合并在浏览器里由看板的 ``applyEdits()`` 完成。这不符合表单系统的常识——
同一条记录有两个值来源，直接查基线表看到的是旧值，而且整表导入只换基线、
旧覆盖层会把导入的新值盖回去。

这个脚本把覆盖层 patch 合并进对应底单行的 payload，之后写入直接改 payload，
``board_row_edits`` 不再读也不再写。

    python scripts/merge_edits_into_rows.py            # 预检，不写库
    python scripts/merge_edits_into_rows.py --apply    # 真正写库

写库前会把两张表的全量内容各存一份快照到 ``board_files``。合并之后「基线」这个
概念就没有了，回退只能靠快照，所以快照存不下就直接中止。

对不上底单行的孤儿覆盖层（row_key 在底单里找不到）**不会丢**：脚本会列出来，
它们留在 ``board_row_edits`` 里不动，需要人工判断。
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
from db.engine import get_conn  # noqa: E402


def _snapshot(name: str, payload, created_by: str) -> None:
    text = json.dumps(payload, ensure_ascii=False)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    engine.save_file(
        "snapshot",
        f"合并覆盖层前快照_{name}.json",
        dataset=name,
        content_text=text,
        content_xlsx=None,
        row_count=len(payload),
        created_by=created_by,
        created_by_name="merge_edits_into_rows",
        content_hash=digest,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="把编辑覆盖层合并进底单行")
    parser.add_argument("--apply", action="store_true", help="真正写库；不加只做预检")
    args = parser.parse_args()

    grouped = engine.fetch_dataset_rows_with_keys()
    overlay = engine.fetch_row_edits()

    merged: list[tuple[str, str, dict]] = []     # (dataset, row_key, 合并后的 payload)
    orphans: list[tuple[str, str]] = []
    total_fields = 0

    for dataset, patches in sorted(overlay.items()):
        rows = {key: row for key, row in grouped.get(dataset, [])}
        for row_key, patch in sorted(patches.items()):
            if not isinstance(patch, dict) or not patch:
                continue
            base = rows.get(row_key)
            if base is None:
                orphans.append((dataset, row_key))
                continue
            after = dict(base)
            after.update(patch)
            if after == base:
                continue          # 覆盖层的值和底单本来就一样，不必写
            merged.append((dataset, row_key, after))
            total_fields += sum(1 for k, v in patch.items() if base.get(k) != v)

    print("覆盖层合计 %d 条，能对上底单行的 %d 条，其中有实际差异需要写回的 %d 条（%d 个字段）"
          % (sum(len(v) for v in overlay.values()), sum(len(v) for v in overlay.values()) - len(orphans),
             len(merged), total_fields))
    by_dataset: dict[str, int] = {}
    for dataset, _key, _payload in merged:
        by_dataset[dataset] = by_dataset.get(dataset, 0) + 1
    for dataset, count in sorted(by_dataset.items()):
        print("   %-10s %d 行" % (dataset, count))

    if orphans:
        print()
        print("⚠ 对不上底单行的覆盖层 %d 条，**保持原样不动**，需要人工判断：" % len(orphans))
        for dataset, row_key in orphans[:20]:
            print("   %s / %s" % (dataset, row_key))

    if not args.apply:
        print()
        print("以上为预检结果，没有写库。确认无误后加 --apply。")
        return 0

    if not merged:
        print("没有需要写回的行。")
        return 0

    print()
    print("正在存覆盖前快照…")
    try:
        _snapshot("dataset_rows", {ds: [[k, r] for k, r in rows] for ds, rows in grouped.items()}, "merge-script")
        _snapshot("row_edits", overlay, "merge-script")
    except Exception as exc:
        print("快照保存失败，已中止（合并之后就没有基线可回退了）：%s" % exc)
        return 1

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            for dataset, row_key, payload in merged:
                cur.execute(
                    "UPDATE `board_dataset_rows` SET `payload` = %s, `updated_by` = %s "
                    "WHERE `dataset` = %s AND `row_key` = %s",
                    (json.dumps(payload, ensure_ascii=False), "merge-script", dataset, row_key),
                )
            # 合并完就把这些覆盖层删掉，留着会被当成还有效的编辑再叠一次。
            for dataset, row_key, _payload in merged:
                cur.execute(
                    "DELETE FROM `board_row_edits` WHERE `dataset` = %s AND `row_key` = %s",
                    (dataset, row_key),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    print("已写回 %d 行，并删除对应的覆盖层。" % len(merged))
    left = engine.fetch_row_edits()
    print("回读校验：剩余覆盖层 %d 条（应等于孤儿数 %d）"
          % (sum(len(v) for v in left.values()), len(orphans)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
