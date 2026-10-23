# -*- coding: utf-8 -*-
"""本次2026年1–9月财务覆盖的解析和纯计算。"""
from __future__ import annotations

import hashlib
import io
from decimal import Decimal, InvalidOperation
from pathlib import Path

from data import spend

AS_OF = "2026-09"
SHEET = "1-9月预算执行"
HEADERS = ("科室", "项目", "年度预算", "1-9月实际")


def _money(value, row: int) -> Decimal:
    if value is None or value == "" or isinstance(value, bool):
        raise ValueError(f"第{row}行金额为空或不是数字。")
    try:
        amount = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"第{row}行金额不是数字：{value}。") from exc
    if not amount.is_finite():
        raise ValueError(f"第{row}行金额不是有限数字。")
    return amount


def read_workbook(path: str | Path) -> dict:
    from openpyxl import load_workbook

    path = Path(path)
    content = path.read_bytes()
    book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        if len(book.worksheets) < 2 or book.worksheets[1].title != SHEET:
            raise ValueError(f"第二个sheet必须为“{SHEET}”。")
        sheet = book.worksheets[1]
        title = str(sheet.cell(1, 1).value or "").replace(" ", "")
        if "2026年1-9月" not in title or "单位：万元" not in title:
            raise ValueError("源表标题必须声明2026年1-9月及单位：万元。")
        if tuple(sheet.cell(2, col).value for col in range(1, 5)) != HEADERS:
            raise ValueError("第二个sheet表头与科室、项目、年度预算、1-9月实际不符。")
        rows, controls = [], []
        budget = actual = Decimal(0)
        for number, values in enumerate(sheet.iter_rows(min_row=3, max_col=4, values_only=True), 3):
            dept, code, b, a = values
            if all(v is None or v == "" for v in values):
                continue
            if str(dept or "").strip() == "合计":
                controls.append((_money(b, number), _money(a, number)))
                continue
            if controls or not code or not dept:
                raise ValueError(f"第{number}行缺少科室/项目，或位于合计行之后。")
            b, a = _money(b, number), _money(a, number)
            budget += b
            actual += a
            rows.append({"row": number, "dept": str(dept).strip(), "code": str(code).strip(),
                         "budget": float(b), "spend": float(a)})
        if len(controls) != 1 or not rows or controls[0] != (budget, actual):
            raise ValueError("源表明细与合计不一致，或缺少唯一合计行。")
        return {"filename": path.name, "sourceHash": hashlib.sha256(content).hexdigest(),
                "sheet": SHEET, "asOf": AS_OF, "rows": rows,
                "yearBudget": float(budget), "spendAll": float(actual)}
    finally:
        book.close()


def prepare(projects: list[dict], source: dict) -> dict:
    known = {str(p["code"]).strip() for p in projects}
    budgets, amounts, matched = {}, {}, set()
    unmatched = []
    for row in source["rows"]:
        raw = row["code"]
        amounts[raw] = amounts.get(raw, Decimal(0)) + Decimal(str(row["spend"]))
        owner = spend.owner_of(raw, known)
        if owner:
            matched.add(owner)
            budgets[owner] = budgets.get(owner, Decimal(0)) + Decimal(str(row["budget"]))
        else:
            unmatched.append(row)
    missing = sorted(known - matched)
    for code in missing:
        amounts.setdefault(code, Decimal(0))
    baseline = {"asOf": source["asOf"], "sourceHash": source["sourceHash"],
                "amounts": {code: float(value) for code, value in sorted(amounts.items())}}
    outcome = spend.recompute(projects, [], baseline=baseline)
    updates = {}
    for project in projects:
        code = str(project["code"]).strip()
        updates[code] = {"yrB": float(budgets.get(code, 0)),
                         "yrBelong": "项目年度预算",
                         **outcome["updates"].get(code, {k: project.get(k) for k in spend.SPEND_FIELDS})}
    named = sum(budgets.values(), Decimal(0))
    return {"updates": updates, "baseline": baseline, "unmatched": unmatched,
            "withoutSource": missing, "matchedProjects": len(matched),
            "meta": {**outcome["meta"], "yearBudget": source["yearBudget"],
                     "namedBudget": float(named),
                     "otherBudget": float(Decimal(str(source["yearBudget"])) - named)}}
