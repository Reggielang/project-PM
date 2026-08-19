# -*- coding: utf-8 -*-
"""生成负责人/科室映射表模板（用户填空用）"""
import openpyxl, collections

wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]

people = collections.Counter()
depts = collections.Counter()
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 8).value
    if v:
        people[str(v).strip()] += 1
    v = ws.cell(r, 20).value
    if v:
        depts[str(v).strip()] += 1

out = openpyxl.Workbook()
ws1 = out.active
ws1.title = "项目负责人"
ws1.append(["姓名", "钉钉userId", "涉及项目数"])
for name, n in people.most_common():
    ws1.append([name, "", n])
ws1.column_dimensions["A"].width = 14
ws1.column_dimensions["B"].width = 22
ws1.column_dimensions["C"].width = 12

ws2 = out.create_sheet("项目负责科室")
ws2.append(["科室简称", "钉钉部门ID", "涉及项目数"])
for name, n in depts.most_common():
    ws2.append([name, "", n])
ws2.column_dimensions["A"].width = 14
ws2.column_dimensions["B"].width = 22
ws2.column_dimensions["C"].width = 12

out.save(r"D:\project-PM\assets\补充文件\映射表模板_负责人科室_20260817.xlsx")
print("人员清单:")
for name, n in people.most_common():
    print(f"  {name}: {n}个项目")
print("科室清单:")
for name, n in depts.most_common():
    print(f"  {name}: {n}个项目")
print("模板已保存: assets\\补充文件\\映射表模板_负责人科室_20260817.xlsx")
