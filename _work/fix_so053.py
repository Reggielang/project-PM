# -*- coding: utf-8 -*-
"""SO053-A 5 个实例去重：保留最早创建（原有记录），删除其余 4 条"""
import json, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

SO053_IDS = ["FINST-47G66BA1KWE8W92JGGHR74X25GSB3MAISVWSMEF1",
             "FINST-46D66191AVC8XE2WNQYNSBE6LHJ021XURVWSMW85",
             "FINST-XJH66KC1B9B8XT0DGHLQHB06HC573VGDRVWSMQ6D",
             "FINST-SME66HC1M6C83JNIK9QM268VULM93PU5RVWSMNYR",
             "FINST-VS666NC1BWE836RKLPU24CR8MU0R2XWUQVWSME31"]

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

# 1) search 精确查询 SO053-A 所有实例
st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances/search",
               {"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                "userId": USER_ID, "currentPage": 1, "pageSize": 100,
                "searchFieldJson": json.dumps({"textfield_zKZ8Xu3y": "SO053-A"}, ensure_ascii=False)})
print(f"[search SO053-A] st={st}")
rows = []
for it in resp.get("data", []):
    rows.append((it.get("createdTimeGMT"), it.get("modifiedTimeGMT"), it.get("creatorUserId"),
                 it.get("formInstanceId"), json.dumps(it.get("formData") or {}, ensure_ascii=False)[:150]))
for r in sorted(rows, key=lambda x: str(x[0])):
    print(r[0], "|", r[1], "|", r[2], "|", r[3])
    print("    ", r[4])

# 2) 保留最早，删除其余
if len(rows) > 1:
    keep = min(rows, key=lambda x: str(x[0]))[3]
    to_del = [r[3] for r in rows if r[3] != keep]
    print(f"\n保留 {keep}，删除 {len(to_del)} 条: {to_del}")
    for iid in to_del:
        st, resp = api("DELETE", "https://api.dingtalk.com/v1.0/yida/forms/instances",
                       {"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                        "userId": USER_ID, "formInstanceId": iid})
        print(f"  [{'OK' if st==200 else 'FAIL'}] {iid}: {resp}")
