# -*- coding: utf-8 -*-
"""检查 F1 补充文件：表头 + 枚举列取值分布"""
import openpyxl, collections

wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]
headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
print("表头 (%d列):" % len(headers))
for i, h in enumerate(headers, 1):
    print(f"  {i}. {h}")

# 枚举列分布：D=项目类型(4), E=产品类别(5), F=项目阶段(6)
for col, name in [(4, "项目类型"), (5, "产品类别"), (6, "项目阶段")]:
    cnt = collections.Counter()
    for r in range(2, ws.max_row + 1):
        v = ws.cell(r, col).value
        if v not in (None, ""):
            cnt[str(v)] += 1
    print(f"\n{name} 取值分布 ({len(cnt)} 种):")
    for k, v in cnt.most_common():
        print(f"  {k!r}: {v}")

# 非空行数 + 样例行
n = sum(1 for r in range(2, ws.max_row + 1) if ws.cell(r, 1).value)
print(f"\n数据行数: {n}")
