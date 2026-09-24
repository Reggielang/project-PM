# -*- coding: utf-8 -*-
"""把项目主数据里的优先度三列从库里摘掉：prioRaw / prioCN / prioCNRaw。

中国市场排序两列是上一版排序口径，业务上不再看；优先度原文实测 76 行全空，
且名次认不出数字时改由装载脚本汇总上报（见 load_priority.py），不再需要承接列。

只动这三个键，行的其余内容一个字不改，row_key 也不动。

默认只看不写。确认无误后加 --commit，覆盖前自动存快照，回退用 restore_snapshot.py。

    python scripts/migrate_drop_priority_cols.py
    python scripts/migrate_drop_priority_cols.py --commit
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from db import engine  # noqa: E402

DATASET = "projects"
DROPPED = ("prioRaw", "prioCN", "prioCNRaw")


def canon(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def load_rows(cur) -> list[dict]:
    cur.execute(
        "SELECT `id`, `row_key`, `payload` FROM `board_dataset_rows` "
        "WHERE `dataset` = %s AND `deleted_at` IS NULL ORDER BY `row_index`, `id`",
        (DATASET,),
    )
    rows = []
    for record in cur.fetchall():
        payload = record["payload"]
        if isinstance(payload, (str, bytes, bytearray)):
            payload = json.loads(payload)
        rows.append({"id": record["id"], "row_key": record["row_key"], "payload": payload})
    return rows


def plan(rows: list[dict]) -> tuple[list[dict], dict[str, int]]:
    """算出每行摘完之后的 payload，并数清楚每一列有几行真的有值。

    有值的行数要报出来：这三列一删就找不回来了（快照除外），人得先知道
    自己扔掉的是多少数据，再决定按不按 --commit。
    """
    planned: list[dict] = []
    with_value = {field: 0 for field in DROPPED}
    for row in rows:
        payload = row["payload"]
        for field in DROPPED:
            if str(payload.get(field) or "").strip():
                with_value[field] += 1
        after = {k: v for k, v in payload.items() if k not in DROPPED}
        planned.append({
            "id": row["id"],
            "row_key": row["row_key"],
            "payload": after,
            "changed": canon(after) != canon(payload),
        })
    return planned, with_value


def save_snapshot(rows: list[dict], actor: str) -> int | None:
    payloads = [row["payload"] for row in rows]
    text = json.dumps(payloads, ensure_ascii=False)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if engine.latest_snapshot_hash(DATASET) == digest:
        print("  内容与最近一份快照一致，不重复存。")
        return None
    return engine.save_file(
        "snapshot", f"删优先度列前快照_{DATASET}.json", dataset=DATASET,
        content_text=text, content_xlsx=None, row_count=len(payloads),
        created_by=actor, created_by_name="migrate_drop_priority_cols", content_hash=digest)


def main() -> None:
    parser = argparse.ArgumentParser(description="项目主数据：摘掉优先度三列")
    parser.add_argument("--commit", action="store_true", help="实际写库；不加则只预检")
    parser.add_argument("--actor", default="migrate_drop_priority_cols", help="写入操作人标识")
    args = parser.parse_args()

    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            rows = load_rows(cur)
    finally:
        conn.close()
    if not rows:
        raise SystemExit(f"库里没有 {DATASET} 的行，无事可做。")

    planned, with_value = plan(rows)
    changed = [item for item in planned if item["changed"]]
    print(f"{DATASET}：共 {len(planned)} 行，其中 {len(changed)} 行带着这三个键")
    for field in DROPPED:
        print(f"  {field:<12} 有值 {with_value[field]:>3} 行（删掉就找不回来了，快照除外）")
    print(f"\n前 8 行：")
    for item in changed[:8]:
        print(f"  {item['row_key']}")

    if not args.commit:
        print(f"\n预检完成，未写库。加 --commit 摘掉这 {len(changed)} 行上的三个键。")
        return

    print(f"\n存覆盖前快照…")
    file_id = save_snapshot(rows, args.actor)
    if file_id:
        print(f"  快照 id = {file_id}（回退：python scripts/restore_snapshot.py --id {file_id}）")

    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            for item in changed:
                cur.execute(
                    "UPDATE `board_dataset_rows` SET `payload` = %s, `updated_by` = %s "
                    "WHERE `id` = %s AND `dataset` = %s",
                    (json.dumps(item["payload"], ensure_ascii=False), args.actor,
                     item["id"], DATASET),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    # 回读核对：按行比内容，不看「更新了几行」。最怕的是「行数对、值串了」。
    stored = dict(engine.fetch_dataset_rows_with_keys([DATASET])[DATASET])
    bad = []
    if len(stored) != len(planned):
        bad.append(f"行数对不上：写前 {len(planned)}，回读 {len(stored)}")
    for item in planned:
        actual = stored.get(item["row_key"])
        if actual is None:
            bad.append(f"{item['row_key']}：回读不到这一行")
        elif canon(actual) != canon(item["payload"]):
            bad.append(f"{item['row_key']}：内容和写入的不一致")
    print(f"\n{'底单':<10}{'写入':>8}{'回读':>8}  结果")
    print(f"{DATASET:<10}{len(planned):>8}{len(stored):>8}  {'OK' if not bad else '不一致'}")
    if bad:
        for line in bad[:20]:
            print(f"  - {line}")
        raise SystemExit("迁移后回读核对不一致，请用快照回退后再排查。")
    print("迁移完成，回读核对逐行一致。")


if __name__ == "__main__":
    main()
