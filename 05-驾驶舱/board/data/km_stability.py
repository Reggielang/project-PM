# -*- coding: utf-8 -*-
"""稳定性检测点的限度判定与按曲线汇总。"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation


def number(value):
    if value is None or value == "":
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError("数值格式不正确") from None
    if not result.is_finite():
        raise ValueError("数值必须是有限数字")
    return result


def judge(value, limit: dict | None) -> str:
    """与原系统 qclimit.judge 一致：货架期限度严格越线，警戒线含等号。"""
    val = number(value)
    if val is None or not limit:
        return ""
    high = number(limit.get("shelf_upper"))
    low = number(limit.get("shelf_lower"))
    if (high is not None and val > high) or (low is not None and val < low):
        return "shelf"
    high = number(limit.get("warning_upper"))
    low = number(limit.get("warning_lower"))
    if (high is not None and val >= high) or (low is not None and val <= low):
        return "warn"
    return ""


def curves(points: list[dict], limits: list[dict], analyses: list[dict] = ()) -> list[dict]:
    by_limit = {item["metric"]: item for item in limits}
    by_analysis = {(item["condition_key"], item["batch"], item["metric"]): item
                   for item in analyses}
    grouped = {}
    for point in points:
        key = (point["condition_key"], point["batch"], point["metric"])
        item = dict(point, level=judge(point["value"], by_limit.get(point["metric"])))
        grouped.setdefault(key, []).append(item)
    output = []
    for key, items in sorted(grouped.items()):
        items.sort(key=lambda item: number(item["month"]))
        level = "shelf" if any(p["level"] == "shelf" for p in items) else (
            "warn" if any(p["level"] == "warn" for p in items) else "")
        output.append(dict(condition_key=key[0], batch=key[1], metric=key[2],
                           unit=items[0].get("unit") or "", level=level, points=items,
                           limit=by_limit.get(key[2]), analysis=by_analysis.get(key)))
    return output
