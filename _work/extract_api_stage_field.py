# -*- coding: utf-8 -*-
"""从主源文件读取原料药项目阶段字段"""
import openpyxl, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

wb = openpyxl.load_workbook(
    r"D:\project-PM\assets\化学药物研究所研发优先顺序表-立项管理部-2026.7.1-发送群组更新_1.xlsx",
    data_only=True
)

# 原料药的 sheet
api_sheets = [
    "原料药已获批 ",
    "原料药、辅料（待）已申报",
    "原料药、辅料研发阶段",
    "历史终止、暂停或暂缓原料药、辅料项目"
]

api_stages = {}

for sheet_name in api_sheets:
    if sheet_name not in wb.sheetnames:
        continue

    ws = wb[sheet_name]
    print(f"\n处理: {sheet_name}")

    # 找"原料药研发阶段"或类似字段
    stage_col = None
    for c in range(1, ws.max_column + 1):
        header = ws.cell(1, c).value
        if header and ("阶段" in str(header) or "研发" in str(header)):
            print(f"  找到阶段字段: 列{c} = {header}")
            stage_col = c
            break

    if not stage_col:
        print(f"  未找到阶段字段")
        continue

    # 提取数据
    count = 0
    for r in range(2, ws.max_row + 1):
        code = ws.cell(r, 2).value  # 产品代码
        stage = ws.cell(r, stage_col).value

        if code and stage:
            code = str(code).strip()
            stage = str(stage).strip()
            # 只处理 API 项目代码（-A 结尾）
            if code.endswith("-A") or "-F-" in code:
                api_stages[code] = stage
                count += 1

    print(f"  提取: {count} 个项目")

print(f"\n\n{'='*70}")
print(f"总计: {len(api_stages)} 个 API 项目")
print(f"{'='*70}")

# 统计阶段分布
from collections import Counter
stage_counts = Counter(api_stages.values())
print(f"\n阶段分布:")
for stage, count in stage_counts.most_common():
    print(f"  {stage}: {count} 个")

# 输出清单
print(f"\n{'项目代码':15s} | {'原料药研发阶段'}")
print("-"*70)
for code in sorted(api_stages.keys()):
    print(f"{code:15s} | {api_stages[code]}")

# 保存
with open(r"D:\project-PM\_work\api_stages_from_field.json", "w", encoding="utf-8") as f:
    json.dump(api_stages, f, ensure_ascii=False, indent=2)

print(f"\n\n已保存到: api_stages_from_field.json")
