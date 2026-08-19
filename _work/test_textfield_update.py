# -*- coding: utf-8 -*-
"""用 update_stage.py 的完全相同方法测试 textField_mss9egae"""
import json, time, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
TOKEN_FILE = r"D:\project-PM\_work\token.json"

token = json.load(open(TOKEN_FILE, encoding="utf-8"))["token"]

# 找 MT002-2 的 iid
body = json.dumps({"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID, "currentPage": 1, "pageSize": 100}).encode()
req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search", data=body, method="POST",
                             headers={"Content-Type": "application/json", "x-acs-dingtalk-access-token": token})
d = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
iid = None
for it in d["data"]:
    fd = it.get("formData") or {}
    if str(fd.get("textfield_zKZ8Xu3y") or "").strip() == "MT002-2":
        iid = it.get("formInstanceId")
        break

print(f"MT002-2 iid: {iid}\n")

# 用 update_stage.py 的完全相同方法
def update_inst(inst_id, data_dict):
    body = json.dumps({
        "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
        "formInstanceId": inst_id,
        "updateFormDataJson": json.dumps(data_dict, ensure_ascii=False),
    }, ensure_ascii=False).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                 data=body, method="PUT",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()[:200]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]

# 测试写入注册分类
test_value = "测试写入-3类"
print(f"测试写入 textField_mss9egae = {test_value!r}")
st, body = update_inst(iid, {"textField_mss9egae": test_value})
print(f"  PUT 返回: {st} {body[:100]}")

time.sleep(2)

# 回读验证
body = json.dumps({"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID, "currentPage": 1, "pageSize": 100}).encode()
req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search", data=body, method="POST",
                             headers={"Content-Type": "application/json", "x-acs-dingtalk-access-token": token})
d = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
for it in d["data"]:
    fd = it.get("formData") or {}
    if str(fd.get("textfield_zKZ8Xu3y") or "").strip() == "MT002-2":
        actual = str(fd.get("textField_mss9egae") or "").strip()
        print(f"\n回读: {actual!r}")
        if actual == test_value:
            print("✓✓✓ 成功！TextField 可以写入！")
        else:
            print("✗ 失败")
        break
