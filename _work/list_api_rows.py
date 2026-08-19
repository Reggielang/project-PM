# -*- coding: utf-8 -*-
"""识别 F1 中来自原料药 sheet 的行（产品非项目），列出待删除清单"""
import json, openpyxl

SRC = json.load(open(r"D:\project-PM\_work\source_full.json", encoding="utf-8"))

# 原料药三个 sheet 的代码集合（含拆分行）
api_codes = set()
for sheet, col, start in [("原料药已获批 ", "B", 2), ("原料药、辅料（待）已申报", "B", 4),
                          ("原料药、辅料研发阶段", "B", 3)]:
    for rr in SRC[sheet]["rows"][start - 1:]:
        v = rr.get(col)
        if v and str(v).strip() not in ("N/A", "NA", "/", ""):
            api_codes.add(str(v).strip())
print(f"原料药 sheet 代码数（原始）: {len(api_codes)}")
for c in sorted(api_codes):
    print(f"  {c}")

wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]
print(f"\nF1 总数据行: {ws.max_row - 1}")
api_rows = []
for r in range(2, ws.max_row + 1):
    code = str(ws.cell(r, 1).value or "").strip()
    if code in api_codes:
        api_rows.append((r, code, ws.cell(r, 2).value))
print(f"\nF1 中原料药产品行: {len(api_rows)}")
for r, code, name in api_rows:
    print(f"  行{r}: {code}  {name}")
