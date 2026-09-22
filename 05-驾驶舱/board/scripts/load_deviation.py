# -*- coding: utf-8 -*-
"""把《2026年年度计划偏离分析及纠编措施_落实进度表》导入纠偏措施底单。

源表两个 sheet，都按项目组织，合成一行：

    纠偏基础数据    延迟时间 / 延迟原因 / 原因大类
    措施落实情况    研发措施 / 内江基地措施 / 可沉淀推广事项 / 优化责任部门 /
                    责任人 / 预计完成时间 / 进度详情 / 完成进度条

研发措施与内江基地措施两张表都有，取「措施落实情况」那份——它是后更新的那一版。

三处脏数据在这里收口：

* 预计完成时间一列混着三种写法：``2026.09.30``、``2026-08-31 00:00:00``（真 datetime）、
  ``已完成`` / ``持续进行``（文字）。认得出的归一成 YYYY-MM-DD，认不出的原样进
  ``actDueRaw``——不猜一个日子。
* 完成进度条是 0–1 的小数，×100 存成 0–100，跟问题闭环的 prog 同一个口径。
* 空值写成 ``/``，清成空串。

不进这张底单的一行：``措施落实情况`` 里项目代码写着 ``all`` 的那条（年度技术转移纠偏
要求加进技术转移制度），它不挂任何项目。脚本把它打印出来，由人手工建成一条问题闭环。

默认只看不写。确认无误后加 --commit，覆盖前自动存快照，回退用 restore_snapshot.py。

    python scripts/load_deviation.py
    python scripts/load_deviation.py --commit
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from data.datasets import DATASETS_BY_NAME, row_key_for  # noqa: E402
from data import projects as project_rules  # noqa: E402
from db import engine  # noqa: E402

DATASET = "deviation"
DEFAULT_FILE = (ROOT.parents[1] / "assets" /
                "2026年年度计划偏离分析及纠编措施_落实进度表_20260914 (1).xlsx")

# sheet 名 → (数据起始行, {字段: 列号})。两张表的表头行数不一样。
BASE_SHEET = "纠偏基础数据"
ACT_SHEET = "措施落实情况"
BASE_COLS = {"code": 2, "delay": 9, "reason": 10, "cause": 13}
ACT_COLS = {"code": 1, "rdAct": 2, "njAct": 3, "promote": 4,
            "actDept": 5, "actOwner": 6, "actDue": 7, "actProg": 8, "actPct": 9}

# 不挂项目的那一行。它是个全所级要求，该进问题闭环，不该占一个项目的纠偏记录。
NOT_A_PROJECT = {"all", "ALL", "全部"}

_DATE_TEXT = re.compile(r"^(\d{4})[.\-/年](\d{1,2})[.\-/月](\d{1,2})")


def text(value) -> str:
    """单元格 → 干净字符串。源表用 ``/`` 表示「没有」，一并清掉。"""
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    out = str(value).strip()
    return "" if out == "/" else out


def as_due(value) -> tuple[str, str]:
    """预计完成时间 → (YYYY-MM-DD, 原文)。认不出日期就只留原文。"""
    if value is None:
        return "", ""
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d"), ""
    raw = str(value).strip()
    if not raw or raw == "/":
        return "", ""
    matched = _DATE_TEXT.match(raw)
    if not matched:
        return "", raw
    year, month, day = (int(part) for part in matched.groups())
    try:
        return date(year, month, day).strftime("%Y-%m-%d"), ""
    except ValueError:
        # 2026.02.30 这种：格式像日期，日子不存在。原样留着，不四舍五入到月底。
        return "", raw


def as_pct(value) -> float | None:
    """完成进度条（0–1 的小数）→ 0–100。

    源表实测只有 0 / 0.1 / 0.2 / 0.3 / 0.6 / 1 六种。>1 的值不乘 100——那说明
    这一列的口径已经变成百分数了，乘了会变成 10000%。
    """
    if value is None or str(value).strip() in ("", "/"):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number < 0:
        return None
    return round(number * 100, 1) if number <= 1 else round(number, 1)


def read_rows(ws, start: int, cols: dict[str, int]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for row in ws.iter_rows(min_row=start, values_only=True):
        code = text(row[cols["code"]]) if len(row) > cols["code"] else ""
        # 表尾有一行「总结：制剂合计25个项目…」，它落在序号列，代码列是空的。
        if not code or "总结" in code:
            continue
        item = {}
        for field, index in cols.items():
            if field == "code":
                continue
            value = row[index] if len(row) > index else None
            if field == "actDue":
                item["actDue"], item["actDueRaw"] = as_due(value)
            elif field == "actPct":
                item["actPct"] = as_pct(value)
            else:
                item[field] = text(value)
        out[code] = item
    return out


def read_file(path: Path) -> tuple[dict[str, dict], list[str]]:
    import openpyxl

    workbook = openpyxl.load_workbook(path, data_only=True)
    base = read_rows(workbook[BASE_SHEET], 3, BASE_COLS)
    acts = read_rows(workbook[ACT_SHEET], 2, ACT_COLS)
    notes = [f"{BASE_SHEET}：{len(base)} 行", f"{ACT_SHEET}：{len(acts)} 行"]

    merged: dict[str, dict] = {}
    for code in list(base) + [c for c in acts if c not in base]:
        if code in NOT_A_PROJECT:
            continue
        row = {"code": code}
        row.update(base.get(code) or {})
        # 措施落实情况是后更新的那一版，研发措施 / 内江基地措施以它为准。
        row.update({k: v for k, v in (acts.get(code) or {}).items() if v not in (None, "")})
        merged[code] = row
    orphan = sorted(set(acts) & NOT_A_PROJECT)
    return merged, notes + ([f"不挂项目、需另建问题闭环的行：{'、'.join(orphan)}"] if orphan else [])


# 合并时按段落换行拼的长文，和按分号拼的短字段。短的那几列（责任人、原因大类）
# 塞进换行会把表格撑断，长的那几段挤在一行又读不了。
LONG_FIELDS = ("reason", "rdAct", "njAct", "promote", "actProg")
SHORT_FIELDS = ("delay", "cause", "actDept", "actOwner", "actDueRaw")


def fold(existing: dict, incoming: dict, source: str) -> dict:
    """两条源表记录落到同一个库内项目上时，把内容并起来而不是丢一条。

    只有 CR287 / CA288 走到这里：源表各写一条（一条讲 BE 临床与设备，一条讲图纸与 API），
    库里是一个合并在管的项目 CR287/CA288。取其中一条就丢掉另一条的措施，而报表上
    看不出少了什么。相同的段落（两条的内江基地措施是同一段）去重，不同的加来源标注——
    并完之后看的人得能分清哪句话说的是哪个品种。
    """
    merged = dict(existing)
    for field in LONG_FIELDS + SHORT_FIELDS:
        old, new = existing.get(field) or "", incoming.get(field) or ""
        if not new or new == old:
            continue
        joiner = "\n" if field in LONG_FIELDS else "；"
        merged[field] = f"{old}{joiner}【{source}】{new}" if old else f"【{source}】{new}"
    for field in ("actDue", "actPct"):
        if merged.get(field) in (None, "") and incoming.get(field) not in (None, ""):
            merged[field] = incoming[field]
    return merged


def plan(parsed: dict[str, dict], known: set[str]) -> tuple[list[tuple[str, dict]], list[str], list[str]]:
    dataset = DATASETS_BY_NAME[DATASET]
    picked: dict[str, dict] = {}
    unmatched: list[str] = []
    notes: list[str] = []
    for code, row in parsed.items():
        targets = project_rules.resolve_source_code(code, known)
        if not targets:
            unmatched.append(code)
            continue
        for target in targets:
            body = dict(row, code=target)
            if target in picked:
                notes.append(f"{target} 被源表两行命中（{code} 等），内容已合并保留")
                picked[target] = fold(picked[target], body, code)
            else:
                picked[target] = body
    prepared = [(row_key_for(dataset, row, index), row)
                for index, row in enumerate(picked.values())]
    return prepared, unmatched, notes


def save_snapshot(rows: list[dict], actor: str) -> int | None:
    if not rows:
        return None
    body = json.dumps(rows, ensure_ascii=False)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    if engine.latest_snapshot_hash(DATASET) == digest:
        print("  内容与最近一份快照一致，不重复存。")
        return None
    return engine.save_file(
        "snapshot", f"覆盖前快照_{DATASET}.json", dataset=DATASET,
        content_text=body, content_xlsx=None, row_count=len(rows),
        created_by=actor, created_by_name="load_deviation", content_hash=digest)


def main() -> None:
    parser = argparse.ArgumentParser(description="导入偏离分析与纠偏措施底单")
    parser.add_argument("--file", default=str(DEFAULT_FILE), help="纠偏表 xlsx 路径")
    parser.add_argument("--commit", action="store_true", help="实际写库；不加则只预检")
    parser.add_argument("--actor", default="load_deviation", help="写入操作人标识")
    args = parser.parse_args()

    path = Path(args.file)
    if not path.exists():
        raise SystemExit(f"找不到纠偏表：{path}")

    parsed, notes = read_file(path)
    print(f"源文件：{path.name}")
    for line in notes:
        print(f"  {line}")

    stored = engine.fetch_dataset_rows_with_keys(["projects", DATASET])
    known = {row.get("code") for _key, row in stored.get("projects", []) if row.get("code")}
    before = [row for _key, row in stored.get(DATASET, [])]
    prepared, unmatched, merges = plan(parsed, known)

    print(f"\n合成 {len(parsed)} 个项目 → 能挂上库里项目的 {len(prepared)} 个")
    for line in merges:
        print(f"  {line}")
    if unmatched:
        print(f"  库里没有这些项目，已跳过（{len(unmatched)} 个）：{'、'.join(sorted(unmatched))}")
    print(f"  库里这张底单原有 {len(before)} 行，整表替换后为 {len(prepared)} 行")

    dated = sum(1 for _k, row in prepared if row.get("actDue"))
    texted = sorted({row["actDueRaw"] for _k, row in prepared if row.get("actDueRaw")})
    print(f"\n预计完成时间：认出日期 {dated} 行，文字写法原样保留 {len(prepared) - dated} 行"
          f"{'（' + '、'.join(texted) + '）' if texted else ''}")
    pcts = sorted({row["actPct"] for _k, row in prepared if row.get("actPct") is not None})
    print(f"完成进度（已 ×100）：{pcts}")

    print("\n前 6 行：")
    print(f"  {'项目代码':<20}{'原因大类':<16}{'预计完成':<12}{'进度':>5}  责任人")
    for _key, row in prepared[:6]:
        flat = lambda v: str(v or '—').replace(chr(10), ' ')
        print(f"  {row['code']:<20}{flat(row.get('cause')):<16}"
              f"{flat(row.get('actDue') or row.get('actDueRaw')):<12}"
              f"{(row.get('actPct') if row.get('actPct') is not None else '—'):>5}  {flat(row.get('actOwner'))}")

    if not args.commit:
        print(f"\n预检完成，未写库。加 --commit 写入这 {len(prepared)} 行。")
        return

    print("\n存覆盖前快照…")
    file_id = save_snapshot(before, args.actor)
    if file_id:
        print(f"  快照 id = {file_id}（回退：python scripts/restore_snapshot.py --id {file_id}）")

    written = engine.replace_dataset(DATASET, prepared, updated_by=args.actor)
    after = dict(engine.fetch_dataset_rows_with_keys([DATASET]).get(DATASET, []))
    bad = []
    if len(after) != len(prepared):
        bad.append(f"行数对不上：写前 {len(prepared)}，回读 {len(after)}")
    for key, row in prepared:
        if after.get(key) != row:
            bad.append(f"{key}：内容和写入的不一致")
    print(f"\n{'底单':<12}{'写入':>8}{'回读':>8}  结果")
    print(f"{DATASET:<12}{written:>8}{len(after):>8}  {'OK' if not bad else '不一致'}")
    if bad:
        for line in bad[:20]:
            print(f"  - {line}")
        raise SystemExit("写入后回读核对不一致，请用快照回退后再排查。")
    print("写入完成，回读核对逐行一致。")


if __name__ == "__main__":
    main()
