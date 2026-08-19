# -*- coding: utf-8 -*-
"""诊断 F4 3 个文件中数字字段列的非纯数字值（列出 行+代码+列+值）"""
import openpyxl, re

FILES = [
    ("已获批", r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_已获批_补充_20260817.xlsx", {}),
    ("待已申报", r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_待已申报_补充_20260817.xlsx",
     {7: "立项管理部综合排序", 8: "中国区排序", 14: "2025米内网", 15: "中国5年利润", 16: "美国5年利润",
      17: "欧洲5年利润", 18: "总利润", 19: "研发总投入", 20: "投入产出比", 25: "总体获批家数",
      26: "汇宇排位", 47: "研发投入明细-数值", 61: "（待）已申报-排序"}),
    ("研发阶段", r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_研发阶段_补充_20260817.xlsx",
     {10: "2025米内网", 11: "中国5年利润", 12: "美国5年利润", 13: "欧洲5年利润", 14: "总利润",
      15: "研发总投入", 16: "投入产出比", 21: "总体获批家数", 22: "汇宇排位", 40: "研发投入明细-数值",
      51: "研发阶段-排序"}),
]
for pipe, path, numcols in FILES:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    for col, cname in numcols.items():
        for r in range(2, ws.max_row + 1):
            v = ws.cell(r, col).value
            if v is None or isinstance(v, (int, float)):
                continue
            s = str(v).strip()
            if s == "":
                continue
            try:
                float(s.replace(",", ""))
                continue
            except ValueError:
                code = ws.cell(r, 1).value
                print(f"[{pipe}] 行{r} {str(code).strip()!r} | {cname} = {s[:60]!r}")
