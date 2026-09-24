# -*- coding: utf-8 -*-
"""把 2026-09-24 那次导入丢掉的「问题处理优先级」从留档里捞回来。

起因：`board.html` 的 `NUMF` 是一张「哪些列按数字解析」的表，**只按字段名索引、不分底单**。
里面的 `prio: 1` 本来是给项目主数据的优先度名次（整数）用的，而问题闭环的 `prio` 是
「高 / 中 / 低」。CSV 解析时走 `num('高')` → `null`。

那次导入把 issues 从 50 行合并成 76 行：老的 50 行靠「空值不覆盖已有值」躲过去了，
**新增的 26 行优先级全落空**。原始 CSV 里这 76 行的优先级一个不缺。

本脚本按「项目代码 + 问题类别 + 问题描述」（就是导入合并用的那把键）从留档文件里回填，
只写 `prio` 一个字段，只写当前为空的行。

默认只看不写。确认无误后加 --commit，覆盖前自动存快照，回退用 restore_snapshot.py。

    python scripts/repair_issue_prio.py --file-id 104
    python scripts/repair_issue_prio.py --file-id 104 --commit
"""
from __future__ import annotations

import argparse
import csv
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

DATASET = "issues"
FIELD = "prio"
ALLOWED = ("高", "中", "低")

# 留档文件里的表头。列名 2026-09-24 之后会改（见 fix-issue-ledger-defects），
# 所以新旧两套都认——这个脚本读的是历史文件，只能按它当时的表头找。
HEADERS = {
    "code": ("项目代码", "项目"),
    "cat": ("问题类别", "类别"),
    "desc": ("问题描述",),
    "prio": ("问题处理优先级", "优先级"),
}


def text_of(value) -> str:
    return str(value if value is not None else "").strip()


def key_of(code: str, cat: str, desc: str) -> str:
    """和导入合并用的是同一把键：项目代码 + 问题类别 + 问题描述。"""
    return "|".join((text_of(code), text_of(cat), text_of(desc)))


def load_archive(file_id: int) -> tuple[dict[str, str], dict[str, list[tuple[str, str]]]]:
    """留档的 CSV → ({合并键: 优先级}, {问题描述: [(类别, 优先级)]})。只收「高/中/低」。

    第二份是给按描述回退用的：导入之后有人在页面上改过「问题类别」（CSV 里那些
    「立项Skill」「AI智能体」不在值域里，被改成了合法值），合并键里含类别，就配不上了。
    """
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `filename`, `content_text` FROM `board_files` "
                        "WHERE `id` = %s AND `kind` = 'import' AND `dataset` = %s",
                        (file_id, DATASET))
            found = cur.fetchone()
    finally:
        conn.close()
    if not found:
        raise SystemExit(f"留档里没有 id={file_id} 的 {DATASET} 导入文件。"
                         f"用 restore_snapshot.py --list 看看有哪些。")
    print(f"留档文件：{found['filename']}")
    rows = list(csv.reader(io.StringIO(found["content_text"])))
    if not rows:
        raise SystemExit("留档文件是空的。")

    header = [text_of(h) for h in rows[0]]
    index: dict[str, int] = {}
    for field, names in HEADERS.items():
        for name in names:
            if name in header:
                index[field] = header.index(name)
                break
        else:
            raise SystemExit(f"留档文件的表头里找不到「{names[0]}」，认得的表头：{header[:12]}")

    out: dict[str, str] = {}
    by_desc: dict[str, list[tuple[str, str]]] = {}
    for row in rows[1:]:
        if len(row) <= max(index.values()):
            continue
        value = text_of(row[index["prio"]])
        if value not in ALLOWED:
            continue
        key = key_of(row[index["code"]], row[index["cat"]], row[index["desc"]])
        if key.strip("|"):
            out[key] = value
        desc = text_of(row[index["desc"]])
        if desc:
            by_desc.setdefault(desc, []).append((text_of(row[index["cat"]]), value))
    return out, by_desc


def plan(stored, archive, by_desc, desc_fallback: bool) -> tuple[dict, list[str], list[str]]:
    """{row_key: {'prio': 值}}，外加按描述回退的说明与对不上的说明。只碰当前为空的行。

    按合并键（项目代码 + 问题类别 + 问题描述）配。配不上的默认**不猜**，原样留空。

    ``desc_fallback`` 打开后才回退到「问题描述」单字段匹配，且仅当该描述在留档与底单里
    **各自都只出现一次**。默认关着：2026-09-24 那批里有 7 行是导入后有人在页面上改过类别
    才失配的，当事人确认这几行不要回填——猜得对不对是一回事，替人做主是另一回事。
    """
    updates: dict[str, dict] = {}
    fallback: list[str] = []
    notes: list[str] = []
    seen_desc: dict[str, int] = {}
    for _key, row in stored:
        d = text_of(row.get("desc"))
        if d:
            seen_desc[d] = seen_desc.get(d, 0) + 1
    for row_key, row in stored:
        if text_of(row.get(FIELD)):
            continue
        key = key_of(row.get("code"), row.get("cat"), row.get("desc"))
        value = archive.get(key)
        if value is not None:
            updates[row_key] = {FIELD: value}
            continue
        desc = text_of(row.get("desc"))
        hits = by_desc.get(desc) or []
        if desc_fallback and desc and len(hits) == 1 and seen_desc.get(desc) == 1:
            csv_cat, value = hits[0]
            updates[row_key] = {FIELD: value}
            fallback.append(f"{row_key}  {value}  类别 留档「{csv_cat}」→ 现在「"
                            f"{text_of(row.get('cat'))}」  {desc[:24]}")
            continue
        why = ""
        if len(hits) == 1 and not desc_fallback:
            why = f"；描述能对上留档（那边写的是「{hits[0][0]}」/{hits[0][1]}），加 --desc-fallback 才回填"
        elif len(hits) > 1:
            why = f"；描述在留档里出现 {len(hits)} 次，不猜"
        notes.append(f"{row_key}：按合并键配不上（{text_of(row.get('cat'))} / {desc[:20]}）" + why)
    return updates, fallback, notes


