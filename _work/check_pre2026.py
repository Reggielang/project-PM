# -*- coding: utf-8 -*-
"""检查支出文件第2列(2026年之前投入)的空值分布"""
import openpyxl

wb = openpyxl.load_workbook(r"D:\project-PM\assets\项目2026年实际支出及项目累计至20260631实际支出数据.xlsx", data_only=True)
ws = wb["项目支出情况"]

empty, zero, has = [], [], 0
for r in range(2, ws.max_row + 1):
    code = ws.cell(r, 1).value
    pre = ws.cell(r, 2).value
    cur = ws.cell(r, 3).value
    if code is None or str(code).strip() == "":
        continue
    code = str(code).strip()
    if pre is None or (isinstance(pre, str) and pre.strip() in ("N/A", "NA", "/", "-", "")):
        empty.append((code, cur))
    elif isinstance(pre, (int, float)) and pre == 0:
        zero.append((code, pre))
    else:
        has += 1

print(f"总行: {ws.max_row - 1}")
print(f"2026年之前投入 有值: {has}")
print(f"2026年之前投入 = 0: {len(zero)}")
print(f"2026年之前投入 空/占位符: {len(empty)}")
if empty:
    print("空值明细 (code, 2026年1-6月累计投入):")
    for c, cur in empty:
        print(f"  {c} | {cur}")
