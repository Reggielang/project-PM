# -*- coding: utf-8 -*-
"""任务 A：F1 制剂项目阶段字段搬家（只动 2 个字段，其他字段不碰）"""
import json, sys, io, urllib.request, urllib.error, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"

F1_CODE = "textfield_zKZ8Xu3y"
F1_TYPE = "radioField_mss9ega9"
F1_STAGE_API = "selectField_mssc233l"  # 现"原料药项目阶段"（原项目阶段）
F1_STAGE_ZJ = "selectField_msy1vtjj"   # 现"制剂项目阶段"

def search(fid, page, size=100):
    body = json.dumps({"formUuid": fid, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

def put(iid, fd):
    body = {"formUuid": F1, "appType": APP, "systemToken": T, "userId": U,
            "formInstanceId": iid,
            "updateFormDataJson": json.dumps(fd)}
    body_b = json.dumps(body).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                 data=body_b, method="PUT",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode()[:100]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]

def s(v):
    return str(v or "").strip()

# 拉全部 F1
all_rows = []
p = 1
while True:
    o = search(F1, p)
    all_rows += o.get("data", [])
    if len(o.get("data", [])) < 100: break
    p += 1

# 筛 82 条需要搬的：普通制剂 + 旧字段有值 + 制剂字段为空
targets = []
for it in all_rows:
    fd = it.get("formData") or {}
    typ, old, zj = s(fd.get(F1_TYPE)), s(fd.get(F1_STAGE_API)), s(fd.get(F1_STAGE_ZJ))
    iid = it.get("formInstanceId")
    code = s(fd.get(F1_CODE))
    if typ == "普通制剂" and old and not zj:
        targets.append({"iid": iid, "code": code, "val": old})

print(f"F1 总实例 {len(all_rows)}，需搬家 {len(targets)} 条")
assert len(targets) == 82, f"期望 82 条，实际 {len(targets)} 条，请检查"

# 分批 PUT
ok = fail = 0
for r in targets:
    fd = {F1_STAGE_ZJ: r["val"], F1_STAGE_API: ""}  # 只动这 2 个字段
    code, msg = put(r["iid"], fd)
    if code == 200:
        ok += 1
    else:
        fail += 1
        print(f"  ✗ {r['code']} → {code}: {msg}")
    time.sleep(0.08)
print(f"完成：成功 {ok}，失败 {fail}")

# 回读验证
print("\n--- 回读验证 ---")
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
    typ, old, zj = s(fd.get(F1_TYPE)), s(fd.get(F1_STAGE_API)), s(fd.get(F1_STAGE_ZJ))
    code = s(fd.get(F1_CODE))
    iid = it.get("formInstanceId")
    # 普通制剂有值的：制剂字段=旧值，原料药字段=空
    target = next((t for t in targets if t["iid"] == iid), None)
    if target:
        if zj == target["val"] and old == "":
            ok_v += 1
        else:
            bad.append(f"{code}: 制剂={zj!r}, 原料药={old!r}")
print(f"回读 {ok_v}/{len(targets)} 通过")
for b in bad[:20]: print(f"  不通过：{b}")
