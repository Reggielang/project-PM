# -*- coding: utf-8 -*-
"""年度目标类型底单：删掉「源表目标值」，主键从行序号换成 年度目标|项目大类。

achieve 原来整表不可写、也不在导入映射里，7 行的 row_key 是 #0…#6，也就是首次
装载时的行序。开放维护之后这套主键就散架了：在中间插一行，它拿到 #7 排在最后，
而「按行序第 3 行」从此指向的是另一条记录。

srcGoal 存在的唯一理由是和 goals.srcGoal 配对。配对键改成 (goal, big) 之后
它是一列死数据，一并删掉。

这张表不可编辑，board_row_edits / board_row_history 里一行都没有（实测 0 行），
所以不像 goals 那样要连带迁附属表。真有了就停下来，不猜该怎么搬。

默认只看不写。确认无误后加 --commit，覆盖前自动存快照，回退用 restore_snapshot.py。

    python scripts/migrate_achieve_key.py
    python scripts/migrate_achieve_key.py --commit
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

from data.datasets import DATASETS_BY_NAME, row_key_for  # noqa: E402
from db import engine  # noqa: E402

DATASET = "achieve"
SIDE_TABLES = ("board_row_edits", "board_row_history")


def canon(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def text_of(value) -> str:
    return str(value if value is not None else "").strip()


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


def check_side_tables(cur) -> list[str]:
    """覆盖层和留痕也按 (dataset, row_key) 寻址，迁了基线不迁它们就成了孤儿。"""
    problems = []
    for table in SIDE_TABLES:
        cur.execute(f"SELECT COUNT(*) AS `n` FROM `{table}` WHERE `dataset` = %s", (DATASET,))
        count = int(cur.fetchone()["n"])
        if count:
            problems.append(f"{table} 里有 {count} 行 {DATASET} 记录，需要一起迁，本脚本没实现")
    return problems


def plan(rows: list[dict]) -> tuple[list[dict], list[str]]:
    dataset = DATASETS_BY_NAME[DATASET]
    planned: list[dict] = []
    problems: list[str] = []
    seen: dict[str, str] = {}
    for index, row in enumerate(rows):
        payload = {k: v for k, v in row["payload"].items() if k != "srcGoal"}
        if not text_of(payload.get("goal")):
            problems.append(f"{row['row_key']}：年度目标是空的，拼不出主键")
        if not text_of(payload.get("big")):
            problems.append(f"{row['row_key']}：项目大类是空的，拼不出主键")
        new_key = row_key_for(dataset, payload, index)
        if new_key.startswith("#"):
            problems.append(f"{row['row_key']}：主键字段取不到值，退回了行序号 {new_key}")
        if new_key in seen:
            problems.append(f"主键冲突 {new_key}：{seen[new_key]} 和 {row['row_key']} 撞在一起")
        else:
            seen[new_key] = row["row_key"]
        planned.append({
            "id": row["id"],
            "old_key": row["row_key"],
            "new_key": new_key,
            "payload": payload,
        })
    return planned, problems


def save_snapshot(rows: list[dict], actor: str) -> int | None:
    payloads = [row["payload"] for row in rows]
    text = json.dumps(payloads, ensure_ascii=False)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if engine.latest_snapshot_hash(DATASET) == digest:
        print("  内容与最近一份快照一致，不重复存。")
        return None
    return engine.save_file(
        "snapshot", f"换主键前快照_{DATASET}.json", dataset=DATASET,
        content_text=text, content_xlsx=None, row_count=len(payloads),
        created_by=actor, created_by_name="migrate_achieve_key", content_hash=digest)


def main() -> None:
    parser = argparse.ArgumentParser(description="年度目标类型底单：删源表目标值、换主键")
    parser.add_argument("--commit", action="store_true", help="实际写库；不加则只预检")
    parser.add_argument("--actor", default="migrate_achieve_key", help="写入操作人标识")
    args = parser.parse_args()

    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            rows = load_rows(cur)
            problems = check_side_tables(cur)
    finally:
        conn.close()
    if not rows:
        raise SystemExit(f"库里没有 {DATASET} 的行，无事可做。")

    planned, plan_problems = plan(rows)
    problems.extend(plan_problems)
    migrated = [i for i in planned if i["old_key"] != i["new_key"]]

    print(f"{DATASET}：共 {len(planned)} 行，其中主键需要改写 {len(migrated)} 行")
    print(f"  附属表待迁：{'无' if not any(p.startswith('board_row') for p in problems) else '见下'}")
    print("\n主键映射：")
    for item in planned:
        print(f"  {item['old_key']:>6}  →  {item['new_key']}")

    if problems:
        print(f"\n发现 {len(problems)} 个问题，未写库：")
        for line in problems:
            print(f"  - {line}")
        raise SystemExit(1)
    if not args.commit:
        print("\n预检通过，未写库。加 --commit 执行迁移。")
        return

    print("\n存覆盖前快照…")
    file_id = save_snapshot(rows, args.actor)
    if file_id:
        print(f"  快照 id = {file_id}（回退：python scripts/restore_snapshot.py --id {file_id}）")

    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            for item in planned:
                cur.execute(
                    "UPDATE `board_dataset_rows` SET `row_key` = %s, `payload` = %s, "
                    "`updated_by` = %s WHERE `id` = %s AND `dataset` = %s",
                    (item["new_key"], json.dumps(item["payload"], ensure_ascii=False),
                     args.actor, item["id"], DATASET),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    stored = dict(engine.fetch_dataset_rows_with_keys([DATASET])[DATASET])
    bad = []
    if len(stored) != len(planned):
        bad.append(f"行数对不上：写前 {len(planned)}，回读 {len(stored)}")
    for item in planned:
        actual = stored.get(item["new_key"])
        if actual is None:
            bad.append(f"{item['new_key']}：回读不到这一行")
        elif canon(actual) != canon(item["payload"]):
            bad.append(f"{item['new_key']}：内容和写入的不一致")
        elif "srcGoal" in actual:
            bad.append(f"{item['new_key']}：srcGoal 还在")
    print(f"\n{'底单':<10}{'写入':>8}{'回读':>8}  结果")
    print(f"{DATASET:<10}{len(planned):>8}{len(stored):>8}  {'OK' if not bad else '不一致'}")
    if bad:
        for line in bad[:20]:
            print(f"  - {line}")
        raise SystemExit("迁移后回读核对不一致，请用快照回退后再排查。")
    print("迁移完成，回读核对逐行一致。")


if __name__ == "__main__":
    main()
