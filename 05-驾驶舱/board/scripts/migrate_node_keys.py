# -*- coding: utf-8 -*-
"""把关键节点底单的主键从「行序号」换成 ``项目代码|节点序号``。

装载时 nodes 没有主键字段，265 行的 row_key 是 ``#0``…``#264``，也就是**导入时的行序**。
这在只读的时候没问题，一旦开放新增就散架：在 IF145 的第 2 个节点后面插一行，它拿到
``#265`` 排在最后，而「按 seq 排序后第 3 行」从此指向的是另一条记录——改的是 A 行、
写进去的是 B 行，页面上完全看不出来。

顺带把 seq 从浮点归一成整数。库里存的是 ``1.0``（装载时从 Excel 读出来就是浮点），
而新增一行填 1 得到的是整数：``row_key_for`` 用 ``str(值)`` 拼主键，两者会拼出
``X|1.0`` 和 ``X|1`` 两个不同的主键——同一个节点建得出两行，而且互相看不见。

默认只看不写。确认无误后加 --commit，覆盖前自动存快照，回退用 restore_snapshot.py。

    python scripts/migrate_node_keys.py
    python scripts/migrate_node_keys.py --commit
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

DATASET = "nodes"


def canon(payload: dict) -> str:
    """比 payload 必须比序列化后的文本，不能直接比 dict。

    ``{"seq": 1} == {"seq": 1.0}`` 在 Python 里是 **True**（1 == 1.0），而这两者存进
    JSON 列是 ``1`` 和 ``1.0`` 两个不同的值，拼出来的主键也是 ``X|1`` 和 ``X|1.0``
    两个不同的主键。用 dict 比，这次迁移要改的那一项恰好是比不出来的那一项：
    预检会报「0 行需要改写」，迁完的回读核对会全绿——两处都在说谎。
    """
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def normalized(payload: dict) -> dict:
    """seq 浮点 → 整数；其余原样。不是整数的浮点保持不动，让下面的校验拦下来。"""
    seq = payload.get("seq")
    if isinstance(seq, float) and seq == int(seq):
        out = dict(payload)
        out["seq"] = int(seq)
        return out
    return payload


def load_rows(cur) -> list[dict]:
    cur.execute(
        "SELECT `id`, `row_key`, `row_index`, `payload` FROM `board_dataset_rows` "
        "WHERE `dataset` = %s ORDER BY `row_index`, `id`",
        (DATASET,),
    )
    rows = []
    for record in cur.fetchall():
        payload = record["payload"]
        if isinstance(payload, (str, bytes, bytearray)):
            payload = json.loads(payload)
        rows.append({
            "id": record["id"],
            "old_key": record["row_key"],
            "row_index": record["row_index"],
            "payload": payload,
        })
    return rows


def plan(rows: list[dict]) -> tuple[list[dict], list[str]]:
    """算出每行的新主键与新 payload，并把所有不该继续的理由收集齐。

    一次把问题列全，而不是遇到第一个就退出：这个脚本要跑在生产库上，来回试错
    一次比一次慢，而且每次都得重看一遍前面的输出。
    """
    dataset = DATASETS_BY_NAME[DATASET]
    planned: list[dict] = []
    problems: list[str] = []
    seen: dict[str, str] = {}
    for index, row in enumerate(rows):
        payload = normalized(row["payload"])
        code = str(payload.get("code") or "").strip()
        seq = payload.get("seq")
        if not code:
            problems.append(f"{row['old_key']}：项目代码是空的，拼不出主键")
        if not isinstance(seq, int) or isinstance(seq, bool) or seq < 1:
            problems.append(f"{row['old_key']}（{code}）：节点序号是 {seq!r}，要求 ≥1 的整数")
        new_key = row_key_for(dataset, payload, index)
        if new_key.startswith("#"):
            # row_key_for 在主键字段全空时会退回行序号。真退回了说明上面两条已经报过，
            # 但这里必须再挡一次：让它带着 # 开头的主键落库，等于这次迁移白做。
            problems.append(f"{row['old_key']}：主键字段取不到值，退回了行序号 {new_key}")
        if new_key in seen:
            problems.append(f"主键冲突 {new_key}：{seen[new_key]} 和 {row['old_key']} 撞在一起")
        else:
            seen[new_key] = row["old_key"]
        planned.append({
            "id": row["id"],
            "old_key": row["old_key"],
            "new_key": new_key,
            "payload": payload,
            "payload_changed": canon(payload) != canon(row["payload"]),
        })
    return planned, problems


def check_orphans(cur) -> list[str]:
    """覆盖层和历史表也按 (dataset, row_key) 寻址，迁了基线不迁它们就成了孤儿。

    实测这两张表里 nodes 一行都没有（它本来就不可编辑）。真有了就停下来，
    不猜该怎么搬——搬错一条等于把某个人的编辑记到别的节点上。
    """
    problems = []
    for table in ("board_row_edits", "board_row_history"):
        cur.execute(f"SELECT COUNT(*) AS `n` FROM `{table}` WHERE `dataset` = %s", (DATASET,))
        count = int(cur.fetchone()["n"])
        if count:
            problems.append(f"{table} 里还有 {count} 行 nodes 记录，需要一起迁，本脚本没实现")
    return problems


def save_snapshot(rows: list[dict], actor: str) -> int | None:
    """覆盖前快照，和整表导入存的是同一种（kind='snapshot'），可用 restore_snapshot.py 回退。"""
    payloads = [row["payload"] for row in rows]
    text = json.dumps(payloads, ensure_ascii=False)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if engine.latest_snapshot_hash(DATASET) == digest:
        print("  内容与最近一份快照一致，不重复存。")
        return None
    return engine.save_file(
        "snapshot",
        f"主键迁移前快照_{DATASET}.json",
        dataset=DATASET,
        content_text=text,
        content_xlsx=None,
        row_count=len(payloads),
        created_by=actor,
        created_by_name="migrate_node_keys",
        content_hash=digest,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="关键节点底单主键迁移：行序号 → 项目代码|节点序号")
    parser.add_argument("--commit", action="store_true", help="实际写库；不加则只预检")
    parser.add_argument("--actor", default="migrate_node_keys", help="写入操作人标识")
    args = parser.parse_args()

    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            rows = load_rows(cur)
            problems = check_orphans(cur)
    finally:
        conn.close()

    if not rows:
        raise SystemExit(f"库里没有 {DATASET} 的行，无事可做。")

    planned, plan_problems = plan(rows)
    problems.extend(plan_problems)

    migrated = [item for item in planned if item["old_key"] != item["new_key"]]
    retyped = [item for item in planned if item["payload_changed"]]
    print(f"{DATASET}：共 {len(planned)} 行")
    print(f"  主键需要改写：{len(migrated)} 行")
    print(f"  payload 需要改写（seq 浮点→整数）：{len(retyped)} 行")
    print(f"  已经是目标主键、无需改动：{len(planned) - len(migrated)} 行")
    print("\n前 8 行的主键映射：")
    for item in planned[:8]:
        mark = "" if item["old_key"] != item["new_key"] else "  （不变）"
        print(f"  {item['old_key']:>8}  →  {item['new_key']}{mark}")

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

    print("开始迁移…")
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            for item in planned:
                if item["old_key"] == item["new_key"] and not item["payload_changed"]:
                    continue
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

    # 回读核对：不看「更新了几行」，直接按新主键把每一行捞回来逐字段比对。
    # 影响面最大的失败模式是「主键写对了、payload 串行了」，行数核对看不出来。
    stored = {key: row for key, row in engine.fetch_dataset_rows_with_keys([DATASET])[DATASET]}
    bad = []
    if len(stored) != len(planned):
        bad.append(f"行数对不上：写前 {len(planned)}，回读 {len(stored)}")
    for item in planned:
        actual = stored.get(item["new_key"])
        if actual is None:
            bad.append(f"{item['new_key']}：回读不到这一行")
            continue
        if canon(actual) != canon(item["payload"]):
            bad.append(f"{item['new_key']}：内容和写入的不一致")
        # 单独再验一次 seq 的类型。这次迁移的全部意义就在这一个字段上，而它一旦
        # 回来的是 1.0，上面那行按文本比已经能抓到——但写死一条，别指望读者去推。
        if type(actual.get("seq")) is not int:
            bad.append(f"{item['new_key']}：回读的节点序号是 {actual.get('seq')!r}，不是整数")
    print(f"\n{'底单':<10}{'写入':>8}{'回读':>8}  结果")
    print(f"{DATASET:<10}{len(planned):>8}{len(stored):>8}  {'OK' if not bad else '不一致'}")
    if bad:
        for line in bad[:20]:
            print(f"  - {line}")
        raise SystemExit("迁移后回读核对不一致，请用快照回退后再排查。")
    print("迁移完成，回读核对逐行一致。")


if __name__ == "__main__":
    main()
