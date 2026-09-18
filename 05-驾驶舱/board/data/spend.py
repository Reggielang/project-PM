# -*- coding: utf-8 -*-
"""月度投入 → 项目支出的加和。

口径（2026-09-18 定）：

    月度支出底单每行是 **某项目某月的当月投入**（``amt``），不是累计数。
    年度支出   = Σ 本年度各月投入
    项目累计支出 = 期初结转（``pre``，上年末的累计） + Σ 底单里的全部月份

以前这两格是浏览器里 ``applyMonthly()`` 每次加载现算的：月度底单存的是累计快照，
取当月那一行盖到项目上，结果**只改内存不落库**——直接查 board_dataset_rows 看到的
还是 V6 交付时的 6 月数，导出、接口、AI 拿到的都可能和页面不一致。现在加和在服务端
完成并写回 projects，库里存的就是当前值。

这里只做纯计算，不碰数据库，方便单独测。
"""
from __future__ import annotations

from typing import Any, Iterable


# 项目主数据把两个立项合成一个代码，月度底单按财务的成本代码分开记。
# 只有这两个，写死比按 "/" 猜规则可靠（"MT002-2/3" 的第二段不是完整代码）。
MERGED_CODES: dict[str, tuple[str, ...]] = {
    "CR287/CA288": ("CR287", "CA288"),
    "MT002-2/3": ("MT002-2", "MT002-3"),
}

SPEND_FIELDS = ("yrS", "totS", "totR")


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def codes_of(project: dict) -> tuple[str, ...]:
    """这个项目在月度底单里对应哪几个成本代码。"""
    code = str(project.get("code") or "").strip()
    return MERGED_CODES.get(code, (code,)) if code else ()


def latest_year(monthly: Iterable[dict]) -> str:
    months = [str(row.get("ym") or "").strip() for row in monthly]
    months = [m for m in months if len(m) >= 7]
    return max(months)[:4] if months else ""


def totals_by_code(monthly: Iterable[dict], year: str) -> dict[str, dict[str, float]]:
    """按成本代码汇总：全部月份合计 + 本年度合计。"""
    out: dict[str, dict[str, float]] = {}
    for row in monthly:
        code = str(row.get("code") or "").strip()
        amount = _num(row.get("amt"))
        if not code or amount is None:
            continue
        bucket = out.setdefault(code, {"all": 0.0, "year": 0.0})
        bucket["all"] += amount
        if year and str(row.get("ym") or "").startswith(year):
            bucket["year"] += amount
    return out


def meta_totals(totals: dict[str, dict[str, float]], matched: set[str]) -> dict[str, Any]:
    """成本页顶上那几个数。

    原来它们是 meta 里的静态值（V6 交付时的 6 月口径），月度支出导进来也不会变——
    同一行 KPI 里「年度已使用」是 6 月的、「立项累计支出」是按当月项目行现算的，
    两个月份混在一起。现在一起按月度底单重算。

    spendProj = 挂得上在管项目的那部分；nonProj = 挂不上的（非项目归集科目、
    已获批的老品种等）。两者相加就是全口径。
    """
    project_sum = round(sum(bucket["year"] for code, bucket in totals.items() if code in matched), 2)
    other_sum = round(sum(bucket["year"] for code, bucket in totals.items() if code not in matched), 2)
    return {
        "spendProj": project_sum,
        "nonProj": other_sum,
        "spendAll": round(project_sum + other_sum, 2),
    }


def recompute(projects: list[dict], monthly: list[dict], year: str = "") -> dict[str, Any]:
    """算出每个项目该写回去的支出三列。

    返回 ``updates``（只含真的变了的项目）和一份对账用的 ``report``：
    月度底单里有、却挂不到任何项目上的代码要报出来——那些钱不会出现在任何一张
    页面上，静默丢掉比数字错了更难发现。
    """
    year = year or latest_year(monthly)
    totals = totals_by_code(monthly, year)
    matched: set[str] = set()
    updates: dict[str, dict[str, float | None]] = {}
    without_month: list[str] = []

    for project in projects:
        code = str(project.get("code") or "").strip()
        if not code:
            continue
        parts = codes_of(project)
        hit = [totals[part] for part in parts if part in totals]
        matched.update(part for part in parts if part in totals)
        if not hit:
            without_month.append(code)
            continue
        year_sum = round(sum(item["year"] for item in hit), 2)
        all_sum = sum(item["all"] for item in hit)
        pre = _num(project.get("pre")) or 0.0
        total = round(pre + all_sum, 2)
        budget = _num(project.get("totB"))
        rate = round(total / budget * 100, 1) if budget else project.get("totR")
        fresh = {"yrS": year_sum, "totS": total, "totR": rate}
        if any(_num(project.get(field)) != _num(fresh[field]) for field in SPEND_FIELDS):
            updates[code] = fresh

    orphans = sorted(set(totals) - matched)
    months = sorted({str(row.get("ym") or "").strip() for row in monthly if row.get("ym")})
    return {
        "year": year,
        "updates": updates,
        "meta": {**meta_totals(totals, matched), "asOf": months[-1] if months else ""},
        "report": {
            "orphans": orphans,
            "orphanAmount": round(sum(totals[code]["year"] for code in orphans), 2),
            "withoutMonth": without_month,
        },
    }
