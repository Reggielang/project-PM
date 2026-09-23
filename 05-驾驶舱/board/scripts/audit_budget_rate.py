# -*- coding: utf-8 -*-
"""立项预算使用率：把库里存着的那一列和现算值比一遍。

``projects.totR`` 是存量列，有四个写入口，口径互不一致：

* 项目详情弹窗保存 —— 重算，``totB`` 为空时置 null；
* 导入月度底单 / 项目增删 —— 重算，但 ``totB`` 为空时**保留旧值**（幽灵比率的来源）；
* 网格逐格编辑 —— 不重算。而 ``totB`` 恰恰在可写白名单里，改了分母比率不跟着动；
* 整表导入项目主数据 —— 文件带什么是什么，空值不覆盖已有值。

``totR`` 本身也在可写白名单里，还能手填一个和 ``totS`` / ``totB`` 完全对不上的数。

改成现算之前，先拿这个脚本看清楚「现算之后哪些项目的数会变、变多少」——
页面上的数字当场变化，事先没有清单就说不清楚是修好了还是改坏了。

**只读。** 不写库，没有 --commit 之类的开关。

    python scripts/audit_budget_rate.py              # 只列有问题的
    python scripts/audit_budget_rate.py --all        # 全部项目
    python scripts/audit_budget_rate.py --code SU083-A   # 单个项目的构成明细
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from data.spend import codes_of, totals_by_code, latest_year  # noqa: E402
from db import engine  # noqa: E402

SUSPICIOUS_RATE = 500.0


def _num(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def live_rate(project: dict) -> float | None:
    """现算：项目累计支出 / 立项总预算 × 100。分母缺失就是「无预算」，不沿用旧值。"""
    budget = _num(project.get("totB"))
    total = _num(project.get("totS"))
    if not budget or total is None:
        return None
    return round(total / budget * 100, 1)


def load() -> tuple[list[dict], list[dict]]:
    rows = engine.fetch_dataset_rows_with_keys(["projects", "monthly"])
    projects = [row for _key, row in rows.get("projects", [])]
    monthly = [row for _key, row in rows.get("monthly", [])]
    return projects, monthly


def audit(projects: list[dict]) -> dict[str, list[dict]]:
    """分三类报：值不一致、幽灵比率、比率高到可疑。"""
    drift, ghost, suspicious = [], [], []
    for project in projects:
        stored = _num(project.get("totR"))
        live = live_rate(project)
        item = {
            "code": project.get("code"),
            "name": project.get("name"),
            "dept": project.get("dept"),
            "totB": _num(project.get("totB")),
            "totS": _num(project.get("totS")),
            "stored": stored,
            "live": live,
        }
        if stored is not None and live is None:
            ghost.append(item)
        elif stored != live:
            drift.append(item)
        if live is not None and live > SUSPICIOUS_RATE:
            suspicious.append(item)
    return {"drift": drift, "ghost": ghost, "suspicious": suspicious}


def _fmt(value, width=10):
    return ("-" if value is None else f"{value:,.1f}").rjust(width)


def print_table(title: str, items: list[dict], note: str = "") -> None:
    print(f"\n## {title}（{len(items)} 个）")
    if note:
        print(f"   {note}")
    if not items:
        return
    print(f"   {'项目代码':<14}{'立项总预算':>12}{'累计支出':>12}{'存量':>10}{'现算':>10}  科室 / 名称")
    for item in sorted(items, key=lambda x: -(x["live"] or 0)):
        print(f"   {str(item['code']):<14}{_fmt(item['totB'], 12)}{_fmt(item['totS'], 12)}"
              f"{_fmt(item['stored'])}{_fmt(item['live'])}  {item['dept'] or '-'} / {item['name'] or '-'}")


def explain(code: str, projects: list[dict], monthly: list[dict]) -> None:
    """单个项目的构成：分子分母各是什么、月度底单里哪些行归到了它名下。"""
    hit = [p for p in projects if str(p.get("code") or "").strip() == code]
    if not hit:
        print(f"项目 {code} 不在项目主数据里。")
        return
    project = hit[0]
    parts = codes_of(project)
    year = latest_year(monthly)
    totals = totals_by_code(monthly, year)

    print(f"\n## {code} 的使用率是怎么来的")
    print(f"   立项总预算 totB = {_fmt(_num(project.get('totB')), 0)}   （人工填）")
    print(f"   期初结转   pre  = {_fmt(_num(project.get('pre')), 0)}   （上年末累计，成本底单下架前搬过来的）")
    print(f"   累计支出   totS = {_fmt(_num(project.get('totS')), 0)}   （= pre + 月度底单全部月份）")
    print(f"   存量 totR = {_fmt(_num(project.get('totR')), 0)}    现算 = {_fmt(live_rate(project), 0)}")
    print(f"\n   归到它名下的成本代码：{'、'.join(parts) or '（无）'}")
    for part in parts:
        bucket = totals.get(part)
        if bucket is None:
            print(f"     {part}：月度底单里没有行")
            continue
        print(f"     {part}：全部月份合计 {bucket['all']:,.2f}，{year} 年度合计 {bucket['year']:,.2f}")
    rows = [r for r in monthly if str(r.get("code") or "").strip() in parts]
    print(f"\n   月度底单明细（{len(rows)} 行）：")
    for row in sorted(rows, key=lambda r: str(r.get("ym") or "")):
        print(f"     {row.get('ym')}  {_num(row.get('amt')) or 0:>12,.2f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="立项预算使用率：存量 vs 现算（只读）")
    parser.add_argument("--all", action="store_true", help="列出全部项目，不只是有问题的")
    parser.add_argument("--code", help="单个项目的构成明细")
    args = parser.parse_args()

    projects, monthly = load()
    print(f"在管项目 {len(projects)} 个，月度底单 {len(monthly)} 行。")

    if args.code:
        explain(args.code.strip(), projects, monthly)
        return

    result = audit(projects)
    print_table("存量与现算不一致", result["drift"],
                "改成现算之后，这些项目页面上的数字会当场变。")
    print_table("幽灵比率：没有立项总预算却存着一个使用率", result["ghost"],
                "来源是加和里 `if budget else project.get(\"totR\")` 那个保留旧值的分支。")
    print_table(f"现算值超过 {SUSPICIOUS_RATE:.0f}%", result["suspicious"],
                "分子是跨年累计、分母是立项总预算；比率极高时先看分母是不是填成了某一期预算。")

    if args.all:
        print_table("全部项目", [
            {"code": p.get("code"), "name": p.get("name"), "dept": p.get("dept"),
             "totB": _num(p.get("totB")), "totS": _num(p.get("totS")),
             "stored": _num(p.get("totR")), "live": live_rate(p)}
            for p in projects
        ])


if __name__ == "__main__":
    main()
