# -*- coding: utf-8 -*-
"""验证删除：全量拉取 F1 实例，统计条数 + 检查残留 -A 后缀代码"""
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

print(f"F1 当前实例总数: {len(all_insts)}")

codes = []
for inst in all_insts:
    try:
        iv = json.loads(inst.get("instanceValue", "[]"))
        code = next((c["fieldData"].get("value", "") for c in iv
                     if c.get("fieldId") == "textfield_zKZ8Xu3y"), "?")
    except Exception:
        code = "?"
    codes.append(code)

# 检查残留原料药代码
api_suffix = [c for c in codes if str(c).strip().endswith("-A") or "-F" in str(c)]
print(f"残留 -A/-F 后缀代码: {len(api_suffix)}")
for c in api_suffix:
    print(f"  {c!r}")
print(f"\n全部代码（{len(codes)}）:")
for c in sorted(codes):
    print(f"  {c}")
