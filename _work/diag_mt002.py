# -*- coding: utf-8 -*-
"""诊断 MT002-2：再查原实例 + 搜索所有项目代码含 MT002 的实例"""
import json, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def q(iid):
    url = (f"https://api.dingtalk.com/v1.0/yida/forms/instances/{iid}"
           f"?appType={APP}&systemToken={SYSTEM_TOKEN}&userId={USER_ID}")
    req = urllib.request.Request(url, method="GET",
                                 headers={"x-acs-dingtalk-access-token": token})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode()

print("1) 再查 FINST-OO866VA1DUE862:")
print("   ", q("FINST-OO866VA1DUE862")[:300])

print("\n2) 搜索项目代码含 'MT002' 的实例:")
search_body = {
    "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
    "maxResults": 20,
    "searchFieldJson": json.dumps({
        "conditionList": [{"fieldId": "textfield_zKZ8Xu3y", "operator": "contains", "value": "MT002"}]
    }, ensure_ascii=False),
}
for url, method in [
    ("https://api.dingtalk.com/v1.0/yida/forms/instances/search", "POST"),
    ("https://api.dingtalk.com/v1.0/yida/forms/instances/ids", "POST"),
]:
    req = urllib.request.Request(url, data=json.dumps(search_body).encode(), method=method,
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            print(f"   [{url.split('/')[-1]}] {resp.read().decode()[:1200]}")
            break
    except urllib.error.HTTPError as e:
        print(f"   [{url.split('/')[-1]}] {e.code}: {e.read().decode()[:300]}")
