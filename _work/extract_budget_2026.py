# -*- coding: utf-8 -*-
"""从5个预算文件中提取各项目的2026年度预算（研发投入合计）"""
import openpyxl, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

files = [
    r"D:\project-PM\assets\2026年预算-化药所（项目）-一所一室.xlsx",
    r"D:\project-PM\assets\2026年预算-化药所（项目）-一所二室.xlsx",
    r"D:\project-PM\assets\2026年预算-化药所（项目） -一所三室.xlsx",
    r"D:\project-PM\assets\2026年预算-化药所（项目） -一所四室.xlsx",
    r"D:\project-PM\assets\2026年预算-化药所（项目）- 药理部.xlsx",
]

results = []

for filepath in files:
    print(f"\n处理: {filepath.split('\\')[-1]}")
    try:
        wb = openpyxl.load_workbook(filepath, data_only=True)
        sheet_names = wb.sheetnames
        print(f"  Sheet列表: {sheet_names}")

        # 找"项目汇总（分项目）"sheet
        target_sheet = None
        for name in sheet_names:
            if "项目汇总" in name or "分项目" in name:
                target_sheet = name
                break

        if not target_sheet:
            print(f"  ✗ 未找到'项目汇总（分项目）'sheet")
            continue

        print(f"  目标sheet: {target_sheet}")
        ws = wb[target_sheet]

        # 查找第12行"研发投入合计（元）"
        # 先打印前几行看结构
        print(f"  前15行内容:")
        for r in range(1, min(16, ws.max_row + 1)):
            row_data = []
            for c in range(1, min(6, ws.max_column + 1)):
                val = ws.cell(r, c).value
                if val:
                    row_data.append(f"C{c}={val}")
            if row_data:
                print(f"    行{r}: {', '.join(row_data)}")

        # 提取第12行的项目代码和预算值
        # 假设结构：某列是项目代码，某列是预算金额
        # 需要根据实际结构调整列号
        print(f"\n  第12行详细:")
        for c in range(1, min(20, ws.max_column + 1)):
            val = ws.cell(12, c).value
            if val:
                print(f"    列{c}: {val}")

        wb.close()
    except Exception as e:
        print(f"  ✗ 错误: {e}")

print("\n\n完成初步探查")
