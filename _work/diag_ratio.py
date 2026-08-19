# -*- coding: utf-8 -*-
"""诊断：拉取待已申报/研发阶段实例完整 formData，定位投入产出比字段"""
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

page = 1
shown = 0
while True:
    obj = call(page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        pipe = str(fd.get("radioField_msr3ti4m") or "")
        if pipe not in ("（待）已申报", "研发阶段"):
            continue
        code = str(fd.get("selectField_mss9z58f") or "").strip()
        if shown < 3:
            print(f"\n===== {pipe} {code} ({it.get('formInstanceId')}) 全部字段 =====")
            for k, v in fd.items():
                s = json.dumps(v, ensure_ascii=False) if not isinstance(v, (str, int, float, type(None))) else repr(v)
                print(f"  {k} = {s[:160]}")
            shown += 1
        # 找含"投入产出"的键
        for k, v in fd.items():
            if "ratio" in k.lower() or "bili" in k.lower():
                print(f"[{pipe} {code}] {k} = {json.dumps(v, ensure_ascii=False)[:120]}")
    if len(obj.get("data", [])) < 100:
        break
    page += 1
