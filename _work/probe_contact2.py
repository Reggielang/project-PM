# -*- coding: utf-8 -*-
"""重新探测通讯录接口（oapi.dingtalk.com 旧版域名 + 新版变体）"""
import json, urllib.request, urllib.error

token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

candidates = [
    ("旧版-子部门列表", "POST",
     f"https://oapi.dingtalk.com/topapi/v2/department/listsub?access_token={token}",
     {"dept_id": 1}),
    ("旧版-部门用户分页", "POST",
     f"https://oapi.dingtalk.com/topapi/v2/user/listbypage?access_token={token}",
     {"dept_id": 1, "cursor": 0, "size": 100}),
    ("新版-部门用户列表", "GET",
     "https://api.dingtalk.com/v1.0/contact/departments/1/users?cursor=0&size=10", None),
    ("新版-根部门详情", "GET",
     "https://api.dingtalk.com/v1.0/contact/departments/1", None),
]
for name, method, url, body in candidates:
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"x-acs-dingtalk-access-token": token,
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode()
        print(f"[OK] {name}: {raw[:400]}")
    except urllib.error.HTTPError as e:
        print(f"[{e.code}] {name}: {e.read().decode()[:250]}")
    except Exception as e:
        print(f"[ERR] {name}: {e}")
