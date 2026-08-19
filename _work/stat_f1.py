# -*- coding: utf-8 -*-
"""统计 F1 非空字段分布（决策批量提交策略用）"""
import openpyxl, collections

wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]

name_map = {1: "项目代码", 2: "产品名称", 3: "英文名称", 4: "立项通过时间", 5: "产品类别",
            6: "项目类型", 7: "项目阶段", 8: "项目负责人", 9: "剂型", 10: "规格",
            11: "适应症", 12: "批量", 13: "注册分类", 14: "包材", 15: "专利",
            16: "原料药外购货源情况", 17: "技术要点", 18: "成功标准", 19: "关注要点及风险点",
            20: "项目负责科室", 21: "团队成员", 22: "进度-处方工艺", 23: "进度-非临床研究",
            24: "进度-临床研究", 25: "进度-工艺验证", 26: "进度-注册申报",
            27: "进度-发补回复", 28: "进度-产品获批", 29: "总周期(月)", 30: "立项总预算",
            31: "年度预算-2025", 32: "年度预算-2026", 33: "年度预算-2027", 34: "年度预算-2028"}

print("各字段非空统计（共140条）:")
for col, nm in name_map.items():
    n = sum(1 for r in range(2, ws.max_row + 1)
            if ws.cell(r, col).value not in (None, ""))
    if n:
        print(f"  {nm}: {n}")

print("\n项目负责人 取值:")
cnt = collections.Counter()
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 8).value
    if v:
        cnt[str(v)] += 1
for k, v in cnt.most_common():
    print(f"  {k}: {v}")

print("\n项目负责科室 取值:")
cnt = collections.Counter()
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 20).value
    if v:
        cnt[str(v)] += 1
for k, v in cnt.most_common():
    print(f"  {k}: {v}")

print("\n项目阶段 取值:")
cnt = collections.Counter()
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 7).value
    if v:
        cnt[str(v)] += 1
for k, v in cnt.most_common():
    print(f"  {k}: {v}")
