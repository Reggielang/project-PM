# -*- coding: utf-8 -*-
"""全量扫描 F3，找关联项目='合计' 的实例并删除；统计月份分布"""
import json, urllib.request, urllib.error, collections

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F3 = "FORM-855D895EB08F426AA57736A0C3FD3B77Z1KB"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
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

# 全量扫描
heji, months = [], collections.Counter()
total = 0
page = 1
while True:
    st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                   {"formUuid": FORM_F3, "appType": APP, "systemToken": SYSTEM_TOKEN,
                    "userId": USER_ID, "currentPage": page, "pageSize": 100})
    data = resp.get("data", [])
    for it in data:
        total += 1
        fd = it.get("formData") or {}
        code = fd.get("selectField_msoc7jhm")
        if code == "合计":
            heji.append((it.get("formInstanceId"), fd.get("dateField_msqx68r8"), fd.get("numberField_msr3oivp")))
        months[str(fd.get("dateField_msqx68r8"))[:13]] += 1
    if len(data) < 100:
        break
    page += 1
print(f"F3 实例总数: {total}")
print(f"月份分布: {dict(months)}")
print(f"'合计'实例: {len(heji)}")
for iid, ts, amt in heji:
    print(f"  {iid} 月份ts={ts} 金额={amt}")
    st, r = api("DELETE", "https://api.dingtalk.com/v1.0/yida/forms/instances",
                {"formUuid": FORM_F3, "appType": APP, "systemToken": SYSTEM_TOKEN,
                 "userId": USER_ID, "formInstanceId": iid})
    print(f"  删除 [{st}] {r}")
