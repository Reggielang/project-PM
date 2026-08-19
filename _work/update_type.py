# -*- coding: utf-8 -*-
"""F1：81 条项目类型为空的制剂实例 → radioField_mss9ega9='普通制剂'
流程: 全量扫描收集空项目类型实例 → 断言 81 条且无 -A 后缀 → 批量 PUT → 回读验证"""
import json, sys, time, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def api(method, url, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]

# ===== 1. 全量扫描收集空项目类型实例 =====
empty_pt = []
page = 1
while True:
    st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                   {"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                    "userId": USER_ID, "currentPage": page, "pageSize": 100})
    data = resp.get("data", [])
    for it in data:
        fd = it.get("formData") or {}
        if not fd.get("radioField_mss9ega9"):
            empty_pt.append((it.get("formInstanceId"), str(fd.get("textfield_zKZ8Xu3y") or "").strip()))
    if len(data) < 100:
        break
    page += 1

print(f"项目类型为空的实例: {len(empty_pt)}")
api_susp = [c for _, c in empty_pt if c.endswith("-A") or "GO086" in c and "F" in c]
print(f"疑似原料药(误伤检查): {api_susp}")
if len(empty_pt) != 81 or api_susp:
    print("!! 断言失败，中止"); sys.exit(1)

# ===== 2. 批量 PUT =====
ok, fail = [], []
for iid, code in empty_pt:
    st, resp = api("PUT", "https://api.dingtalk.com/v1.0/yida/forms/instances",
                   {"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                    "userId": USER_ID, "formInstanceId": iid,
                    "updateFormDataJson": json.dumps({"radioField_mss9ega9": "普通制剂"}, ensure_ascii=False)})
    if st == 200:
        ok.append((code, iid))
    else:
        fail.append((code, iid, resp))
        print(f"  [FAIL] {code}: {resp}")
    time.sleep(0.25)
print(f"\n更新完成: 成功 {len(ok)}/81, 失败 {len(fail)}")
for c, i, e in fail:
    print(f"  {c}: {e}")

# ===== 3. 回读验证 =====
counts = {}
page = 1
while True:
    st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                   {"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                    "userId": USER_ID, "currentPage": page, "pageSize": 100})
    for it in resp.get("data", []):
        fd = it.get("formData") or {}
        v = fd.get("radioField_mss9ega9") or "(空)"
        counts[v] = counts.get(v, 0) + 1
    if len(resp.get("data", [])) < 100:
        break
    page += 1
print(f"\n回读项目类型分布: {counts}")
