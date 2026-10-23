# -*- coding: utf-8 -*-
"""月度投入 → 项目支出的加和。

口径（2026-09-18 定）：

    月度支出底单每行是 **某项目某月的当月投入**（``amt``），不是累计数。
    年度支出   = 已确认的本年度基数 + Σ 基数截止月后的本年度各月投入
    项目累计支出 = 期初结转（``pre``） + 已确认基数 + Σ 基数之后的全部月份

以前这两格是浏览器里 ``applyMonthly()`` 每次加载现算的：月度底单存的是累计快照，
取当月那一行盖到项目上，结果**只改内存不落库**——直接查 board_dataset_rows 看到的
还是 V6 交付时的 6 月数，导出、接口、AI 拿到的都可能和页面不一致。现在加和在服务端
完成并写回 projects，库里存的就是当前值。

这里只做纯计算，不碰数据库，方便单独测。
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Iterable

from data.projects import SOURCE_CODE_ALIASES
from errors import FinanceInputError


# 立项预算使用率不在这里。它是比率不是金额，由「累计支出 ÷ 立项总预算」在每个读取点
# 现算——加和写回它的话，改分母（totB 在可写白名单里）不会触发重算，库里就留下一个
# 和当前 totS/totB 对不上的数，而页面、导出、AI 明细都照着它报。
SPEND_FIELDS = ("yrS", "totS")


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def owner_of(code: str, known: set[str]) -> str | None:
    """完整代码精确匹配优先，成本金额不能分给多个项目。"""
    code = str(code or "").strip()
    if code in known:
        return code
    target = SOURCE_CODE_ALIASES.get(code)
    return target if target in known else None


def codes_of(project: dict, known: Iterable[str] = ()) -> tuple[str, ...]:
    code = str(project.get("code") or "").strip()
    if not code:
        return ()
    others = set(known) - {code}
    return (code,) + tuple(raw for raw, target in SOURCE_CODE_ALIASES.items()
                           if target == code and raw not in others)


def check_monthly(monthly: Iterable[dict], baseline: dict | None) -> None:
    cutoff = (baseline or {}).get("asOf")
    if not cutoff:
        return
    for row in monthly:
        ym = str(row.get("ym") or "").strip()[:7]
        if ym <= cutoff:
            raise FinanceInputError("财务已确认截至%s，不能重复写入%s的月度投入（%s）。" %
                             (cutoff, row.get("ym") or "空月份", row.get("code") or "无代码"))


def sources(projects: list[dict], monthly: list[dict], baseline: dict | None = None) -> dict[str, str]:
    known = {str(p.get("code") or "").strip() for p in projects}
    out = {}
    for raw in (baseline or {}).get("amounts", {}):
        owner = owner_of(raw, known)
        if owner:
            out[owner] = str(baseline["asOf"])
    for row in monthly:
        owner = owner_of(row.get("code"), known)
        if owner:
            out.setdefault(owner, "")
    return out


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


def recompute(projects: list[dict], monthly: list[dict], year: str = "",
              baseline: dict | None = None) -> dict[str, Any]:
    """算出每个项目该写回去的支出三列。

    返回 ``updates``（只含真的变了的项目）和一份对账用的 ``report``：
    月度底单里有、却挂不到任何项目上的代码要报出来——那些钱不会出现在任何一张
    页面上，静默丢掉比数字错了更难发现。
    """
    check_monthly(monthly, baseline)
    cutoff = str((baseline or {}).get("asOf") or "")
    year = year or max(latest_year(monthly), cutoff[:4])
    totals = totals_by_code(monthly, year)
    for raw, value in (baseline or {}).get("amounts", {}).items():
        bucket = totals.setdefault(raw, {"all": 0.0, "year": 0.0})
        bucket["all"] = float(Decimal(str(bucket["all"])) + Decimal(str(value)))
        if cutoff[:4] == year:
            bucket["year"] = float(Decimal(str(bucket["year"])) + Decimal(str(value)))
    known = {str(p.get("code") or "").strip() for p in projects}
    claimed: dict[str, list[str]] = {}
    for raw in totals:
        owner = owner_of(raw, known)
        if owner:
            claimed.setdefault(owner, []).append(raw)
    matched: set[str] = set()
    updates: dict[str, dict[str, float | None]] = {}
    without_month: list[str] = []

    for project in projects:
        code = str(project.get("code") or "").strip()
        if not code:
            continue
        parts = claimed.get(code, [])
        hit = [totals[part] for part in parts if part in totals]
        matched.update(part for part in parts if part in totals)
        if not hit:
            without_month.append(code)
            continue
        year_sum = round(sum(item["year"] for item in hit), 2)
        all_sum = sum(item["all"] for item in hit)
        pre = _num(project.get("pre")) or 0.0
        total = round(pre + all_sum, 2)
        fresh = {"yrS": year_sum, "totS": total}
        if any(_num(project.get(field)) != _num(fresh[field]) for field in SPEND_FIELDS):
            updates[code] = fresh

    orphans = sorted(set(totals) - matched)
    months = sorted({str(row.get("ym") or "").strip() for row in monthly if row.get("ym")})
    if cutoff:
        months = sorted({m[:7] for m in months} | {cutoff})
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
