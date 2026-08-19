# -*- coding: utf-8 -*-
"""搜索失败代码的新实例ID（模糊搜索）"""
import json, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

codes = ["TR285", "GO086-F", "GO086-1-F-1", "GO086-1-F-2", "IF145", "SU083", "NU243",
         "LO141", "FC181", "LA231", "ER175", "CY018", "IX239", "ME093", "AV319",
         "FD242", "OL293", "SZ273", "PA280", "HY-2003", "OR200"]

def search(keyword):
    body = {
        "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
        "maxResults": 50,
        "searchFieldJson": json.dumps({"textfield_zKZ8Xu3y": keyword}, ensure_ascii=False),
    }
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode()).get("data", [])

for kw in codes:
    try:
        data = search(kw)
    except Exception as e:
        print(f"{kw}: 搜索失败 {e}")
        continue
    if not data:
        print(f"{kw}: 未找到")
        continue
    for inst in data:
        iid = inst.get("formInstanceId")
        try:
            iv = json.loads(inst.get("instanceValue", "[]"))
            code = next((c["fieldData"].get("value", "") for c in iv
                         if c.get("fieldId") == "textfield_zKZ8Xu3y"), "?")
        except Exception:
            code = "?"
        print(f"{kw}: {code!r} -> {iid}")