def save_snapshot(stored: list[tuple[str, dict]], actor: str) -> int | None:
    payloads = [row for _key, row in stored]
    text = json.dumps(payloads, ensure_ascii=False)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if engine.latest_snapshot_hash(DATASET) == digest:
        print("  内容与最近一份快照一致，不重复存。")
        return None
    return engine.save_file(
        "snapshot", f"回填优先级前快照_{DATASET}.json", dataset=DATASET,
        content_text=text, content_xlsx=None, row_count=len(payloads),
        created_by=actor, created_by_name="repair_issue_prio", content_hash=digest)


def main() -> None:
    parser = argparse.ArgumentParser(description="从导入留档里回填问题闭环的优先级")
    parser.add_argument("--file-id", type=int, default=104, help="board_files 里那条导入留档的 id")
    parser.add_argument("--commit", action="store_true", help="实际写库；不加则只预检")
    parser.add_argument("--desc-fallback", action="store_true",
                        help="合并键配不上时，退回按「问题描述」单字段匹配（默认关闭，不猜）")
    parser.add_argument("--actor", default="repair_issue_prio", help="写入操作人标识")
    args = parser.parse_args()

    archive, by_desc = load_archive(args.file_id)
    stored = engine.fetch_dataset_rows_with_keys([DATASET])[DATASET]
    blank = [k for k, r in stored if not text_of(r.get(FIELD))]
    updates, fallback, notes = plan(stored, archive, by_desc, args.desc_fallback)

    print(f"{DATASET}：共 {len(stored)} 行，其中优先级为空 {len(blank)} 行")
    print(f"留档里可用的优先级：{len(archive)} 条")
    print(f"能配上、待回填：{len(updates)} 行（其中按合并键 {len(updates) - len(fallback)} 行，"
          f"按问题描述回退 {len(fallback)} 行）")
    if fallback:
        # 这几行的类别在导入之后被人改过，合并键配不上。描述一字不差且唯一才认。
        print(f"  按描述回退的（{len(fallback)} 行，类别被改过，请过目）：")
        for line in fallback:
            print(f"    - {line}")
    if notes:
        print(f"  配不上、保持为空（{len(notes)} 行）：")
        for line in notes[:12]:
            print(f"    - {line}")

    if updates:
        print("\n待回填的行：")
        by_key = dict(stored)
        for row_key, patch in list(updates.items())[:30]:
            row = by_key.get(row_key) or {}
            print(f"  {row_key:<6}{patch[FIELD]:<3}{text_of(row.get('cat')):<14}"
                  f"{text_of(row.get('desc'))[:24]}")

    if not args.commit:
        print(f"\n预检完成，未写库。加 --commit 回填这 {len(updates)} 行。")
        return
    if not updates:
        print("\n没有要回填的行，不写库。")
        return

    print("\n存覆盖前快照…")
    file_id = save_snapshot(stored, args.actor)
    if file_id:
        print(f"  快照 id = {file_id}（回退：python scripts/restore_snapshot.py --id {file_id}）")

    written = engine.merge_payload_fields(DATASET, updates, actor=args.actor)
    print(f"写入 {written} 行。")

    # 回读核对：不看「写了几行」，按行比对每一个值，并确认没有连带改动。
    after = dict(engine.fetch_dataset_rows_with_keys([DATASET])[DATASET])
    bad = []
    for row_key, patch in updates.items():
        row = after.get(row_key)
        if row is None:
            bad.append(f"{row_key}：回读不到这一行")
        elif text_of(row.get(FIELD)) != patch[FIELD]:
            bad.append(f"{row_key}：回读到 {row.get(FIELD)!r}，写入的是 {patch[FIELD]!r}")
    still_blank = [k for k, r in after.items() if not text_of(r.get(FIELD))]
    print(f"\n回读：{len(after)} 行，优先级仍为空 {len(still_blank)} 行"
          f"（配不上留档的那 {len(notes)} 行本就该留空）")
    if len(still_blank) != len(notes):
        bad.append(f"仍为空的行数 {len(still_blank)} 与配不上的行数 {len(notes)} 对不上")
    if bad:
        for line in bad[:20]:
            print(f"  - {line}")
        raise SystemExit("回读核对不一致，请用快照回退后再排查。")
    print("回填完成，回读核对逐行一致。")


if __name__ == "__main__":
    main()
