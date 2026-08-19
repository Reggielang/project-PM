# -*- coding: utf-8 -*-
"""查证 F1 中 MT002-2 相关行的原始内容"""
import openpyxl

wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]
print(f"总行数: {ws.max_row}")
for r in range(2, ws.max_row + 1):
    code = ws.cell(r, 1).value
    if code and "MT002" in str(code):
        print(f"行{r}: 代码={code!r}  产品名称={ws.cell(r,2).value!r}  类别={ws.cell(r,5).value!r}")
