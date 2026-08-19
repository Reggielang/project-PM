# -*- coding: utf-8 -*-
"""实验：先 PUT 单行（看是否删除多余行），再 PUT 双行扩展"""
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

def find(code_prefix):
    page = 1
    while True:
        obj = call(page)
        for it in obj.get("data", []):
            fd = it.get("formData") or {}
            if str(fd.get("radioField_msr3ti4m") or "") != "研发阶段":
                continue
            code = str(fd.get("selectField_mss9z58f") or "").strip()
            if code.startswith(code_prefix):
                return it.get("formInstanceId")
        if len(obj.get("data", [])) < 100:
            break
        page += 1

def put(iid, rows):
    body = {"formUuid": FORM_F4, "appType": APP, "systemToken": T,
            "userId": U, "formInstanceId": iid,
            "updateFormDataJson": json.dumps({"tableField_mssjr33j": rows})}
    return api("PUT", "https://api.dingtalk.com/v1.0/yida/forms/instances", body)

def read(iid):
    page = 1
    while True:
        obj = call(page)
        for it in obj.get("data", []):
            if it.get("formInstanceId") == iid:
                return it.get("formData") or {}
        if len(obj.get("data", [])) < 100:
            break
        page += 1

iid = find("SE322")
print(f"SE322: {iid}")
t = read(iid).get("tableField_mssjr33j") or []
print("当前:", json.dumps(t, ensure_ascii=False))

# 第一步：PUT 单行（仅数值行）
st, resp = put(iid, [{"textField_mssjr33l": "制剂研发投入", "numberField_mssjr33k": 1072.38}])
print(f"PUT 单行: {st} {resp}")
time.sleep(0.5)
t = read(iid).get("tableField_mssjr33j") or []
print("回读:", json.dumps(t, ensure_ascii=False))

# 第二步：PUT 双行（说明行不带 number 键）
rows = [
    {"textField_mssjr33l": "制剂研发投入", "numberField_mssjr33k": 1072.38},
    {"textField_mssjr33l": "其中原料药外购"},
]
st, resp = put(iid, rows)
print(f"PUT 双行: {st} {resp}")
time.sleep(0.5)
t = read(iid).get("tableField_mssjr33j") or []
print("回读:", json.dumps(t, ensure_ascii=False))
