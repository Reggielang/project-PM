# -*- coding: utf-8 -*-
"""搜索接口验证项目阶段值落库"""
import json, urllib.request

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def search(field, value):
    body = {"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
            "maxResults": 200, "searchFieldJson": json.dumps({field: value}, ensure_ascii=False)}
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode()).get("data", [])

for val in ["已获批", "研发中", "完成PV", "已转A", "专业审评中", "处方工艺开发中"]:
    data = search("selectField_mssc233l", val)
    codes = []
    for inst in data:
        try:
            iv = json.loads(inst.get("instanceValue", "[]"))
            code = next((c["fieldData"].get("value", "") for c in iv
                         if c.get("fieldId") == "textfield_zKZ8Xu3y"), "?")
            codes.append(code)
        except Exception:
            codes.append("?")
    print(f"项目阶段={val!r}: 命中 {len(data)} 条  e.g. {codes[:5]}")
