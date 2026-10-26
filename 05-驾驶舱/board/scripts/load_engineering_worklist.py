# -*- coding: utf-8 -*-
"""成都工程部清单初装：默认只读预演，--apply才写入空底单。"""
from __future__ import annotations

import argparse
import hashlib
import json
import uuid
from pathlib import Path

from openpyxl import load_workbook

from data.datasets import patch_errors
from db import engine


DEFAULT_SOURCE = Path(__file__).resolve().parents[3] / "assets" / "成都研发基地工程项目工作清单（成都工程部）.xlsx"
SOURCE_SHEET = "2#楼施工详细计划表"
SOURCE_PROGRESS_HEADER = "进度（10.23）"
FIELDS = ("sourceNo", "area", "projectName", "importance", "workItem",
          "responsibleDept", "owner", "dueText", "progressPct", "progressNote")


def parse_workbook(path: Path) -> tuple[list[dict], list[str]]:
    workbook = load_workbook(path, data_only=True)
    try:
        sheet = workbook[SOURCE_SHEET]
        headers = tuple(c.value for c in sheet[2][:10])
        if headers != ("序号", "区域", "项目名称", "重要等级", "项目", "负责部门", "负责人",
                       "预计完成时间", "完成比例", SOURCE_PROGRESS_HEADER):
            raise ValueError("源表表头已变化，请核对工程部初装映射。")
        rows, warnings = [], []
        for cells in sheet.iter_rows(min_row=3, max_row=5, max_col=10):
            values = [c.value for c in cells]
            if not any(v is not None for v in values):
                continue
            row = {field: "" if value is None else str(value)
                   for field, value in zip(FIELDS, values)}
            if not row["workItem"].strip():
                raise ValueError(f"第{cells[0].row}行缺项目内容。")
            progress = values[8]
            if progress is not None:
                if isinstance(progress, bool) or not isinstance(progress, (int, float)) or not 0 <= progress <= 1:
                    raise ValueError(f"第{cells[0].row}行的源表完成比例须为0–1。")
                row["progressPct"] = round(progress * 100, 8)
            else:
                row["progressPct"] = None
            bad = patch_errors("engineering_worklist", row)
            if bad:
                raise ValueError(f"第{cells[0].row}行校验失败：{bad}")
            for field in ("sourceNo", "area", "projectName"):
                if not row[field]:
                    warnings.append(f"第{cells[0].row}行{field}为空，原样保留")
            row["id"] = uuid.uuid5(uuid.NAMESPACE_URL,
                                  f"pm-engineering-worklist:{SOURCE_SHEET}:{cells[0].row}").hex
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
        raise ValueError("源表没有可初始化的工作项。")
    source = {"filename": args.source.name, "sheet": SOURCE_SHEET,
              "progressHeader": SOURCE_PROGRESS_HEADER,
              "sha256": hashlib.sha256(args.source.read_bytes()).hexdigest()}
    result = {"state": "dry_run", "rows": len(rows), "source": source, "fields": list(FIELDS),
              "progressPct": [r["progressPct"] for r in rows], "warnings": warnings,
              "conversion": "源表0–1乘100；日期文本、姓名及空白原样保留"}
    if args.apply:
        result.update(engine.initialize_engineering_worklist(rows, source))
        result["activeRows"] = len(engine.fetch_dataset_rows_with_keys(
            ("engineering_worklist",)).get("engineering_worklist", []))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
