# -*- coding: utf-8 -*-
"""清理误创建的记录 + 尝试正确的 V2 更新方法"""
import json, urllib.request, time, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"

# 删除误创建的记录
bad_iid = "FINST-LKA66IC1NBF8E7S1OU5226ITQBX03TMOG7YSMDSA"
print(f"删除误创建记录 {bad_iid}...")
req = urllib.request.Request(f"https://api.dingtalk.com/v1.0/yida/forms/instances?formInstanceId={bad_iid}&appType={APP}&systemToken={T}&userId={U}",
                             method="DELETE",
                             headers={"x-acs-dingtalk-access-token": tok})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        print(f"  删除结果: {r.status}")
except urllib.error.HTTPError as e:
    print(f"  删除错误: {e.code} {e.read().decode()[:200]}")

# 找 MT002-2 的正确 iid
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

print(f"\nMT002-2 正确 iid: {iid}")

# 尝试 V2 更新 - 使用不同的参数组合
fd_update = {"selectField_msy1vtjj": "已获批"}

print("\n测试 1: POST v2 带 formInstanceId + formDataJson...")
body_v2 = {
    "formUuid": F1,
    "appType": APP,
    "systemToken": T,
    "userId": U,
    "formInstanceId": iid,
    "formDataJson": json.dumps(fd_update)
}
req = urllib.request.Request("https://api.dingtalk.com/v2.0/yida/forms/instances",
                             data=json.dumps(body_v2).encode(), method="POST",
                             headers={"Content-Type": "application/json", "x-acs-dingtalk-access-token": tok})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = r.read().decode()
        result = json.loads(resp)
        print(f"  返回: {r.status}, result={result.get('result')}")
        if result.get('result') == iid:
            print("  ✓ 返回的 ID 匹配，可能是更新！")
        else:
            print(f"  ✗ 返回的 ID 不匹配（又创建了？）")
except urllib.error.HTTPError as e:
    print(f"  错误: {e.code}")

time.sleep(2)

# 回读检查
body = json.dumps({"formUuid": F1, "appType": APP, "systemToken": T, "userId": U, "currentPage": 1, "pageSize": 100}).encode()
req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search", data=body, method="POST",
                             headers={"Content-Type": "application/json", "x-acs-dingtalk-access-token": tok})
d = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
for it in d["data"]:
    fd = it.get("formData") or {}
    if str(fd.get("textfield_zKZ8Xu3y") or "").strip() == "MT002-2":
        print(f"\n回读 MT002-2:")
        print(f"  制剂阶段: {fd.get('selectField_msy1vtjj')!r}")
        if fd.get('selectField_msy1vtjj') == '已获批':
            print("  ✓✓✓ 成功！")
        break
