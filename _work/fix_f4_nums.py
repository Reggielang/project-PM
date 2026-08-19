# -*- coding: utf-8 -*-
"""F4 补更新：6 处可提取数字的字段值（PUT）"""
import json, re, time, urllib.request, urllib.error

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

# (管线类型, 代码, fieldId, 值)
FIXES = [
    ("待已申报", "OL311", "numberField_msr8w7lo", 888.5),
    ("待已申报", "CA214", "numberField_msr8w7m0", 3),
    ("研发阶段", "BL302", "numberField_msr8w7lo", 824.2),
    ("研发阶段", "GL299-1", "numberField_msr8w7lo", 0),
    ("研发阶段", "BU275", "numberField_msr8w7lz", 6),
    ("研发阶段", "HY-1024", "numberField_msr8w7m0", 1),
]

rep = json.load(open(r"D:\project-PM\_work\f4_report.json", encoding="utf-8"))
inst = {(s["pipe"], s["code"]): s["instId"] for s in rep["submitted"]}

for pipe, code, fid, val in FIXES:
    iid = inst.get((pipe, code))
    if not iid:
        print(f"!! 找不到实例: {pipe} {code}")
        continue
    st, resp = api("PUT", "https://api.dingtalk.com/v1.0/yida/forms/instances",
                   {"formUuid": FORM_F4, "appType": APP, "systemToken": T,
                    "userId": U, "formInstanceId": iid,
                    "updateFormDataJson": json.dumps({fid: val})})
    print(f"[{'OK' if st==200 else 'FAIL'}] {pipe} {code} {fid}={val}: {resp}")
    time.sleep(0.3)
print("\n完成")
