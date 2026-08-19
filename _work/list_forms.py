# -*- coding: utf-8 -*-
"""列出宜搭应用下所有表单，确认 F3（预算使用表单）的 formUuid"""
import json, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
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
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:500]

# 尝试：获取应用下表单列表
st, b = api("GET", f"https://api.dingtalk.com/v1.0/yida/forms?appType={APP}&systemToken={SYSTEM_TOKEN}&userId={USER_ID}&pageNumber=1&pageSize=100")
print(f"[GET forms] {st}")
print(b[:3000])
