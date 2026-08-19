# -*- coding: utf-8 -*-
"""生成原料药项目阶段 Excel 清单（从主源文件）"""
import json, openpyxl
from openpyxl.styles import Font, PatternFill

# 读取匹配结果
with open(r"D:\project-PM\_work\api_stages_matched.json", encoding="utf-8") as f:
    data = json.load(f)

wb = openpyxl.Workbook()
ws = wb.active
ws.title = "原料药项目阶段-48个"

# 表头样式
header_font = Font(bold=True, size=11)
header_fill = PatternFill(start_color="D3D3D3", end_color="D3D3D3", fill_type="solid")

ws.append(["项目代码", "F1 当前值", "主源文件值", "建议映射（需确认）", "备注"])
for cell in ws[1]:
    cell.font = header_font
    cell.fill = header_fill

# 映射建议
mapping_suggestions = {
    "已获批": "已获批",
    "（待）已申报": "申报资料撰写及稳定性考察",
    "研发阶段": "待启动"
}

# 按项目代码排序
matched = sorted(data["matched"], key=lambda x: x["code"])

for m in matched:
    source_stage = m["stage"]
    suggested = mapping_suggestions.get(source_stage, "?")
    ws.append([
        m["code"],
        "",  # F1 当前值（全部为空）
        source_stage,
        suggested,
        "从主源文件提取"
    ])

# 调整列宽
ws.column_dimensions['A'].width = 15
ws.column_dimensions['B'].width = 15
ws.column_dimensions['C'].width = 20
ws.column_dimensions['D'].width = 25
ws.column_dimensions['E'].width = 20

# 统计
from collections import Counter
stage_counts = Counter(m["stage"] for m in matched)
print(f"阶段分布:")
for stage, count in stage_counts.most_common():
    print(f"  {stage}: {count} 个")

# 保存
output_path = r"D:\project-PM\_work\Task A 补充-原料药项目阶段清单（主源文件）.xlsx"
wb.save(output_path)
print(f"\n✓ 已保存: {output_path}")
print(f"✓ 共 48 个项目")
print(f"\n⚠️ 建议映射（需确认）:")
print(f"  已获批 → 已获批")
print(f"  （待）已申报 → 申报资料撰写及稳定性考察")
print(f"  研发阶段 → 待启动")
