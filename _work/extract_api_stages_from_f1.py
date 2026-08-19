# -*- coding: utf-8 -*-
"""从 F1 补充文件提取原料药项目阶段"""
import openpyxl, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx", data_only=True)
ws = wb["数据"]

# 提取 API 项目的阶段
api_stages = {}
for r in range(2, ws.max_row + 1):
    code = ws.cell(r, 1).value  # 项目代码
    ptype = ws.cell(r, 6).value  # 项目类型
    stage = ws.cell(r, 7).value  # 项目阶段

    if code and ptype:
        code = str(code).strip()
        ptype = str(ptype).strip()
        stage = str(stage).strip() if stage else ""

        if ptype == "API" and code:
            api_stages[code] = stage

print(f"F1 补充文件 API 项目数: {len(api_stages)}")

# 统计阶段分布
from collections import Counter
stage_counts = Counter(api_stages.values())
print(f"\n阶段分布:")
for stage, count in stage_counts.most_common():
    print(f"  {stage or '<空>'}: {count} 个")

# 输出清单
print(f"\n{'='*70}")
print(f"原料药项目阶段（从 F1 补充文件提取）")
print(f"{'='*70}")
print(f"{'项目代码':15s} | {'项目阶段'}")
print("-"*70)

for code in sorted(api_stages.keys()):
    stage = api_stages[code]
    print(f"{code:15s} | {stage or '<空>'}")

# 保存
with open(r"D:\project-PM\_work\api_stages_from_f1_supplement.json", "w", encoding="utf-8") as f:
    json.dump(api_stages, f, ensure_ascii=False, indent=2)

print(f"\n\n已保存到: api_stages_from_f1_supplement.json")
