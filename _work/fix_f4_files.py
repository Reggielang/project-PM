# -*- coding: utf-8 -*-
"""F4 补充文件修正：
1) 已获批版: 代码 'MT002-2\\n25mg/1ml' -> 'MT002-2'（与 F1 库一致，规格放原研列？不，规格无列，仅修代码）
2) 研发版: HY-1016 立项通过时间 '2023-01' -> '2023-01-01'
注: 仅修正明显错误单元格，不动其他数据"""
import openpyxl

f1 = r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_已获批_补充_20260817.xlsx"
wb = openpyxl.load_workbook(f1)
ws = wb[wb.sheetnames[0]]
fixed = 0
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 1).value
    if v and str(v).strip() == "MT002-2\n25mg/1ml":
        ws.cell(r, 1).value = "MT002-2"
        print(f"[已获批] 行{r}: MT002-2\\n25mg/1ml -> MT002-2")
        fixed += 1
wb.save(f1)
print(f"[已获批] 修正 {fixed} 处")

f2 = r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_研发阶段_补充_20260817.xlsx"
wb = openpyxl.load_workbook(f2)
ws = wb[wb.sheetnames[0]]
fixed = 0
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 5).value
    if v and str(v).strip() == "2023-01":
        ws.cell(r, 5).value = "2023-01-01"
        print(f"[研发] 行{r}: 2023-01 -> 2023-01-01")
        fixed += 1
wb.save(f2)
print(f"[研发] 修正 {fixed} 处")
