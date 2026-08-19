# -*- coding: utf-8 -*-
"""刷新钉钉 access_token（凭据 2026-08-18 用户提供），写入 _work/token.json"""
import json, urllib.request, urllib.error

APP_KEY = "dingjlsz2ww1kcuhp0rt"
APP_SECRET = "dwb5-QMSfkgQTRQBd-XkXl-8Dbb18EygFjs0IjcMZuiun2Tq4uWjJlsFM_H6umdY"

url = "https://api.dingtalk.com/v1.0/oauth2/accessToken"
try:
    body = json.dumps({"appKey": APP_KEY, "appSecret": APP_SECRET}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        d = json.loads(resp.read().decode())
        json.dump({"token": d["accessToken"], "expireIn": d.get("expireIn")},
                  open(r"D:\project-PM\_work\token.json", "w", encoding="utf-8"))
        print(f"[OK] token 已写入 token.json, expireIn={d.get('expireIn')}")
except urllib.error.HTTPError as e:
    print(f"[{e.code}] {e.read().decode()[:300]}")
except Exception as e:
    print(f"[ERR] {e}")
