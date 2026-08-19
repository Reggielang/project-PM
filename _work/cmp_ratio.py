# -*- coding: utf-8 -*-
"""对比源文件投入产出比 vs 系统当前值（待已申报+研发阶段）"""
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

# 系统当前值
db = {}
page = 1
while True:
    obj = call(page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        pipe = str(fd.get("radioField_msr3ti4m") or "")
        if pipe not in ("（待）已申报", "研发阶段"):
            continue
        code = str(fd.get("selectField_mss9z58f") or "").strip()
        db[code] = {"pipe": pipe, "lt": fd.get("numberField_msr8w7lt"),
                    "lp": fd.get("numberField_msr8w7lp"), "lr": fd.get("numberField_msr8w7lr")}
    if len(obj.get("data", [])) < 100:
        break
    page += 1

# 源文件：找投入产出比列
wb = openpyxl.load_workbook(SRC, data_only=True)
for sheet in wb.sheetnames:
    ws = wb[sheet]
    # 表头行找"投入产出比"
    header_row = None
    ratio_col = None
    for r in range(1, 5):
        for c in range(1, ws.max_column + 1):
            v = str(ws.cell(r, c).value or "")
            if "投入产出比" in v:
                header_row, ratio_col = r, c
                break
        if ratio_col:
            break
    if not ratio_col:
        continue
    print(f"\n===== sheet: {sheet} (投入产出比列={ratio_col}, 表头行={header_row}) =====")
    for r in range(header_row + 1, ws.max_row + 1):
        code = str(ws.cell(r, 2).value or "").strip() or str(ws.cell(r, 3).value or "").strip()
        if not code:
            continue
        src_val = ws.cell(r, ratio_col).value
        cur = db.get(code)
        if not cur:
            continue
        print(f"{code:22s} 源={src_val!r:20s} 系统={cur['lt']!r:20s} "
              f"(lp={cur['lp']!r}, lr={cur['lr']!r})")
