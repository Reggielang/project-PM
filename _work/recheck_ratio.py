# -*- coding: utf-8 -*-
"""重新读取源文件投入产出比列（data_only 强制刷新），对比系统当前值"""
import json, urllib.request, sys, io, openpyxl
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

SRC = r"D:\project-PM\assets\化学药物研究所研发优先顺序表-立项管理部-2026.7.1-发送群组更新_1.xlsx"
APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F4 = "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def call(page, size=100):
    body = json.dumps({"formUuid": FORM_F4, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

db = {}
page = 1
while True:
    obj = call(page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        pipe = str(fd.get("radioField_msr3ti4m") or "")
        if pipe not in ("（待）已申报", "研发阶段"):
            continue
        db[str(fd.get("selectField_mss9z58f") or "").strip()] = {"pipe": pipe,
                                                                 "lt": fd.get("numberField_msr8w7lt")}
    if len(obj.get("data", [])) < 100:
        break
    page += 1

wb = openpyxl.load_workbook(SRC, data_only=True)
for sheet, col, code_col in (("制剂（待）已申报（整合）", 33, 1), ("制剂研发阶段 ", 34, 2)):
    ws = wb[sheet]
    print(f"\n===== {sheet} (投入产出比列={col}, 代码列={code_col}) =====")
    n = 0
    for r in range(2, ws.max_row + 1):
        code = str(ws.cell(r, code_col).value or "").strip()
        if not code:
            continue
        src_val = ws.cell(r, col).value
        cur = db.get(code)
        if not cur:
            continue
        n += 1
        diff = "" if (src_val == cur["lt"] or (src_val is None and cur["lt"] is None)) else "  <<< 不同!"
        print(f"{code:22s} 源={src_val!r:24s} 系统={cur['lt']!r:20s}{diff}")
    print(f"共 {n} 条")
