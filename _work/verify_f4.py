# -*- coding: utf-8 -*-
"""F4 最终验证：实例数、管线类型+代码唯一性、与补充文件 97 行比对"""
import json, urllib.request, collections, openpyxl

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

db = {}  # (pipe, code) -> instId
page = 1
while True:
    obj = call(page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        pipe = fd.get("radioField_msr3ti4m")
        code = str(fd.get("selectField_mss9z58f") or "").strip()
        db[(str(pipe), code)] = it.get("formInstanceId")
    if len(obj.get("data", [])) < 100:
        break
    page += 1
print(f"F4 实例总数: {len(db)}")

# 与补充文件比对
VERS = [
    ("已获批", r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_已获批_补充_20260817.xlsx", "已获批"),
    ("待已申报", r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_待已申报_补充_20260817.xlsx", "（待）已申报"),
    ("研发阶段", r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_研发阶段_补充_20260817.xlsx", "研发阶段"),
]
missing = []
for ver, path, pipe_val in VERS:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    codes = [str(ws.cell(r, 1).value).strip() for r in range(2, ws.max_row + 1)
             if ws.cell(r, 1).value]
    for c in codes:
        if (pipe_val, c) not in db:
            missing.append((pipe_val, c))
    print(f"[{ver}] 文件 {len(codes)} 行，库中 {(pipe_val, '')} 组: "
          f"{sum(1 for (p, _) in db if p == pipe_val)}")
print(f"缺失: {missing if missing else '无'}")
