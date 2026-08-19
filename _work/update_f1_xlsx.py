# -*- coding: utf-8 -*-
"""F1 补充文件更新为终版 139 行（对齐库内）：
1) 备份原文件到 _work
2) 行32 MT002-2\\n25mg/1ml -> 代码=MT002-2、规格=25mg/1ml（已获批数据，用户确认）
3) 删除研发表 MT002-2 行（行63，25mg/ml、50mg/ml）
4) 项目类型列(6)：48 个原料药代码 -> API，其余制剂 -> 普通制剂"""
import shutil, openpyxl

SRC = r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx"
shutil.copy2(SRC, r"D:\project-PM\_work\F1-项目主数据表_补充_原始140行_备份.xlsx")

API_CODES = """AC051-A AM059-A AV319-A AZ004-A BO008-A BU094-A CA026-A CA060-A CA214-A CL167-A
CY018-A CY062-A DE097-A ER175-A ET142-A FC181-A FD242-A FL058-A GO086-1-F-1 GO086-1-F-2
GO086-A GO086-F HY-2003-A IF145-A IN323-A IR012-A IX239-A LA114-A LA231-A LO141-A ME093-A
ME187-A ME220-A MI067-A MO156-A MT002-A NI225-A NU243-A OL293-A OR200-A PA280-A RO170-A
SO053-A SU083-A SZ273-A TH075-A TR285-A ZO014-A""".split()
api_set = set(API_CODES)

wb = openpyxl.load_workbook(SRC)
ws = wb["数据"]

# 1) 修正行32（代码=MT002-2\n25mg/1ml）
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 1).value
    if v and str(v).strip() == "MT002-2\n25mg/1ml":
        ws.cell(r, 1).value = "MT002-2"
        ws.cell(r, 10).value = "25mg/1ml"
        print(f"行{r}: 代码修正为 MT002-2，规格=25mg/1ml")

# 2) 删除研发表 MT002-2 行（代码=MT002-2 且 规格=25mg/ml(0.3~1.0ml)、50mg/ml...）
del_rows = []
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 1).value
    spec = ws.cell(r, 10).value
    if v and str(v).strip() == "MT002-2" and spec and "25mg/ml" in str(spec):
        del_rows.append(r)
        print(f"行{r}: 删除研发表 MT002-2（规格={spec!r}）")
for r in sorted(del_rows, reverse=True):
    ws.delete_rows(r)

# 3) 项目类型列(6)
api_n = form_n = 0
for r in range(2, ws.max_row + 1):
    code = ws.cell(r, 1).value
    if not code:
        continue
    code = str(code).strip()
    if code in api_set:
        ws.cell(r, 6).value = "API"
        api_n += 1
    else:
        ws.cell(r, 6).value = "普通制剂"
        form_n += 1
print(f"项目类型: API={api_n}, 普通制剂={form_n}")

wb.save(SRC)
print(f"\n保存完成: {SRC}")
print(f"数据行: {ws.max_row - 1} (应=139)")
