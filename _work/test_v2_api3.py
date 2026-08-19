# -*- coding: utf-8 -*-
"""测试 V2 API - 使用正确的参数名 formDataJson"""
import json, urllib.request, time, sys, io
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
        fd_before = fd
        break

print(f"测试 iid: {iid}")
print(f"写入前:")
print(f"  制剂阶段: {fd_before.get('selectField_msy1vtjj')!r}")
print(f"  注册分类: {str(fd_before.get('textField_mss9egae') or '')!r}")
print()

# V2 API 测试 - 使用 formDataJson 而不是 updateFormDataJson
fd_update = {"selectField_msy1vtjj": "已获批"}

body_v2 = {
    "formUuid": F1,
    "appType": APP,
    "systemToken": T,
    "userId": U,
    "formInstanceId": iid,
    "formDataJson": json.dumps(fd_update)  # V2 用 formDataJson
}

print("测试 POST v2.0/yida/forms/instances (formDataJson)...")
req = urllib.request.Request("https://api.dingtalk.com/v2.0/yida/forms/instances",
                             data=json.dumps(body_v2).encode(), method="POST",
                             headers={"Content-Type": "application/json", "x-acs-dingtalk-access-token": tok})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = r.read().decode()
        print(f"  ✓ PUT 返回: {r.status} {resp[:200]}")
except urllib.error.HTTPError as e:
    print(f"  ✗ 错误: {e.code} {e.read().decode()[:300]}")

time.sleep(2)

# 回读验证
body = json.dumps({"formUuid": F1, "appType": APP, "systemToken": T, "userId": U, "currentPage": 1, "pageSize": 100}).encode()
req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search", data=body, method="POST",
                             headers={"Content-Type": "application/json", "x-acs-dingtalk-access-token": tok})
d = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
for it in d["data"]:
    fd = it.get("formData") or {}
    if str(fd.get("textfield_zKZ8Xu3y") or "").strip() == "MT002-2":
        print(f"\n写入后:")
        print(f"  制剂阶段: {fd.get('selectField_msy1vtjj')!r}")
        print(f"  注册分类: {str(fd.get('textField_mss9egae') or '')!r}")
        if fd.get('selectField_msy1vtjj') == '已获批':
            print("\n✓✓✓ 成功！V2 API 可以写入！")
        else:
            print("\n✗ 仍然失败")
        break
