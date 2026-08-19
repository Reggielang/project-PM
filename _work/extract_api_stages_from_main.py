# -*- coding: utf-8 -*-
"""从主源文件提取原料药项目阶段"""
import openpyxl, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

wb = openpyxl.load_workbook(
    r"D:\project-PM\assets\化学药物研究所研发优先顺序表-立项管理部-2026.7.1-发送群组更新_1.xlsx",
    data_only=True
)

# 原料药的 sheet 和对应的阶段名
api_sheets = [
    ("原料药已获批 ", "已获批"),
    ("原料药、辅料（待）已申报", "（待）已申报"),
    ("原料药、辅料研发阶段", "研发阶段"),
    ("历史终止、暂停或暂缓原料药、辅料项目", "历史终止、暂停或暂缓"),
]

api_stages = {}

for sheet_name, stage_name in api_sheets:
    if sheet_name not in wb.sheetnames:
        print(f"⚠ Sheet '{sheet_name}' 不存在")
        continue

    ws = wb[sheet_name]
    print(f"\n处理: {sheet_name} → {stage_name}")

    # 找项目代码列（通常是第一列或第二列）
    # 先打印前几行看结构
    print(f"  前 3 行:")
    for r in range(1, min(4, ws.max_row + 1)):
        row_data = []
        for c in range(1, min(6, ws.max_column + 1)):
            val = ws.cell(r, c).value
            if val:
                row_data.append(f"C{c}={val}")
        if row_data:
            print(f"    行{r}: {', '.join(row_data)}")

    # 提取项目代码（假设在第 2 列，代码格式如 AC051-A）
    count = 0
    for r in range(2, ws.max_row + 1):
        code = ws.cell(r, 2).value  # 尝试第 2 列
        if not code:
            code = ws.cell(r, 1).value  # 或第 1 列

        if code:
            code = str(code).strip()
            # 检查是否是 API 项目代码（通常以 -A 结尾或特定格式）
            if code and (code.endswith("-A") or "-F-" in code or code in ["GO086-A", "GO086-F"]):
                api_stages[code] = stage_name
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
print(f"\n{'项目代码':15s} | {'项目阶段'}")
print("-"*70)
for code in sorted(api_stages.keys()):
    print(f"{code:15s} | {api_stages[code]}")

# 保存
with open(r"D:\project-PM\_work\api_stages_from_main_source.json", "w", encoding="utf-8") as f:
    json.dump(api_stages, f, ensure_ascii=False, indent=2)

print(f"\n\n已保存到: api_stages_from_main_source.json")
