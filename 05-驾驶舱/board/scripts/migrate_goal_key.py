# -*- coding: utf-8 -*-
"""年度目标底单：删掉「源表目标值」，主键换成 项目代码|年度目标。

源表目标值（srcGoal）是《年度重点工作计划表》那一列的原话，年度目标（goal）是
看板上给人看的名字。两套叫法并行，录入的人不知道该看哪一个；而达成明细的配对键
是 (srcGoal, 大类)，填错一个字这条目标就静默挂不上。

分两步，顺序不能反：

    --backfill   goal 为空的行用 srcGoal 回填；顺带把 sub 与所属项目不一致的行
                 对齐到项目主数据。实测 25 行待回填、3 行子类待对齐。
    --rekey      删掉 srcGoal 这一列，row_key 改成 项目代码|年度目标。

先删列再回填的话，那 25 行会永久失去身份——它们的 goal 本来就是空的，srcGoal
是它们唯一的描述。

--rekey 会在**同一个事务**里改写三张表：board_dataset_rows（基线）、
board_row_edits（编辑覆盖层）、board_row_history（留痕）。后两张也按
(dataset, row_key) 寻址，只迁基线不迁它们，覆盖层会变成孤儿（那几个人的改动
在页面上凭空消失），留痕会失去锚点（倒查改动时定位不到行）。

默认只看不写。确认无误后加 --commit，覆盖前自动存快照，回退用 restore_snapshot.py。

    python scripts/migrate_goal_key.py --backfill
    python scripts/migrate_goal_key.py --backfill --commit
    python scripts/migrate_goal_key.py --rekey
    python scripts/migrate_goal_key.py --rekey --commit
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

DATASET = "goals"
SIDE_TABLES = ("board_row_edits", "board_row_history")


def canon(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def text_of(value) -> str:
    return str(value if value is not None else "").strip()


def load_rows(cur, dataset: str) -> list[dict]:
    cur.execute(
        "SELECT `id`, `row_key`, `payload` FROM `board_dataset_rows` "
        "WHERE `dataset` = %s AND `deleted_at` IS NULL ORDER BY `row_index`, `id`",
        (dataset,),
    )
    rows = []
    for record in cur.fetchall():
        payload = record["payload"]
        if isinstance(payload, (str, bytes, bytearray)):
            payload = json.loads(payload)
        rows.append({"id": record["id"], "row_key": record["row_key"], "payload": payload})
    return rows


def save_snapshot(rows: list[dict], actor: str, label: str) -> int | None:
    payloads = [row["payload"] for row in rows]
    text = json.dumps(payloads, ensure_ascii=False)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if engine.latest_snapshot_hash(DATASET) == digest:
        print("  内容与最近一份快照一致，不重复存。")
        return None
    return engine.save_file(
        "snapshot", f"{label}前快照_{DATASET}.json", dataset=DATASET,
        content_text=text, content_xlsx=None, row_count=len(payloads),
        created_by=actor, created_by_name="migrate_goal_key", content_hash=digest)


# ---------- 第一步：回填 ----------

def plan_backfill(rows: list[dict], projects: dict[str, dict]) -> tuple[list[dict], list[str]]:
    """算出每行回填之后的 payload，并把所有不该继续的理由收集齐。"""
    planned: list[dict] = []
    problems: list[str] = []
    for row in rows:
        payload = dict(row["payload"])
        goal, src = text_of(payload.get("goal")), text_of(payload.get("srcGoal"))
        if not goal:
            if not src:
                problems.append(f"{row['row_key']}：年度目标与源表目标值都是空的，回填不出名字")
            payload["goal"] = src
        project = projects.get(text_of(payload.get("code")))
        sub_before = text_of(payload.get("sub"))
        sub_after = text_of(project.get("sub")) if project is not None else ""
        if sub_after and sub_after != sub_before:
            payload["sub"] = sub_after
        planned.append({
            "id": row["id"],
            "row_key": row["row_key"],
            "payload": payload,
            "filled_goal": not goal and bool(src),
            "fixed_sub": bool(sub_after) and sub_after != sub_before,
            "sub_before": sub_before,
            "sub_after": sub_after,
            "changed": canon(payload) != canon(row["payload"]),
        })
    return planned, problems


# ---------- 第二步：删列 + 换主键 ----------

def plan_rekey(rows: list[dict]) -> tuple[list[dict], list[str]]:
    dataset = DATASETS_BY_NAME[DATASET]
    planned: list[dict] = []
    problems: list[str] = []
    seen: dict[str, str] = {}
    for index, row in enumerate(rows):
        payload = {k: v for k, v in row["payload"].items() if k != "srcGoal"}
        if not text_of(payload.get("code")):
            problems.append(f"{row['row_key']}：项目代码是空的，拼不出主键")
        if not text_of(payload.get("goal")):
            problems.append(f"{row['row_key']}：年度目标是空的——先跑 --backfill")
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


def load_side_rows(cur) -> dict[str, list[tuple[int, str]]]:
    """覆盖层与留痕里挂着这张底单的行。只迁基线不迁它们，它们就成了孤儿。"""
    out: dict[str, list[tuple[int, str]]] = {}
    for table in SIDE_TABLES:
        cur.execute(
            f"SELECT `id`, `row_key` FROM `{table}` WHERE `dataset` = %s ORDER BY `id`",
            (DATASET,),
        )
        out[table] = [(r["id"], r["row_key"]) for r in cur.fetchall()]
    return out


def run_backfill(rows, projects, args) -> None:
    planned, problems = plan_backfill(rows, projects)
    filled = [i for i in planned if i["filled_goal"]]
    fixed = [i for i in planned if i["fixed_sub"]]
    changed = [i for i in planned if i["changed"]]
    new_names = sorted({text_of(i["payload"].get("goal")) for i in filled})

    print(f"{DATASET}：共 {len(planned)} 行，其中 {len(changed)} 行需要改写")
    print(f"  年度目标为空、用源表目标值回填：{len(filled)} 行，新增 {len(new_names)} 种目标名")
    for name in new_names:
        print(f"    - {name}")
    print(f"  子类与所属项目不一致、对齐到项目主数据：{len(fixed)} 行")
    for item in fixed:
        print(f"    - {item['row_key']}：{item['sub_before']} → {item['sub_after']}")

    if problems:
        print(f"\n发现 {len(problems)} 个问题，未写库：")
        for line in problems:
            print(f"  - {line}")
        raise SystemExit(1)
    if not args.commit:
        print(f"\n预检通过，未写库。加 --commit 改写这 {len(changed)} 行。")
        return

    print("\n存覆盖前快照…")
    file_id = save_snapshot(rows, args.actor, "回填年度目标名")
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

    stored = dict(engine.fetch_dataset_rows_with_keys([DATASET])[DATASET])
    bad = [f"{i['row_key']}：回读不到" for i in planned if i["row_key"] not in stored]
    bad += [f"{i['row_key']}：内容和写入的不一致"
            for i in planned
            if i["row_key"] in stored and canon(stored[i["row_key"]]) != canon(i["payload"])]
    print(f"\n回填完成：写入 {len(changed)} 行，回读 {len(stored)} 行，"
          f"{'逐行一致' if not bad else '不一致'}")
    if bad:
        for line in bad[:20]:
            print(f"  - {line}")
        raise SystemExit("回读核对不一致，请用快照回退后再排查。")


def run_rekey(rows, side, args) -> None:
    planned, problems = plan_rekey(rows)
    migrated = [i for i in planned if i["old_key"] != i["new_key"]]
    mapping = {i["old_key"]: i["new_key"] for i in planned}

    # 覆盖层 / 留痕里映射不中的行：迁完就成了孤儿，必须在写之前问清楚。
    orphans = []
    for table, records in side.items():
        for _id, key in records:
            if key not in mapping:
                orphans.append(f"{table} 的 {key} 在基线里找不到对应行")

    print(f"{DATASET}：基线 {len(planned)} 行，其中主键需要改写 {len(migrated)} 行")
    for table in SIDE_TABLES:
        print(f"  {table:<20}{len(side.get(table, [])):>4} 行待改写")
    print("\n前 8 行的主键映射：")
    for item in planned[:8]:
        mark = "" if item["old_key"] != item["new_key"] else "  （不变）"
        print(f"  {item['old_key']}  →  {item['new_key']}{mark}")

    problems.extend(orphans)
    if problems:
        print(f"\n发现 {len(problems)} 个问题，未写库：")
        for line in problems[:30]:
            print(f"  - {line}")
        raise SystemExit(1)
    if not args.commit:
        print("\n预检通过，未写库。加 --commit 执行迁移。")
        return

    print("\n存覆盖前快照…")
    file_id = save_snapshot(rows, args.actor, "换主键")
    if file_id:
        print(f"  快照 id = {file_id}（回退：python scripts/restore_snapshot.py --id {file_id}）")

    # 三张表在同一个事务里改写。分开提交的话，中间失败就是基线换了新键、
    # 覆盖层还指着旧键，两边都读不出来，而且没有单独的回退路径。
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
            for table, records in side.items():
                for row_id, key in records:
                    cur.execute(
                        f"UPDATE `{table}` SET `row_key` = %s WHERE `id` = %s AND `dataset` = %s",
                        (mapping[key], row_id, DATASET),
                    )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    # 回读核对三张表：基线逐行比内容，两张附属表看「还剩几行指着旧键」。
    bad = []
    stored = dict(engine.fetch_dataset_rows_with_keys([DATASET])[DATASET])
    if len(stored) != len(planned):
        bad.append(f"基线行数对不上：写前 {len(planned)}，回读 {len(stored)}")
    for item in planned:
        actual = stored.get(item["new_key"])
        if actual is None:
            bad.append(f"{item['new_key']}：回读不到这一行")
        elif canon(actual) != canon(item["payload"]):
            bad.append(f"{item['new_key']}：内容和写入的不一致")
        elif "srcGoal" in actual:
            bad.append(f"{item['new_key']}：srcGoal 还在")

    conn = engine.get_conn()
    counts = {}
    try:
        with conn.cursor() as cur:
            after = load_side_rows(cur)
    finally:
        conn.close()
    fresh = set(mapping.values())
    for table, records in after.items():
        stale = [key for _id, key in records if key not in fresh]
        counts[table] = (len(records), len(stale))
        if stale:
            bad.append(f"{table} 还有 {len(stale)} 行指着旧主键：{stale[:5]}")

    print(f"\n{'表':<22}{'写入':>6}{'回读':>6}  结果")
    print(f"{'board_dataset_rows':<22}{len(planned):>6}{len(stored):>6}  "
          f"{'OK' if len(stored) == len(planned) else '不一致'}")
    for table in SIDE_TABLES:
        total, stale = counts.get(table, (0, 0))
        print(f"{table:<22}{len(side.get(table, [])):>6}{total:>6}  "
              f"{'OK' if not stale else str(stale) + ' 行是孤儿'}")
    if bad:
        for line in bad[:20]:
            print(f"  - {line}")
        raise SystemExit("迁移后回读核对不一致，请用快照回退后再排查。")
    print("迁移完成，三张表回读核对一致。")


def main() -> None:
    parser = argparse.ArgumentParser(description="年度目标底单：删源表目标值、换主键")
    parser.add_argument("--backfill", action="store_true", help="第一步：goal 回填 + sub 对齐")
    parser.add_argument("--rekey", action="store_true", help="第二步：删 srcGoal、改 row_key")
    parser.add_argument("--commit", action="store_true", help="实际写库；不加则只预检")
    parser.add_argument("--actor", default="migrate_goal_key", help="写入操作人标识")
    args = parser.parse_args()
    if args.backfill == args.rekey:
        raise SystemExit("--backfill 与 --rekey 二选一，且顺序不能反（先回填，再换主键）。")

    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            rows = load_rows(cur, DATASET)
            projects = {text_of(r["payload"].get("code")): r["payload"]
                        for r in load_rows(cur, "projects")}
            side = load_side_rows(cur) if args.rekey else {}
    finally:
        conn.close()
    if not rows:
        raise SystemExit(f"库里没有 {DATASET} 的行，无事可做。")

    if args.backfill:
        run_backfill(rows, projects, args)
    else:
        run_rekey(rows, side, args)


if __name__ == "__main__":
    main()
