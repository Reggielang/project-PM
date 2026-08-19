# -*- coding: utf-8 -*-
"""分析 11 个重复代码：按创建时间区分原有记录 vs 本次提交"""
import json, urllib.request

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

all_insts = []
page = 1
while True:
    body = {"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
            "userId": USER_ID, "currentPage": page, "pageSize": 100}
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    with urllib.request.urlopen(req, timeout=30) as resp:
        obj = json.loads(resp.read().decode())
    data = obj.get("data", [])
    all_insts.extend(data)
    if len(data) < 100:
        break
    page += 1

# 收集代码 -> 实例列表
from collections import defaultdict
by_code = defaultdict(list)
for inst in all_insts:
    try:
        iv = json.loads(inst.get("instanceValue", "[]"))
        code = next((c["fieldData"].get("value", "") for c in iv
                     if c.get("fieldId") == "textfield_zKZ8Xu3y"), "?")
    except Exception:
        code = "?"
    by_code[str(code).strip()].append(inst)

print("重复代码明细（创建时间排序）:")
for code, insts in sorted(by_code.items()):
    if len(insts) > 1:
        insts.sort(key=lambda i: i.get("createdTimeGMT", ""))
        print(f"\n{code} ({len(insts)}条):")
        for i in insts:
            print(f"  {i.get('formInstanceId')}  创建={i.get('createdTimeGMT')}  修改={i.get('modifiedTimeGMT')}")
json.dump({c: [i.get("formInstanceId") for i in v] for c, v in by_code.items() if len(v) > 1},
          open(r"D:\project-PM\_work\dup_insts.json", "w", encoding="utf-8"), indent=1)
