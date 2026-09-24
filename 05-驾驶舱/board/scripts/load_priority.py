# -*- coding: utf-8 -*-
"""把《化学药物研究所研发优先顺序表》导入项目主数据的优先度五列。

源表四张 sheet，互斥，一个项目代码只出现在一张里：

    制剂（待）已申报（整合）    → prioCat=（待）已申报
    制剂研发阶段                → prioCat=在研
    原料药、辅料（待）已申报    → prioCat=（待）已申报
    原料药、辅料研发阶段        → prioCat=在研

写入的两列：

    prio        名次（整数）。A 列写的是文字（「待找到兴趣客户后再启动」）时留空
    prioCat     排序类别，见上

A 列认不出数字的那些**不落库**，在预检末尾汇总上报——2026-09-24 删掉 prioRaw
之后没有承接原文的列了，静默丢弃等于那个项目在页面上「没名次也没解释」。
源表 D 列（中国市场排序）本次起不再读取。

**按字段合并，不是整表替换**：只碰这两列，项目的其余信息一个字不动。

默认只看不写。确认无误后加 --commit，覆盖前自动存快照，回退用 restore_snapshot.py。

    python scripts/load_priority.py
    python scripts/load_priority.py --commit
    python scripts/load_priority.py --commit --clear-missing   # 连带清掉不在这份文件里的旧名次
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from data import projects as project_rules  # noqa: E402
from db import engine  # noqa: E402

DATASET = "projects"
PRIO_FIELDS = ("prio", "prioCat")
DEFAULT_FILE = (ROOT.parents[1] / "assets" /
                "化学药物研究所研发优先顺序表-立项管理部-2026.9.20-发布群组.xlsx")

# 代码映射与别名表在 data/projects.py：优先顺序表和纠偏表用的是同一份，
# 两个脚本各抄一份的话，补了一个忘了另一个，那个项目就在另一张报表上凭空消失。
ALIASES = project_rules.SOURCE_CODE_ALIASES

def classify(title: str) -> str | None:
    """按表名里的关键词判类别，不按 sheet 顺序、也不按全名。

    2026-09 那版的表名带了 -1 ~ -4 的后缀、还有结尾空格（'制剂研发阶段-2 '），
    上一版没有。按全名匹配的话，下次发布改个后缀这个脚本就一行都读不出来，
    而且不报错——只会说「四张表一张也没认出来」。
    """
    text = (title or "").replace(" ", "")
    big = "制剂" if text.startswith("制剂") else ("原料药" if "原料药" in text or "辅料" in text else None)
    if big is None:
        return None
    if "已申报" in text:
        return "（待）已申报"
    if "研发阶段" in text:
        return "在研"
    return None


def first_data_row(ws) -> int:
    """跳过表头。前三张表是两行合并表头，第四张只有一行——按内容判，不写死行号。"""
    for index, row in enumerate(ws.iter_rows(min_row=1, max_row=6, values_only=True), 1):
        code = str(row[1] or "").strip() if len(row) > 1 else ""
        if code and code not in ("项目代码", "产品代码"):
            return index
    return 3


def as_rank(value) -> tuple[int | None, str]:
    """A 列 → (名次, 原文)。认不出数字就只回原文，不猜一个名次。

    原文不再落库，由调用方收进上报清单，见模块开头。
    """
    if value is None:
        return None, ""
    text = str(value).strip()
    if not text:
        return None, ""
    if isinstance(value, (int, float)) and float(value) == int(value):
        return int(value), ""
    if re.fullmatch(r"\d{1,3}", text):
        return int(text), ""
    return None, text


def resolve(raw: str, known: set[str]) -> list[str]:
    """源表里的一个代码 → 库里的 0~n 个项目代码。规则见 projects.resolve_source_code。"""
    return project_rules.resolve_source_code(raw, known)


def _better(existing: dict, incoming: dict) -> dict:
    """同一个库内项目被源表两行命中时，取名次靠前的那个。

    只有 CR287 / CA288 走到这里：源表两行（名次 2 和 6），库里是一个合并项目。
    取 6 的话，这个项目在看板上会排到它实际优先级之后。
    """
    old, new = existing.get("prio"), incoming.get("prio")
    if old is None:
        return incoming
    if new is None or new >= old:
        return existing
    return incoming


def read_sheets(path: Path) -> tuple[dict[str, dict], list[str], list[str], list[str]]:
    """读四张表 → {源表代码: 两列}，外加告警、未识别的表名、名次是文字的那些。"""
    import openpyxl

    workbook = openpyxl.load_workbook(path, data_only=True)
    parsed: dict[str, dict] = {}
    notes: list[str] = []
    unknown: list[str] = []
    texted: list[str] = []
    for sheet in workbook.worksheets:
        category = classify(sheet.title)
        if category is None:
            unknown.append(sheet.title)
            continue
        start = first_data_row(sheet)
        count = 0
        for row in sheet.iter_rows(min_row=start, values_only=True):
            code = str(row[1] or "").strip() if len(row) > 1 else ""
            if not code:
                continue
            rank, rank_raw = as_rank(row[0] if row else None)
            if rank is None and rank_raw:
                texted.append(f"{code}（{sheet.title.strip()}）：{rank_raw}")
            parsed[code] = {"prio": rank, "prioCat": category, "_sheet": sheet.title}
            count += 1
        notes.append(f"{sheet.title.strip()}：{count} 行（{category}，数据从第 {start} 行起）")
    return parsed, notes, unknown, texted


def plan(parsed: dict[str, dict], stored: dict[str, dict]) -> tuple[dict, list[str], list[str]]:
    """源表 → {库内项目代码: 要写的五列}，外加对不上的源表代码、冲突说明。"""
    known = set(stored)
    wanted: dict[str, dict] = {}
    unmatched: list[str] = []
    notes: list[str] = []
    for raw_code, values in parsed.items():
        targets = resolve(raw_code, known)
        if not targets:
            unmatched.append(raw_code)
            continue
        patch = {field: values[field] for field in PRIO_FIELDS}
        for code in targets:
            if code in wanted and wanted[code] != patch:
                kept = _better(wanted[code], patch)
                notes.append(
                    f"{code} 被源表两行命中（名次 {wanted[code]['prio']} 与 {patch['prio']}），"
                    f"取 {kept['prio']}")
                wanted[code] = kept
            else:
                wanted[code] = patch
    return wanted, unmatched, notes


def diff(wanted: dict[str, dict], stored: dict[str, dict]) -> dict[str, dict]:
    """只留真的有变化的行。merge_payload_fields 自己也会跳过无变化的行，
    但预检要能说出「这次动几行」，不能等写完再数。"""
    changed = {}
    for code, patch in wanted.items():
        before = stored.get(code) or {}
        if any(before.get(field) != patch[field] for field in PRIO_FIELDS):
            changed[code] = patch
    return changed


def save_snapshot(stored: dict[str, dict], actor: str) -> int | None:
    rows = list(stored.values())
    text = json.dumps(rows, ensure_ascii=False)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if engine.latest_snapshot_hash(DATASET) == digest:
        print("  内容与最近一份快照一致，不重复存。")
        return None
    return engine.save_file(
        "snapshot", f"写优先度前快照_{DATASET}.json", dataset=DATASET,
        content_text=text, content_xlsx=None, row_count=len(rows),
        created_by=actor, created_by_name="load_priority", content_hash=digest)


def main() -> None:
    parser = argparse.ArgumentParser(description="导入项目优先度排序")
    parser.add_argument("--file", default=str(DEFAULT_FILE), help="优先顺序表 xlsx 路径")
    parser.add_argument("--commit", action="store_true", help="实际写库；不加则只预检")
    parser.add_argument("--clear-missing", action="store_true",
                        help="把不在这份文件里的项目的优先度清空（换季度发布时用）")
    parser.add_argument("--actor", default="load_priority", help="写入操作人标识")
    args = parser.parse_args()

    path = Path(args.file)
    if not path.exists():
        raise SystemExit(f"找不到优先顺序表：{path}")

    parsed, sheet_notes, unknown, texted = read_sheets(path)
    print(f"源文件：{path.name}")
    for line in sheet_notes:
        print(f"  {line}")
    if unknown:
        print(f"  认不出类别、已跳过的表：{'、'.join(unknown)}")
    if texted:
        # 名次列写的是文字。不落库，但必须报出来——静默丢弃的话，这个项目在看板上
        # 就是「没名次、也没有任何解释」，没人知道源表其实写了话。
        print(f"  名次列写的是文字、本次不落库（{len(texted)} 个）：")
        for line in texted:
            print(f"    - {line}")
    if not parsed:
        raise SystemExit("一张表都没读出来。表名的关键词可能改了，见 classify()。")

    stored = dict(engine.fetch_dataset_rows_with_keys([DATASET]).get(DATASET, []))
    wanted, unmatched, conflict_notes = plan(parsed, stored)
    changed = diff(wanted, stored)
    missing = sorted(set(stored) - set(wanted))
    stale = [code for code in missing
             if any((stored[code] or {}).get(field) not in (None, "") for field in PRIO_FIELDS)]

    print(f"\n源表 {len(parsed)} 行 → 命中库里 {len(wanted)} 个项目，"
          f"其中 {len(changed)} 个的值需要改写")
    if conflict_notes:
        print("  合并说明：")
        for line in conflict_notes:
            print(f"    - {line}")
    if unmatched:
        print(f"  源表里有、库里没有这个项目（已跳过，{len(unmatched)} 个）：{'、'.join(sorted(unmatched))}")
    print(f"  库里 {len(stored)} 个项目中，这份文件没有覆盖到 {len(missing)} 个：{'、'.join(missing)}")
    if stale:
        action = "会被清空" if args.clear_missing else "保持原样（要清空加 --clear-missing）"
        print(f"  其中 {len(stale)} 个身上还留着上一版的优先度，本次{action}：{'、'.join(stale)}")

    print("\n前 8 条将写入的值：")
    print(f"  {'项目代码':<20}{'名次':>5}  类别")
    for code in sorted(changed, key=lambda c: (changed[c]["prio"] is None, changed[c]["prio"] or 0))[:8]:
        patch = changed[code]
        print(f"  {code:<20}{patch['prio'] if patch['prio'] is not None else '—':>5}  "
              f"{patch['prioCat']}")

    updates = dict(changed)
    if args.clear_missing:
        blank = {field: None for field in PRIO_FIELDS}
        for code in stale:
            updates[code] = blank

    if not args.commit:
        print(f"\n预检完成，未写库。加 --commit 写入这 {len(updates)} 行。")
        return

    print("\n存覆盖前快照…")
    file_id = save_snapshot(stored, args.actor)
    if file_id:
        print(f"  快照 id = {file_id}（回退：python scripts/restore_snapshot.py --id {file_id}）")

    written = engine.merge_payload_fields(DATASET, updates, actor=args.actor)
    print(f"写入 {written} 行。")

    # 回读核对：按项目逐字段比对，不看「写了几行」。
    # 最怕的失败模式是「行数对、值串了」，行数核对看不出来。
    after = dict(engine.fetch_dataset_rows_with_keys([DATASET]).get(DATASET, []))
    bad = []
    for code, patch in updates.items():
        row = after.get(code)
        if row is None:
            bad.append(f"{code}：回读不到这个项目")
            continue
        for field, value in patch.items():
            if row.get(field) != value:
                bad.append(f"{code}.{field}：写的是 {value!r}，回读是 {row.get(field)!r}")
    # 没在这次写入范围里的项目，五列必须一个字都没动。
    for code, row in after.items():
        if code in updates:
            continue

        before = stored.get(code) or {}
        for field in PRIO_FIELDS:
            if row.get(field) != before.get(field):
                bad.append(f"{code}.{field}：不在写入范围里却被改了")
    print(f"\n{'项目':<10}{'应写':>8}{'核对':>8}  结果")
    print(f"{DATASET:<10}{len(updates):>8}{len(updates) - len(bad):>8}  {'OK' if not bad else '不一致'}")
    if bad:
        for line in bad[:20]:
            print(f"  - {line}")
        raise SystemExit("写入后回读核对不一致，请用快照回退后再排查。")
    print("写入完成，回读核对逐字段一致。")


if __name__ == "__main__":
    main()
