# -*- coding: utf-8 -*-
"""提取所有项目2026年度预算"""
import openpyxl, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

files = [
    (r"D:\project-PM\assets\2026年预算-化药所（项目）-一所一室.xlsx", "一所一室"),
    (r"D:\project-PM\assets\2026年预算-化药所（项目）-一所二室.xlsx", "一所二室"),
    (r"D:\project-PM\assets\2026年预算-化药所（项目） -一所三室.xlsx", "一所三室"),
    (r"D:\project-PM\assets\2026年预算-化药所（项目） -一所四室.xlsx", "一所四室"),
    (r"D:\project-PM\assets\2026年预算-化药所（项目）- 药理部.xlsx", "药理部"),
]

all_budgets = {}  # {project_code: {dept: budget, ...}}

for filepath, dept in files:
    print(f"\n{'='*60}")
    print(f"处理: {dept}")
    print(f"{'='*60}")

    wb = openpyxl.load_workbook(filepath, data_only=True)
    ws = wb["项目汇总（分项目）"]

    # 查看第8-9行找项目代码
    print("\n第8行（表头）:")
    row8 = {}
    for c in range(1, min(30, ws.max_column + 1)):
        val = ws.cell(8, c).value
        if val:
            row8[c] = val
            print(f"  列{c}: {val}")

    print("\n第9行:")
    row9 = {}
    for c in range(1, min(30, ws.max_column + 1)):
        val = ws.cell(9, c).value
        if val:
            row9[c] = val
            print(f"  列{c}: {val}")

    # 第12行是研发投入合计
    print("\n第12行（研发投入合计）:")
    row12 = {}
    for c in range(1, min(30, ws.max_column + 1)):
        val = ws.cell(12, c).value
        if val is not None:
            row12[c] = val
            print(f"  列{c}: {val}")

    # 尝试匹配项目代码
    # 假设：第8行或第9行有项目代码，第12行对应列是预算
    print("\n提取项目预算:")
    for c in range(6, min(30, ws.max_column + 1)):
        # 从第8行或第9行获取项目代码
        code = row8.get(c) or row9.get(c)
        budget = row12.get(c)

        if code and budget:
            code_str = str(code).strip()
            # 过滤掉非项目代码的值
            if code_str and code_str not in ["序号", "类别", "部门/阶段", "涉及填列部门", "预算项目", "预算部门"]:
                print(f"  {code_str}: {budget}")
                if code_str not in all_budgets:
                    all_budgets[code_str] = {}
                all_budgets[code_str][dept] = budget

    wb.close()

# 保存结果
output = {
    "summary": f"共提取 {len(all_budgets)} 个项目",
    "budgets": all_budgets
}

with open(r"D:\project-PM\_work\budget_2026_extract.json", "w", encoding="utf-8") as f:
    json.dump(output, f, ensure_ascii=False, indent=2)

print(f"\n\n{'='*60}")
print(f"提取完成: {len(all_budgets)} 个项目")
print(f"结果已保存到: budget_2026_extract.json")
print(f"{'='*60}")
