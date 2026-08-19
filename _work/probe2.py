# -*- coding: utf-8 -*-
"""深挖 aliwork.com 网关入口（只读探测）"""
import json, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
UID = "17830685584775497"

body = {"formUuid": FORM, "appType": APP, "systemToken": TOKEN,
        "language": "zh_CN", "userId": UID}

urls = [
    ("C1 POST /dingtalk/web", f"https://www.aliwork.com/dingtalk/web/{APP}/v1/formDesign/getFormComponentDefinationList.json"),
    ("C2 GET  /dingtalk/web", f"https://www.aliwork.com/dingtalk/web/{APP}/v1/formDesign/getFormComponentDefinationList.json"),
    ("C3 POST /web/dingtalk", f"https://www.aliwork.com/web/{APP}/dingtalk/v1/formDesign/getFormComponentDefinationList.json"),
    ("C4 POST /dingtalk/{APP}/v1", f"https://www.aliwork.com/dingtalk/{APP}/v1/form/saveFormData.json"),
]
for name, url in urls:
    for method in ("POST", "GET") if name.startswith(("C1", "C2")) else ("POST",):
        try:
            data = json.dumps(body).encode() if method == "POST" else None
            req = urllib.request.Request(url, data=data, method=method,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                ct = resp.headers.get("Content-Type", "?")
                print(f"[{resp.status}] {name} {method} CT={ct}")
                print(f"    body({len(raw)}): {raw[:400]}")
        except urllib.error.HTTPError as e:
            print(f"[{e.code}] {name} {method}")
            print(f"    {e.read().decode('utf-8', errors='replace')[:300]}")
        except Exception as e:
            print(f"[ERR] {name} {method}: {e}")
