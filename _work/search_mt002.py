# -*- coding: utf-8 -*-
"""用扁平 searchFieldJson 搜索项目代码含 MT002 的实例"""
import json, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

body = {
    "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
    "maxResults": 20,
    "searchFieldJson": json.dumps({"textfield_zKZ8Xu3y": "MT002"}, ensure_ascii=False),
}
req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                             data=json.dumps(body).encode(), method="POST",
                             headers={"Content-Type": "application/json",
                                      "x-acs-dingtalk-access-token": token})
try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        obj = json.loads(resp.read().decode())
    data = obj.get("data", [])
    print(f"命中 {len(data)} 条:")
    for inst in data:
        iid = inst.get("formInstanceId")
        # 从 instanceValue 提取项目代码
        try:
            iv = json.loads(inst.get("instanceValue", "[]"))
            code = next((c["fieldData"].get("value", "") for c in iv
                         if c.get("fieldId") == "textfield_zKZ8Xu3y"), "?")
            spec = next((c["fieldData"].get("value", "") for c in iv
                         if c.get("fieldId") == "textField_mss9egab"), "?")
        except Exception:
            code, spec = "?", "?"
        print(f"  {iid}")
        print(f"    代码={code!r} 规格={spec!r} 修改时间={inst.get('modifiedTimeGMT')}")
except urllib.error.HTTPError as e:
    print(f"[{e.code}] {e.read().decode()[:500]}")
