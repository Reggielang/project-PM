# -*- coding: utf-8 -*-
"""把问题闭环底单里的月份统一成 YYYY-MM，进度 100% 的行归到「已闭环」。

底单是从 Excel 另存 CSV 出来的：Excel 把「2026-08」当日期解析，导出时按自己的区域格式
写回文本，同一列里就混进了 ``26-Aug`` / ``26-9月`` / ``25-Oct`` 几种写法。看板判逾期是
``targetYm < cur`` 的字符串比较，``'26-9月' < '2026-08'`` 为假 —— 那一行的逾期判定直接
失效，界面上看不出任何异常。2026-09-18 实测库里 50 行的提出月全是这种写法。

只动三个字段，其余原样：

* ``raiseYm`` / ``targetYm``：认得出的写法写成 YYYY-MM，认不出的原样留着（不猜一个
  月份写进底单）。
* ``status``：进度 ≥ 100 或写着「已完成」的行改成「已闭环」。看板的闭环率只认「已闭环」，
  留着「已完成」它就是永远漏网的那一条。反方向不动：拿「已闭环」反推 100% 不成立。

归一规则与 ``static/bridge-ui.js`` 的问题闭环那一节的 ``normYm`` / ``normIssue`` 一致——那边管的是
以后每次导入，这里管的是库里已经写坏的行。改一处要改两处。

默认只看不写。确认无误后加 --commit，覆盖前自动存快照，回退用 restore_snapshot.py。

    python scripts/normalize_issues.py
    python scripts/normalize_issues.py --commit
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# 只在直接跑这个脚本时接管输出：归一规则要被 tests/test_normalize_issues.py 引进来跑，
# 导入的时候把 stdout 换掉会把 pytest 的捕获弄坏。
if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from db import engine                                     # noqa: E402

DATASET = "issues"
CLOSED = "已闭环"

MONTH_EN = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
            "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}

# 顺序要紧：四位年的先试，再试两位年 + 月份名 / 数字，最后才是月名在前面的写法。
PATTERNS = (
    (re.compile(r"^(\d{4})\s*[-/.年]\s*(\d{1,2})\s*月?"), None),          # 2026-08 / 2026年8月 / 2026-08-15
    (re.compile(r"^(\d{2})\s*[-/.]\s*(\d{1,2})\s*月?$"), None),           # 26-8 / 26-9月
    (re.compile(r"^(\d{2})\s*[-/.]?\s*([A-Za-z]{3})"), "en"),             # 26-Aug / 26Aug
    (re.compile(r"^([A-Za-z]{3})[a-z]*\s*[-/.]?\s*(\d{2,4})$"), "en-last"),  # Aug-26 / Aug 2026
)


def ym_text(year: int, month: int) -> str:
    """年、月都合法才给出 YYYY-MM，否则给空串让调用方保留原值。"""
    if 1900 <= year <= 2999 and 1 <= month <= 12:
        return f"{year:04d}-{month:02d}"
    return ""


def norm_ym(value) -> str:
    text = str("" if value is None else value).strip()
    if not text:
        return ""
    for pattern, kind in PATTERNS:
        found = pattern.match(text)
        if not found:
            continue
        first, second = found.group(1), found.group(2)
        if kind == "en":                       # 26-Aug：月在第二组
            year, month = 2000 + int(first), MONTH_EN.get(second.lower(), 0)
        elif kind == "en-last":                # Aug-26：月在第一组
            year = int(second) + (2000 if int(second) < 100 else 0)
            month = MONTH_EN.get(first.lower(), 0)
        else:
            year, month = int(first) + (2000 if len(first) == 2 else 0), int(second)
        return ym_text(year, month) or text
    return text


def progress(value) -> float | None:
    """完成进度。历史数据里存的是字符串（'100'），导入前还可能带百分号。"""
    if value is None or value == "":
        return None
    try:
        return float(str(value).strip().rstrip("%％").strip())
    except ValueError:
        return None


def patch_for(row: dict) -> dict:
    """算这一行要改哪几个字段；没得改就返回空字典。"""
    patch: dict = {}
    for field in ("raiseYm", "targetYm"):
        after = norm_ym(row.get(field))
        if after and after != (row.get(field) or ""):
            patch[field] = after
    done = progress(row.get("prog"))
    if row.get("status") != CLOSED and ((done is not None and done >= 100) or row.get("status") == "已完成"):
        patch["status"] = CLOSED
    return patch


def main() -> int:
    parser = argparse.ArgumentParser(description="问题闭环底单：月份归一 + 进度与状态对齐")
    parser.add_argument("--commit", action="store_true", help="真的写库")
    args = parser.parse_args()

    rows = engine.fetch_dataset_rows_with_keys((DATASET,)).get(DATASET, [])
    updates = {key: patch for key, row in rows for patch in [patch_for(row)] if patch}
    print(f"库里 {DATASET} 共 {len(rows)} 行，要改 {len(updates)} 行")

    counts = {"raiseYm": 0, "targetYm": 0, "status": 0}
    for patch in updates.values():
        for field in patch:
            counts[field] += 1
    print(f"  提出月 {counts['raiseYm']} 行 ｜ 目标闭环月 {counts['targetYm']} 行 ｜ 状态 {counts['status']} 行")

    def recognized(value: str) -> bool:
        """本来就是合格的 YYYY-MM，或者归一后确实变成了另一个值，都算认出来了。"""
        return bool(re.match(r"^\d{4}-(0[1-9]|1[0-2])$", value)) or norm_ym(value) != value

    unparsed = [(key, field, row.get(field)) for key, row in rows for field in ("raiseYm", "targetYm")
                if row.get(field) and not recognized(str(row.get(field)).strip())]
    if unparsed:
        print(f"\n认不出写法、原样留着的 {len(unparsed)} 处（要人看一眼）：")
        for key, field, value in unparsed[:10]:
            print(f"    {key:<6}{field:<10}{value}")
    else:
        print("\n月份全部认得出来，没有原样留着的。")

    shown = sorted(updates.items())[:12]
    if shown:
        before = dict(rows)
        print(f"\n{'行':<8}{'字段':<12}{'旧':>12} → {'新':<12}")
        for key, patch in shown:
            for field, after in patch.items():
                print(f"    {key:<6}{field:<12}{str(before[key].get(field)):>12} → {after:<12}")
        if len(updates) > 12:
            print(f"    …另外 {len(updates) - 12} 行")

    if not updates:
        print("\n没有要改的。")
        return 0
    if not args.commit:
        print("\n只看不写。确认无误后加 --commit。")
        return 0

    before_rows = [row for _key, row in rows]
    snapshot = json.dumps(before_rows, ensure_ascii=False)
    engine.save_file(
        "snapshot", "问题闭环归一前快照.json", dataset=DATASET,
        content_text=snapshot, content_xlsx=None, row_count=len(before_rows),
        created_by="normalize-issues", created_by_name="问题闭环归一脚本",
        content_hash=hashlib.sha256(snapshot.encode("utf-8")).hexdigest(),
    )
    print("\n已存一份覆盖前快照（回退用 restore_snapshot.py --list 找它）")

    written = engine.merge_payload_fields(DATASET, updates, "normalize-issues")
    print(f"已写入 {written} 行")

    # 回读核对：还要改的行必须是 0，不然就是没写进去。
    again = engine.fetch_dataset_rows_with_keys((DATASET,)).get(DATASET, [])
    left = [key for key, row in again if patch_for(row)]
    print(f"回读复算：还要改的 {len(left)} 行（应为 0）{left[:5] if left else ''}")
    return 1 if left else 0


if __name__ == "__main__":
    raise SystemExit(main())
