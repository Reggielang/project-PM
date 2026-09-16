# -*- coding: utf-8 -*-
"""从「覆盖前快照」恢复一张底单。

整表导入会覆盖全表，服务端在覆盖前会自动存一份快照到 ``board_files``。
误导入之后用这个脚本回退：

    python scripts/restore_snapshot.py --list                # 列出可用快照
    python scripts/restore_snapshot.py --id 4                # 预检，不写库
    python scripts/restore_snapshot.py --id 4 --apply        # 真正恢复

恢复本身也是整表替换，因此执行前会再存一份当前数据的快照。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from data.datasets import DATASETS_BY_NAME, row_key_for  # noqa: E402
from db import engine  # noqa: E402


def list_snapshots() -> None:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `id`, `dataset`, `filename`, `row_count`, `created_by_name`, `created_at` "
                "FROM `board_files` WHERE `kind` = 'snapshot' ORDER BY `id` DESC LIMIT 50"
            )
            records = cur.fetchall()
    finally:
        conn.close()
    if not records:
        print("没有任何快照。")
        return
    print(f"{'id':>5}  {'底单':<12}{'行数':>6}  {'创建人':<10}创建时间")
    for row in records:
        print(
            f"{row['id']:>5}  {str(row['dataset'] or '-'):<12}{row['row_count'] or 0:>6}  "
            f"{str(row['created_by_name'] or '-'):<10}{row['created_at']}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="从覆盖前快照恢复底单")
    parser.add_argument("--list", action="store_true", help="列出可用快照")
    parser.add_argument("--id", type=int, help="要恢复的快照 id")
    parser.add_argument("--apply", action="store_true", help="实际写库；不加则只预检")
    args = parser.parse_args()

    if args.list or args.id is None:
        list_snapshots()
        if args.id is None:
            return

    record = engine.fetch_file(args.id)
    if record is None or record["kind"] != "snapshot":
        raise SystemExit(f"快照 {args.id} 不存在。")
    name = record["dataset"]
    if name not in DATASETS_BY_NAME:
        raise SystemExit(f"快照记录的底单 {name!r} 不在当前定义中。")
    rows = json.loads(record["content_text"])

    current = engine.dataset_counts().get(name, 0)
    print(f"\n快照 #{args.id}：{name}，{len(rows)} 行")
    print(f"当前库中 {name} 有 {current} 行，恢复后将变成 {len(rows)} 行")
    if not args.apply:
        print("\n预检完成，未写库。加 --apply 执行恢复。")
        return

    dataset = DATASETS_BY_NAME[name]
    prepared: list[tuple[str, dict]] = []
    seen: dict[str, int] = {}
    for index, row in enumerate(rows):
        key = row_key_for(dataset, row, index)
        if key in seen:
            seen[key] += 1
            key = f"{key}#{seen[key]}"
        else:
            seen[key] = 0
        prepared.append((key, row))

    # 恢复同样是整表替换，先给当前数据留一份快照。
    previous = [row for _key, row in engine.fetch_dataset_rows_with_keys().get(name, [])]
    if previous:
        engine.save_file(
            "snapshot",
            f"恢复前快照_{name}.json",
            dataset=name,
            content_text=json.dumps(previous, ensure_ascii=False),
            content_xlsx=None,
            row_count=len(previous),
            created_by="restore-script",
            created_by_name="恢复脚本",
        )
    written = engine.replace_dataset(name, prepared, updated_by="restore-script")
    actual = engine.dataset_counts().get(name, 0)
    print(f"\n已恢复 {written} 行，回读 {actual} 行：{'一致' if written == actual else '不一致，请检查'}")
    if written != actual:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
