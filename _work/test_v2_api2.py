# -*- coding: utf-8 -*-
"""测试更多可能的 V2 API 端点"""
import json, urllib.request, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"

# 找 MT002-2 的 iid
body = json.dumps({"formUuid": F1, "appType": APP, "systemToken": T, "userId": U, "currentPage": 1, "pageSize": 100}).encode()
req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search", data=body, method="POST",
                             headers={"Content-Type": "application/json", "x-acs-dingtalk-access-token": tok})
d = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
iid = None
for it in d["data"]:
    fd = it.get("formData") or {}
    if str(fd.get("textfield_zKZ8Xu3y") or "").strip() == "MT002-2":
        iid = it.get("formInstanceId")
        break

print(f"测试 iid: {iid}\n")

fd_update = {"selectField_msy1vtjj": "已获批"}

# 测试更多端点（包括 topapi 风格和 v2 风格）
endpoints = [
    # topapi 风格（旧版钉钉 API）
    ("POST", "https://oapi.dingtalk.com/topapi/yida/forms/update", True),
    ("POST", "https://oapi.dingtalk.com/topapi/yida/form/instance/update", True),
    # v2 yida 风格
    ("PUT", "https://api.dingtalk.com/v2.0/yida/forms/instances/" + iid, False),
    ("POST", "https://api.dingtalk.com/v2.0/yida/forms/instances", False),
    # 不同的服务路径
    ("PUT", "https://api.dingtalk.com/v1.0/yida/form/instances/" + iid, False),
    ("POST", "https://api.dingtalk.com/v1.0/yida/form/instance/update", False),
]

for method, url, needs_access_token in endpoints:
    body_dict = {
        "formUuid": F1,
        "appType": APP,
        "systemToken": T,
        "userId": U,
        "formInstanceId": iid,
        "updateFormDataJson": json.dumps(fd_update)
    }
    headers = {"Content-Type": "application/json"}
    if needs_access_token:
        url += f"?access_token={tok}"
    else:
        headers["x-acs-dingtalk-access-token"] = tok

    req = urllib.request.Request(url, data=json.dumps(body_dict).encode(), method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            resp = r.read().decode()
            short = url.replace("https://", "").split("?")[0][:60]
            print(f"{method} {short}")
            print(f"  ✓ 返回: {r.status} {resp[:150]}\n")
    except urllib.error.HTTPError as e:
        short = url.replace("https://", "").split("?")[0][:60]
        err_msg = e.read().decode()[:150]
        print(f"{method} {short}")
        print(f"  ✗ 错误: {e.code} {err_msg}\n")
    except Exception as e:
        short = url.replace("https://", "").split("?")[0][:60]
        print(f"{method} {short}")
        print(f"  ✗ 异常: {e}\n")
