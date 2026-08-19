# -*- coding: utf-8 -*-
"""换取 access_token（缓存2小时）→ 获取宜搭表单完整字段定义"""
import json, os, time, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
APP_KEY = "dingjlsz2ww1kcuhp0rt"
APP_SECRET = "dwb5-QMSfkgQTRQBd-XkXl-8Dbb18EygFjs0IjcMZuiun2Tq4uWjJlsFM_H6umdY"
TOKEN_FILE = r"D:\project-PM\_work\token.json"

def get_token():
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, encoding="utf-8") as f:
            cache = json.load(f)
        if cache.get("expire", 0) > time.time() + 300:
            return cache["token"]
    body = json.dumps({"appKey": APP_KEY, "appSecret": APP_SECRET}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/oauth2/accessToken",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        obj = json.loads(resp.read().decode())
    token = obj.get("accessToken")
    if not token:
        raise RuntimeError(f"获取token失败: {obj}")
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        json.dump({"token": token, "expire": time.time() + obj.get("expireIn", 7200) - 60}, f)
    return token

def get_form_definition(token):
    url = (f"https://api.dingtalk.com/v1.0/yida/forms/definitions/{APP}/{FORM}"
           f"?systemToken={SYSTEM_TOKEN}&userId={USER_ID}")
    req = urllib.request.Request(url, method="GET",
                                 headers={"x-acs-dingtalk-access-token": token})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())

token = get_token()
print(f"[OK] access_token: {token[:24]}...")

try:
    obj = get_form_definition(token)
    print(f"[OK] 表单定义拉取成功")
    # 打印所有控件 key + label + 类型
    for c in obj.get("components", []):
        key = c.get("key") or c.get("fieldId")
        label = c.get("label") or c.get("title") or ""
        if isinstance(label, dict):
            label = label.get("zh_CN", "")
        comp = c.get("componentName", "")
        print(f"{key}\t{label}\t{comp}")
    with open(r"D:\project-PM\_work\form_schema.json", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    print("\n[OK] 已保存完整定义到 _work\\form_schema.json")
except urllib.error.HTTPError as e:
    print(f"[{e.code}] {e.read().decode()[:500]}")
