# -*- coding: utf-8 -*-
"""检查 F1 补充文件结构：行数、重复代码、表头、MT002-2 行"""
import openpyxl, collections

wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
print("sheets:", wb.sheetnames)
ws = wb["数据"]
print(f"行数: {ws.max_row}, 列数: {ws.max_column}")
print("表头:", [ws.cell(1, c).value for c in range(1, ws.max_column + 1)])

codes = collections.Counter()
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 1).value
    if v:
        codes[str(v).strip()] += 1
dups = {c: n for c, n in codes.items() if n > 1}
print(f"\n代码总数: {sum(codes.values())}, 唯一: {len(codes)}")
print(f"重复代码: {dups}")

# 项目类型列(6)现有值
pt = collections.Counter()
for r in range(2, ws.max_row + 1):
    pt[str(ws.cell(r, 6).value or "(空)")] += 1
print(f"项目类型列分布: {dict(pt)}")

# MT002-2 相关行
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 1).value
    if v and "MT002" in str(v):
        print(f"\n行{r}: 代码={v!r} 名称={ws.cell(r,2).value!r} 规格={ws.cell(r,10).value!r} 项目类型={ws.cell(r,6).value!r}")
