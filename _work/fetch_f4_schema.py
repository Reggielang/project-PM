# -*- coding: utf-8 -*-
"""拉取 F4 表单定义 + 打印 3 个 F4 补充文件列结构"""
import json, urllib.request, openpyxl

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F4 = "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

# 1) F4 表单定义
req = urllib.request.Request(
    f"https://api.dingtalk.com/v1.0/yida/forms/definitions/{APP}/{FORM_F4}?systemToken={T}&userId={U}",
    headers={"x-acs-dingtalk-access-token": tok})
d = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
print("=== F4 表单字段（componentName=控件类型, zh_CN=中文名）===")
for item in d.get("result", []):
    lab = item.get("label") or {}
    if isinstance(lab, dict):
        name = lab.get("zh_CN") or ""
    else:
        name = str(lab)
    fid = item.get("fieldId")
    comp = item.get("componentName")
    if fid or comp == "FormContainer":
        print(f"{fid} | {comp} | {name}")
open(r"D:\project-PM\_work\f4_schema.json", "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=1))

# 2) F4 补充文件列结构
import glob, os
print("\n=== F4 补充文件 ===")
for f in glob.glob(r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单*.xlsx"):
    wb = openpyxl.load_workbook(f)
    ws = wb[wb.sheetnames[0]]
    print(f"\n{f.split(chr(92))[-1]}: sheet={wb.sheetnames[0]}, 行={ws.max_row}, 列={ws.max_column}")
    print("  表头:", [ws.cell(1, c).value for c in range(1, min(ws.max_column, 70) + 1)])
