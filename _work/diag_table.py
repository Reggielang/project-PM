# -*- coding: utf-8 -*-
"""诊断：dump SE322 / CA288 原始 tableField 结构，对比正常/异常行的 numberField 形态"""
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

WANT = ("SE322", "CA288", "GO086")
page = 1
while True:
    obj = call(page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        pipe = str(fd.get("radioField_msr3ti4m") or "")
        code = str(fd.get("selectField_mss9z58f") or "").strip()
        if pipe == "研发阶段" and any(code.startswith(w) for w in WANT):
            print(f"\n===== {code} ({it.get('formInstanceId')}) =====")
            print(json.dumps(fd.get("tableField_mssjr33j"), ensure_ascii=False, indent=1))
    if len(obj.get("data", [])) < 100:
        break
    page += 1
