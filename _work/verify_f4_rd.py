# -*- coding: utf-8 -*-
"""F4 研发阶段明细最终全量验证：25 条状态核对"""
import json, urllib.request, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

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

rows_by_code = {}
page = 1
while True:
    obj = call(page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        if str(fd.get("radioField_msr3ti4m") or "") != "研发阶段":
            continue
        code = str(fd.get("selectField_mss9z58f") or "").strip()
        rows_by_code[code] = fd.get("tableField_mssjr33j") or []
    if len(obj.get("data", [])) < 100:
        break
    page += 1

print(f"研发阶段实例总数: {len(rows_by_code)}")
issues = []
for code in sorted(rows_by_code):
    rows = rows_by_code[code]
    cells = [(r.get("textField_mssjr33l"), r.get("numberField_mssjr33k")) for r in rows]
    nval = sum(1 for _, v in cells if v not in (None, ""))
    flag = ""
    if len(rows) == 1:
        flag = "单行"
    elif len(rows) > 1:
        # 多行时检查：说明行（无值）不得排在数值行之前
        for i, (t, v) in enumerate(cells):
            if v in (None, "") and i < nval and nval >= 1:
                flag = f"!! 说明行在数值行前(第{i+1}行)"
    if flag:
        print(f"[{flag:18s}] {code}: {cells}")
    else:
        print(f"[{'OK' if len(rows) > 1 else '单行'}] {code}: {len(rows)}行")
print("\n检查完成")
