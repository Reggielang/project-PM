# -*- coding: utf-8 -*-
"""干净版全量核对：code→[instId] 分组，找重复与空代码"""
import json, urllib.request, collections

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def call(page, size=100):
    body = json.dumps({"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                       "userId": USER_ID, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

groups = collections.defaultdict(list)
total = 0
page = 1
while True:
    obj = call(page)
    for it in obj.get("data", []):
        total += 1
        fd = it.get("formData") or {}
        code = fd.get("textfield_zKZ8Xu3y")
        key = str(code).strip() if code else "(空代码)"
        groups[key].append(it.get("formInstanceId"))
    n = len(obj.get("data", []))
    if n < 100:
        break
    page += 1

print(f"实例总数: {total}, 唯一代码: {len(groups)}")
dups = {c: v for c, v in groups.items() if len(v) > 1}
empty = {c: v for c, v in groups.items() if c == "(空代码)"}
print(f"重复代码组: {len(dups)}")
for c, v in sorted(dups.items()):
    print(f"  {c}: {v}")
print(f"空代码: {len(empty)}")
for c, v in empty.items():
    print(f"  {c}: {v}")
