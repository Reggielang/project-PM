# -*- coding: utf-8 -*-
"""查看 F1 补充文件代表性记录（PE003 及类别为标准选项的行）"""
import openpyxl

wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]
hdr = [ws.cell(1, c).value for c in range(1, 11)]
print("列: 1项目代码 2产品名称 3英文名称 4立项时间 5产品类别 6项目类型 7项目阶段 8负责人 9剂型 10规格\n")

def show(r):
    vals = [ws.cell(r, c).value for c in range(1, 22)]
    print(f"--- 行{r}: {vals[0]} ---")
    for h, v in zip(hdr, vals[:10]):
        print(f"  {h}: {v!r}")
    print(f"  11适应症: {vals[10]!r}  12批量: {vals[11]!r}  13注册分类: {vals[12]!r}  14包材: {vals[13]!r}  15专利: {vals[14]!r}")
    print(f"  16外购货源: {vals[15]!r}  17技术要点: {vals[16]!r}  18成功标准: {vals[17]!r}  19关注要点: {vals[18]!r}")
    print(f"  20科室: {vals[19]!r}  21团队成员: {vals[20]!r}")

# PE003
for r in range(2, ws.max_row + 1):
    if ws.cell(r, 1).value == "PE003":
        show(r)
        break
# 标准类别的行
for r in range(2, ws.max_row + 1):
    if ws.cell(r, 5).value == "抗肿瘤及肿瘤相关" and ws.cell(r, 2).value:
        show(r)
        break
