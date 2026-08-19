# -*- coding: utf-8 -*-
"""验证分页：用 nextToken/maxResults 方式拉全量，对比 total 数"""
import json, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def call(body):
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())

# 方式1: maxResults=100 不分页
for mr in (100, 500):
    try:
        obj = call({"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                    "userId": USER_ID, "maxResults": mr})
        print(f"maxResults={mr}: total={obj.get('totalCount')}, 返回 {len(obj.get('data', []))} 条, nextToken={obj.get('nextToken')!r}")
    except Exception as e:
        print(f"maxResults={mr}: 失败 {e}")

# 方式2: 原始响应字段全貌
try:
    obj = call({"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                "userId": USER_ID, "currentPage": 1, "pageSize": 100})
    print("\n响应顶层字段:", list(obj.keys()))
except Exception as e:
    print(f"方式2失败: {e}")
