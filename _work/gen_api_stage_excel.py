# -*- coding: utf-8 -*-
"""生成原料药项目阶段 Excel 清单"""
import json, openpyxl
from openpyxl.styles import Font, PatternFill

# 读取数据
with open(r"D:\project-PM\_work\task_a_api_stages.json", encoding="utf-8") as f:
    data = json.load(f)

wb = openpyxl.Workbook()
ws = wb.active
ws.title = "原料药项目阶段-48个"

# 表头样式
header_font = Font(bold=True, size=11)
header_fill = PatternFill(start_color="D3D3D3", end_color="D3D3D3", fill_type="solid")

ws.append(["项目代码", "F1 当前值", "F5 值（建议填入）", "备注"])
for cell in ws[1]:
    cell.font = header_font
    cell.fill = header_fill

# 按项目代码排序
matched = sorted(data["matched"], key=lambda x: x["code"])

for m in matched:
    ws.append([
        m["code"],
        m["f1_current"] or "",
        m["f5_stage"],
        "从F5复制"
    ])

# 调整列宽
ws.column_dimensions['A'].width = 15
ws.column_dimensions['B'].width = 20
ws.column_dimensions['C'].width = 20
ws.column_dimensions['D'].width = 15

# 统计
from collections import Counter
stage_counts = Counter(m["f5_stage"] for m in matched)
print(f"阶段分布：")
for stage, count in stage_counts.most_common():
    print(f"  {stage}: {count} 个")

# 保存
output_path = r"D:\project-PM\_work\Task A 补充-原料药项目阶段清单.xlsx"
wb.save(output_path)
print(f"\n✓ 已保存: {output_path}")
print(f"✓ 共 48 个项目，全部从 F5 复制")
