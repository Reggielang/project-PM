# -*- coding: utf-8 -*-
"""分页拉取 F1 全量，找空代码实例与分页断点"""
import json, urllib.request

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

ids = []
for page in (1, 2, 3):
    obj = call(page)
    n = len(obj.get("data", []))
    print(f"page{page}: totalCount={obj.get('totalCount')} 返回{n}条")
    for it in obj.get("data", []):
        iid = it.get("formInstanceId")
        fd = it.get("formData") or {}
        code = fd.get("textfield_zKZ8Xu3y")
        if code in (None, ""):
            print(f"  [空代码] {iid} title={it.get('title')!r}")
            print(f"           formData keys={list(fd.keys())[:10]}")
            print(f"           formData={json.dumps(fd, ensure_ascii=False)[:300]}")
        ids.append(iid)
    if n < 100:
        break
print("拉取 instId 总数:", len(ids), "唯一:", len(set(ids)))
