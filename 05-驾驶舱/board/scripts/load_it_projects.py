# -*- coding: utf-8 -*-
"""IT源表初装：默认预演，--apply 才在空底单中写入。"""
from __future__ import annotations

import argparse
import json
import uuid
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.datetime import from_excel

from data.datasets import patch_errors
from db import engine


DEFAULT_SOURCE = Path(__file__).resolve().parents[3] / "assets" / "IT信息技术室在建项目汇总.xlsx"
FIELDS = ("sourceNo", "site", "requestDept", "projectName", "priority", "completionCriteria",
          "dueText", "itOwner", "businessOwner", "currentStage", "progressPct", "currentDone",
          "nextPlan", "remarks")


def parse_workbook(path: Path) -> tuple[list[dict], list[str]]:
    workbook = load_workbook(path, data_only=True)
    try:
        sheet = workbook["Sheet1"]
        rows, warnings, identities = [], [], set()
        for cells in sheet.iter_rows(min_row=4, max_col=14):
            values = [cell.value for cell in cells]
            if not any(value is not None for value in values):
                continue
            if not values[3]:
                raise ValueError(f"第{cells[0].row}行有内容但没有在建项目名称。")
            row = {field: "" if value is None else str(value)
                   for field, value in zip(FIELDS, values)}
            due = values[6]
            if isinstance(due, (int, float)):
                due = from_excel(due, workbook.epoch)
            if isinstance(due, (datetime, date)):
                row["dueText"] = due.strftime("%Y-%m-%d")
            progress = values[10]
            if progress is not None:
                if isinstance(progress, bool) or not isinstance(progress, (int, float)) or not 0 <= progress <= 1:
                    raise ValueError(f"第{cells[0].row}行的源表进度必须为0–1。")
                row["progressPct"] = round(progress * 100, 8)
            else:
                row["progressPct"] = None
            if not row["sourceNo"]:
                warnings.append(f"第{cells[0].row}行缺序号，原样留空")
            row["reportYm"] = "2026-09"
            identity = row["site"] + "\0" + row["projectName"]
            if identity in identities:
                raise ValueError(f"第{cells[0].row}行的基地和项目名称重复。")
            identities.add(identity)
            bad = patch_errors("it_projects", row, previous=row)  # 专项源表保留历史阶段原文。
            if bad or not row["site"].strip():
                raise ValueError(f"第{cells[0].row}行校验失败：{bad or '缺所属基地'}")
            row["id"] = uuid.uuid5(uuid.NAMESPACE_URL, "pm-it-project:" + identity).hex
            rows.append(row)
        return rows, warnings
    finally:
        workbook.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    rows, warnings = parse_workbook(args.source)
    if not rows:
        raise ValueError("源表没有可初始化的项目。")
    result = {"state": "dry_run", "rows": len(rows), "reportYm": "2026-09",
              "fields": list(FIELDS), "warnings": warnings,
              "conversion": "Excel日期按工作簿日期系统转YYYY-MM-DD；11月/12月保留；进度0–1乘100"}
    if args.apply:
        result.update(engine.initialize_it_projects(rows))
        actual = len(engine.fetch_dataset_rows_with_keys(("it_projects",)).get("it_projects", []))
        result["activeRows"] = actual
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
