# -*- coding: utf-8 -*-
"""探测通讯录接口权限：部门列表 + 部门成员（只读）"""
import json, urllib.request, urllib.error

token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
headers = {"x-acs-dingtalk-access-token": token}

candidates = [
    ("新版-部门列表", "GET",
     "https://api.dingtalk.com/v1.0/contact/departments?cursor=0&size=10", None),
    ("新版-子部门", "GET",
     "https://api.dingtalk.com/v1.0/contact/departments/listSubDepartments?deptId=1", None),
    ("旧版-部门列表", "POST",
     "https://api.dingtalk.com/topapi/v2/department/listsub",
     {"dept_id": 1}),
    ("旧版-通讯录用户", "POST",
     "https://api.dingtalk.com/topapi/v2/user/getbymobile",
     {"mobile": "13800000000"}),
]
for name, method, url, body in candidates:
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={**headers, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode()
        print(f"[OK] {name}: {raw[:300]}")
    except urllib.error.HTTPError as e:
        print(f"[{e.code}] {name}: {e.read().decode()[:250]}")
    except Exception as e:
        print(f"[ERR] {name}: {e}")
