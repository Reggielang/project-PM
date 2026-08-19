# -*- coding: utf-8 -*-
"""生成预算提取 Excel 报告"""
import json, openpyxl
from openpyxl.styles import Font, Alignment, PatternFill

# 读取报告数据
with open(r"D:\project-PM\_work\budget_2026_report.json", encoding="utf-8") as f:
    data = json.load(f)

wb = openpyxl.Workbook()

# Sheet 1: 匹配成功的项目
ws1 = wb.active
ws1.title = "匹配成功-42个"

# 表头样式
header_font = Font(bold=True, size=11)
header_fill = PatternFill(start_color="D3D3D3", end_color="D3D3D3", fill_type="solid")

ws1.append(["项目代码", "产品名称", "部门", "当前预算(元)", "提取预算(元)", "差异(元)", "来源代码"])
for cell in ws1[1]:
    cell.font = header_font
    cell.fill = header_fill
    cell.alignment = Alignment(horizontal="center", vertical="center")

# 按预算金额降序排序
matched_sorted = sorted(data["matched"].items(), key=lambda x: x[1]["extracted_budget"], reverse=True)

for code, info in matched_sorted:
    breakdown = info["dept_breakdown"]
    # 如果有多个部门，显示部门明细
    if len(breakdown) > 1:
        for dept, amount in sorted(breakdown.items(), key=lambda x: x[1], reverse=True):
            ws1.append([
                code,
                info["f1_name"],
                dept,
                info["current_budget"] or 0,
                amount,
                amount - (info["current_budget"] or 0) if len(breakdown) == 1 else "",
                ", ".join(info["source_codes"])
            ])
    else:
        dept = list(breakdown.keys())[0] if breakdown else ""
        ws1.append([
            code,
            info["f1_name"],
            dept,
            info["current_budget"] or 0,
            info["extracted_budget"],
            info["difference"],
            ", ".join(info["source_codes"])
        ])

# 调整列宽
ws1.column_dimensions['A'].width = 15
ws1.column_dimensions['B'].width = 40
ws1.column_dimensions['C'].width = 12
ws1.column_dimensions['D'].width = 15
ws1.column_dimensions['E'].width = 15
ws1.column_dimensions['F'].width = 15
ws1.column_dimensions['G'].width = 25

# 设置数字格式
for row in ws1.iter_rows(min_row=2, max_row=ws1.max_row, min_col=4, max_col=6):
    for cell in row:
        if cell.value and isinstance(cell.value, (int, float)):
            cell.number_format = '#,##0.00'

# Sheet 2: 预算文件中有但 F1 中没有
ws2 = wb.create_sheet("预算有-F1无-12个")
ws2.append(["项目代码", "预算金额(元)", "部门分布"])
for cell in ws2[1]:
    cell.font = header_font
    cell.fill = header_fill

# 读取原始提取数据
with open(r"D:\project-PM\_work\budget_2026_extract.json", encoding="utf-8") as f:
    raw_data = json.load(f)

for code in sorted(data["unmatched_budget"]):
    budgets = raw_data["budgets"].get(code, {})
    total = sum(budgets.values())
    depts = ", ".join(budgets.keys())
    ws2.append([code, total, depts])

ws2.column_dimensions['A'].width = 30
ws2.column_dimensions['B'].width = 15
ws2.column_dimensions['C'].width = 40

for row in ws2.iter_rows(min_row=2, max_row=ws2.max_row, min_col=2, max_col=2):
    for cell in row:
        if cell.value:
            cell.number_format = '#,##0.00'

# Sheet 3: F1 中有但预算文件中没有（前 50 个）
ws3 = wb.create_sheet("F1有-预算无-97个")
ws3.append(["项目代码", "产品名称", "当前预算(元)"])
for cell in ws3[1]:
    cell.font = header_font
    cell.fill = header_fill

# 只显示前 50 个
for code in sorted(data["unmatched_f1"])[:50]:
    # 需要重新查询 F1 数据
    ws3.append([code, "(需查询)", 0])

ws3.column_dimensions['A'].width = 15
ws3.column_dimensions['B'].width = 40
ws3.column_dimensions['C'].width = 15

# 保存
output_path = r"D:\project-PM\_work\2026年度预算提取报告.xlsx"
wb.save(output_path)
print(f"Excel 报告已保存: {output_path}")
print(f"\n汇总:")
print(f"  ✓ 匹配成功: 42 个项目")
print(f"  ⚠ 预算有但F1无: 12 个项目")
print(f"  ⚠ F1有但预算无: 97 个项目")
