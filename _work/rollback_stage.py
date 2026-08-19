# -*- coding: utf-8 -*-
"""紧急回滚：按 code 重匹配，把丢失的 82 条阶段值写回旧字段"""
import json, sys, io, urllib.request, urllib.error, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"

F1_CODE = "textfield_zKZ8Xu3y"
F1_TYPE = "radioField_mss9ega9"
F1_STAGE_API = "selectField_mssc233l"
F1_STAGE_ZJ = "selectField_msy1vtjj"

def put(iid, fd):
    body = {"formUuid": F1, "appType": APP, "systemToken": T, "userId": U,
            "formInstanceId": iid,
            "updateFormDataJson": json.dumps(fd)}
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                 data=json.dumps(body).encode(), method="PUT",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode()[:100]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]

def search(fid, page, size=100):
    body = json.dumps({"formUuid": fid, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

# 从保存的旧状态拿 code -> val 映射（val 是丢失前的旧值）
rows = json.load(open(r"D:\project-PM\_work\f1_stage_state.json", encoding="utf-8"))
code_to_val = {r["code"]: r["old"] for r in rows if r["type"] == "普通制剂" and r["old"] and not r["zj"]}
print(f"需回滚 {len(code_to_val)} 条（按 code 匹配）")

# 拉全部实例，按 formInstanceId 正确取值 + code 匹配
all_rows = []
p = 1
while True:
    o = search(F1, p)
    all_rows += o.get("data", [])
    if len(o.get("data", [])) < 100: break
    p += 1

ok = fail = skip = 0
for it in all_rows:
    fd = it.get("formData") or {}
    code = str(fd.get(F1_CODE) or "").strip()
    if code not in code_to_val:
        continue
    val = code_to_val[code]
    iid = it.get("formInstanceId")
    code2, msg = put(iid, {F1_STAGE_API: val})
    if code2 == 200:
        ok += 1
    else:
        fail += 1
        print(f"  ✗ {code} → {code2}: {msg}")
    time.sleep(0.08)

print(f"回滚完成：成功 {ok}，失败 {fail}")

# 验证
time.sleep(1)
all2 = []
p = 1
while True:
    o = search(F1, p)
    all2 += o.get("data", [])
    if len(o.get("data", [])) < 100: break
    p += 1
ok_v = 0
bad = []
for it in all2:
    fd = it.get("formData") or {}
    code = str(fd.get(F1_CODE) or "").strip()
    if code in code_to_val:
        old = str(fd.get(F1_STAGE_API) or "").strip()
        if old == code_to_val[code]:
            ok_v += 1
        else:
            bad.append(f"{code}: 期望={code_to_val[code]!r}, 实际={old!r}")
print(f"回读验证 {ok_v}/{len(code_to_val)} 通过")
for b in bad[:10]: print(f"  {b}")
