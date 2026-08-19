# -*- coding: utf-8 -*-
"""打印成员接口的真实错误，并尝试多种成员接口"""
import json, urllib.request, urllib.error

token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def post(url, body, extra_headers=None):
    h = {"Content-Type": "application/json"}
    if extra_headers:
        h.update(extra_headers)
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers=h)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()

def get(url, extra_headers=None):
    req = urllib.request.Request(url, method="GET", headers=extra_headers or {})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()

candidates = [
    ("v2 user/list", post, f"https://oapi.dingtalk.com/topapi/v2/user/list?access_token={token}",
     {"dept_id": 116234431, "cursor": 0, "size": 10}),
    ("v2 user/listsimple", post, f"https://oapi.dingtalk.com/topapi/v2/user/listsimple?access_token={token}",
     {"dept_id": 116234431, "cursor": 0, "size": 10}),
    ("v1 user/simplelist", post, f"https://oapi.dingtalk.com/user/simplelist?access_token={token}",
     {"department_id": 116234431, "offset": 0, "size": 10}),
    ("v1 user/list", post, f"https://oapi.dingtalk.com/user/list?access_token={token}",
     {"department_id": 116234431, "offset": 0, "size": 10}),
    ("new dept users", get, "https://api.dingtalk.com/v1.0/contact/departments/116234431/users?cursor=0&size=10",
     None),
    ("new users list", get, "https://api.dingtalk.com/v1.0/contact/users?cursor=0&size=10",
     None),
]
for name, fn, url, body in candidates:
    if fn is post:
        st, raw = post(url, body)
    else:
        st, raw = get(url, {"x-acs-dingtalk-access-token": token})
    print(f"[{st}] {name}: {raw[:300]}")
