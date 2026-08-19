# -*- coding: utf-8 -*-
"""实验：PUT 原值字段是否触发计算字段(numberField_msr8w7lt)重算"""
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
print(f"GL299-1 {iid}")
print(f"PUT 前 投入产出比 = {fd.get('numberField_msr8w7lt')}")

# 传公式输入字段原值触发保存（研发总投入 numberField_msr8w7lr）
body = {"formUuid": FORM_F4, "appType": APP, "systemToken": T,
        "userId": U, "formInstanceId": iid,
        "updateFormDataJson": json.dumps({"numberField_msr8w7lr": fd.get("numberField_msr8w7lr")})}
st, resp = api("PUT", "https://api.dingtalk.com/v1.0/yida/forms/instances", body)
print(f"PUT(lr): {st} {resp}")
time.sleep(0.5)

_, fd3 = find("GL299-1")
print(f"PUT(lr) 后 投入产出比 = {fd3.get('numberField_msr8w7lt')}")
if fd3.get("numberField_msr8w7lt") != fd.get("numberField_msr8w7lt"):
    print(">>> 输入字段 PUT 触发重算，值发生变化")
else:
    print(">>> lr PUT 后值未变化")
    # 再试：传计算字段本身原值
    body = {"formUuid": FORM_F4, "appType": APP, "systemToken": T,
            "userId": U, "formInstanceId": iid,
            "updateFormDataJson": json.dumps({"numberField_msr8w7lt": fd.get("numberField_msr8w7lt")})}
    st, resp = api("PUT", "https://api.dingtalk.com/v1.0/yida/forms/instances", body)
    print(f"PUT(lt): {st} {resp}")
    time.sleep(0.5)
    _, fd4 = find("GL299-1")
    print(f"PUT(lt) 后 投入产出比 = {fd4.get('numberField_msr8w7lt')}")
    if fd4.get("numberField_msr8w7lt") != fd.get("numberField_msr8w7lt"):
        print(">>> 计算字段本身 PUT 触发重算")
    else:
        print(">>> 均未变化")
