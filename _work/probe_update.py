# -*- coding: utf-8 -*-
"""探测宜搭更新实例接口的正确路径（用一条真实记录，成功即验证）"""
import json, os, time, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
TOKEN_FILE = r"D:\project-PM\_work\token.json"
INST = "FINST-OO866VA1DUE862"  # MT002-2（带换行）实例

cache = json.load(open(TOKEN_FILE, encoding="utf-8"))
token = cache["token"]

body = {
    "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
    "updateFormDataJson": json.dumps({"textfield_zKZ8Xu3y": "MT002-2", "textField_mss9egab": "25mg/1ml"}, ensure_ascii=False),
}
candidates = [
    ("PUT /forms/instances/{id}", "PUT", f"https://api.dingtalk.com/v1.0/yida/forms/instances/{INST}"),
    ("PUT /apps/{appType}/forms/{id}", "PUT", f"https://api.dingtalk.com/v1.0/yida/apps/{APP}/forms/{INST}"),
    ("POST /forms/instances/update", "POST", "https://api.dingtalk.com/v1.0/yida/forms/instances/update"),
    ("POST /forms/instances/{id}/update", "POST", f"https://api.dingtalk.com/v1.0/yida/forms/instances/{INST}/update"),
    ("POST /forms/instances/update/{id}", "POST", f"https://api.dingtalk.com/v1.0/yida/forms/instances/update/{INST}"),
]
for name, method, url in candidates:
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            print(f"[{resp.status}] {name} -> {resp.read().decode()[:300]}")
            break
    except urllib.error.HTTPError as e:
        print(f"[{e.code}] {name} -> {e.read().decode()[:200]}")
    except Exception as e:
        print(f"[ERR] {name}: {e}")
