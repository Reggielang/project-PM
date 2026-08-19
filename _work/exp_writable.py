# -*- coding: utf-8 -*-
"""决定性实验：PUT 传 lt=12345，判断计算字段可写性/重算触发（测完立即恢复原值）"""
import json, time, urllib.request, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F4 = "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def api(method, url, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]

def call(page, size=100):
    body = json.dumps({"formUuid": FORM_F4, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

def find(code):
    page = 1
    while True:
        obj = call(page)
        for it in obj.get("data", []):
            fd = it.get("formData") or {}
            if str(fd.get("selectField_mss9z58f") or "").strip() == code:
                return it.get("formInstanceId"), fd
        if len(obj.get("data", [])) < 100:
            break
        page += 1

iid, fd = find("GL299-1")
orig = fd.get("numberField_msr8w7lt")
print(f"原值 lt = {orig}")

# 写入错误值 12345
body = {"formUuid": FORM_F4, "appType": APP, "systemToken": T,
        "userId": U, "formInstanceId": iid,
        "updateFormDataJson": json.dumps({"numberField_msr8w7lt": 12345})}
st, resp = api("PUT", "https://api.dingtalk.com/v1.0/yida/forms/instances", body)
print(f"PUT(lt=12345): {st} {resp}")
time.sleep(0.5)
_, fd2 = find("GL299-1")
newval = fd2.get("numberField_msr8w7lt")
print(f"写入后 lt = {newval}")

if newval == 12345:
    print(">>> 计算字段【可写】：PUT 直接存储传入值，不触发重算")
    # 立即恢复原值
    body = {"formUuid": FORM_F4, "appType": APP, "systemToken": T,
            "userId": U, "formInstanceId": iid,
            "updateFormDataJson": json.dumps({"numberField_msr8w7lt": orig})}
    st, resp = api("PUT", "https://api.dingtalk.com/v1.0/yida/forms/instances", body)
    print(f"恢复 PUT: {st} {resp}")
    time.sleep(0.5)
    _, fd3 = find("GL299-1")
    print(f"恢复后 lt = {fd3.get('numberField_msr8w7lt')}")
elif newval == orig:
    print(">>> 计算字段【只读】：PUT 传入值被忽略，未重算（值未变）")
else:
    print(f">>> 其他行为: {newval}")
    body = {"formUuid": FORM_F4, "appType": APP, "systemToken": T,
            "userId": U, "formInstanceId": iid,
            "updateFormDataJson": json.dumps({"numberField_msr8w7lt": orig})}
    st, resp = api("PUT", "https://api.dingtalk.com/v1.0/yida/forms/instances", body)
    print(f"恢复 PUT: {st} {resp}")
