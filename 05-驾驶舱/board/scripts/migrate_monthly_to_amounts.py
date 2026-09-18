# -*- coding: utf-8 -*-
"""把月度支出底单从「累计快照」改成「当月投入」，并把期初搬进项目主数据。

背景：原来月度底单每行存的是累计数（年度累计 / 项目累计），页面加载时用当月那一行
盖到项目上——只改内存不落库。口径 2026-09-18 改成：每行 = 某项目某月的当月投入，
年度支出和项目累计支出由服务端加和（data/spend.py）写回 projects。

这个脚本做三件事：

1. 用 ``项目1-8月累计投入.xlsx`` 重建 monthly：每个成本代码两行——
   ``2026-07`` = 1-7 月合计（一笔补录，没有更细的分月数据），``2026-08`` = 8 月投入。
   顺带修掉库里那 23 处和 excel 对不上的数（HY-2003 一项就差 255 万）。
2. 把成本底单的期初（``pre`` = 上年末的项目累计）搬进项目主数据——项目累计支出
   要用它当基线，而成本底单本身要下架。
3. 重算并落库每个项目的 年度支出 / 项目累计支出 / 立项预算使用率。

默认只看不写。确认无误后加 --commit。覆盖前会自动存快照，回退用 restore_snapshot.py。

    python scripts/migrate_monthly_to_amounts.py --excel "D:/project-PM/项目1-8月累计投入.xlsx"
    python scripts/migrate_monthly_to_amounts.py --excel "..." --commit
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from data import spend                                    # noqa: E402
from data.datasets import DATASETS_BY_NAME, row_key_for   # noqa: E402
from db import engine                                     # noqa: E402

LUMP_MONTH = "2026-07"      # 1-7 月合计挂在这个月上
CURRENT_MONTH = "2026-08"
LUMP_NOTE = "1-7月合计（口径切换时补录，无分月明细）"

# excel 里这两个代码写的是全名，库里是短代码。
ALIASES = {
    "LBTD-CDMO-2412（注射用芦比替定）": "LBTD-CDMO-2412",
    "RejuvaNAD+ (NAD+ Lyophilized Powder for IV Infusion)": "RejuvaNAD+",
}


def read_excel(path: str) -> dict[str, tuple[float, float]]:
    from openpyxl import load_workbook

    sheet = load_workbook(path, data_only=True).worksheets[0]
    out: dict[str, tuple[float, float]] = {}
    for code, first_seven, august, _total in sheet.iter_rows(min_row=2, values_only=True):
        if not code:
            continue
        name = str(code).strip()
        name = ALIASES.get(name, name)
        # 表里是元，底单一律万元。
        out[name] = (round((first_seven or 0) / 10000.0, 2), round((august or 0) / 10000.0, 2))
    return out


def rows_of(dataset: str) -> list[dict]:
    return [row for _key, row in engine.fetch_dataset_rows_with_keys((dataset,)).get(dataset, [])]


def opening_balances(cost: list[dict], monthly: list[dict]) -> tuple[dict[str, float], list[str]]:
    """每个成本代码的期初（上年末累计）。

    成本底单的 pre 是现成的；没有的就用月度快照里 项目累计 − 年度累计 倒推。
    """
    pre = {}
    for row in cost:
        code = str(row.get("code") or "").strip()
        if code and row.get("pre") is not None:
            pre[code] = float(row["pre"])
    derived = []
    for row in monthly:
        code = str(row.get("code") or "").strip()
        if not code or code in pre:
            continue
        total, year = row.get("tcum"), row.get("cum")
        if total is None or year is None:
            continue
        pre[code] = round(float(total) - float(year), 2)
        derived.append(code)
    return pre, derived


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--excel", required=True, help="项目1-8月累计投入.xlsx 的路径")
    parser.add_argument("--commit", action="store_true", help="真的写库")
    args = parser.parse_args()

    truth = read_excel(args.excel)
    projects = rows_of("projects")
    cost = rows_of("cost")
    monthly_before = rows_of("monthly")
    print(f"excel {len(truth)} 个成本代码｜库里 monthly {len(monthly_before)} 行、"
          f"projects {len(projects)} 行、cost {len(cost)} 行")

    # ---------- 1. 重建月度行 ----------
    fresh: list[dict] = []
    for code in sorted(truth):
        first_seven, august = truth[code]
        fresh.append({"code": code, "ym": LUMP_MONTH, "amt": first_seven, "memo": LUMP_NOTE})
        fresh.append({"code": code, "ym": CURRENT_MONTH, "amt": august})
    total_new = round(sum(row["amt"] for row in fresh), 2)
    old_year = round(sum(float(r.get("cum") or 0) for r in monthly_before), 2)
    print(f"\n[1] 月度行：{len(monthly_before)} 行（累计口径）→ {len(fresh)} 行（当月投入）")
    print(f"    年度合计：库里 {old_year} 万 → excel {total_new} 万（差 {round(total_new - old_year, 2)} 万）")

    # ---------- 2. 期初 ----------
    pre_by_code, derived = opening_balances(cost, monthly_before)
    print(f"\n[2] 期初：成本底单给出 {len(pre_by_code) - len(derived)} 个，"
          f"另按「项目累计 − 年度累计」倒推 {len(derived)} 个")
    pre_updates: dict[str, dict] = {}
    no_pre = []
    for project in projects:
        code = str(project.get("code") or "").strip()
        parts = spend.codes_of(project)
        hit = [pre_by_code[part] for part in parts if part in pre_by_code]
        if not hit:
            no_pre.append(code)
            continue
        value = round(sum(hit), 2)
        if project.get("pre") != value:
            pre_updates[code] = {"pre": value}
    print(f"    要写进项目主数据的期初：{len(pre_updates)} 个项目；查不到期初的：{no_pre or '无'}")

    # ---------- 3. 重算支出 ----------
    after = [{**p, **pre_updates.get(str(p.get("code") or "").strip(), {})} for p in projects]
    outcome = spend.recompute(after, fresh)
    updates = outcome["updates"]
    print(f"\n[3] 重算：{len(updates)} 个项目的支出要改（共 {len(projects)} 个）")
    old = {str(p.get("code") or ""): p for p in projects}
    shown = sorted(updates.items(), key=lambda kv: -abs((kv[1]["yrS"] or 0) - (old[kv[0]].get("yrS") or 0)))
    print(f"    {'项目代码':<20}{'年度支出 旧→新':>28}{'项目累计 旧→新':>30}")
    for code, patch in shown[:12]:
        before = old[code]
        print(f"    {code:<20}{str(before.get('yrS')):>12} → {patch['yrS']:<12}"
              f"{str(before.get('totS')):>14} → {patch['totS']:<12}")
    if len(shown) > 12:
        print(f"    …另外 {len(shown) - 12} 个")
    meta_before = (rows_of("meta") or [{}])[0]
    print(f"\n[4] 成本页口径：年度已使用 {meta_before.get('spendAll')} 万（{meta_before.get('asOf')}）"
          f" → {outcome['meta']['spendAll']} 万（{outcome['meta']['asOf']}）")
    print(f"    其中挂到在管项目上的 {outcome['meta']['spendProj']} 万，"
          f"其余（非项目归集、老品种等）{outcome['meta']['nonProj']} 万")

    report = outcome["report"]
    print(f"\n    挂不到项目上的成本代码 {len(report['orphans'])} 个，合计 {report['orphanAmount']} 万：")
    print(f"      {'、'.join(report['orphans'][:12])}{' …' if len(report['orphans']) > 12 else ''}")
    print(f"    月度底单里一行都没有的项目：{report['withoutMonth'] or '无'}")

    if not args.commit:
        print("\n只看不写。确认无误后加 --commit。")
        return 0

    # ---------- 写 ----------
    snapshot = json.dumps(monthly_before, ensure_ascii=False)
    engine.save_file(
        "snapshot", "口径切换前快照_monthly.json", dataset="monthly",
        content_text=snapshot, content_xlsx=None, row_count=len(monthly_before),
        created_by="migrate-monthly", created_by_name="月度口径切换脚本",
        content_hash=hashlib.sha256(snapshot.encode("utf-8")).hexdigest(),
    )
    projects_snapshot = json.dumps(projects, ensure_ascii=False)
    engine.save_file(
        "snapshot", "口径切换前快照_projects.json", dataset="projects",
        content_text=projects_snapshot, content_xlsx=None, row_count=len(projects),
        created_by="migrate-monthly", created_by_name="月度口径切换脚本",
        content_hash=hashlib.sha256(projects_snapshot.encode("utf-8")).hexdigest(),
    )
    print("\n已存两份覆盖前快照（monthly / projects）")

    dataset = DATASETS_BY_NAME["monthly"]
    prepared = [(row_key_for(dataset, row, index), row) for index, row in enumerate(fresh)]
    written = engine.replace_dataset("monthly", prepared, updated_by="migrate-monthly")
    print(f"monthly 已写入 {written} 行")

    if pre_updates:
        print(f"projects 期初已写入 {engine.merge_payload_fields('projects', pre_updates, 'migrate-monthly')} 行")
    if updates:
        print(f"projects 支出已写入 {engine.merge_payload_fields('projects', updates, 'migrate-monthly')} 行")
    engine.merge_payload_fields("meta", {"meta": outcome["meta"]}, "migrate-monthly")
    print("meta 的成本口径已更新")

    # 回读核对
    again = spend.recompute(rows_of("projects"), rows_of("monthly"))
    print(f"回读复算：还需要改的项目 {len(again['updates'])} 个（应为 0）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
