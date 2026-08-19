# -*- coding: utf-8 -*-
"""Task C：F4 仿制药新注册分类 → F1 注册分类（按项目代码匹配）"""
import json, sys, io, urllib.request, urllib.error, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
F1_CODE = "textfield_zKZ8Xu3y"
F1_REG = "textField_mss9egae"  # 注册分类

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
            return r.status, r.read().decode()[:200]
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

# 加载待更新列表
updates = json.load(open(r"D:\project-PM\_work\task_c_updates.json", encoding="utf-8"))
print(f"待更新 {len(updates)} 条\n")

# ========= 单样本测试 =========
sample = updates[0]
print(f"--- 单样本测试：{sample['code']} ---")
print(f"  值: {sample['f4_val'][:80]!r}")
st, msg = put(sample["iid"], {F1_REG: sample["f4_val"]})
print(f"  PUT: {st} {msg}")
time.sleep(1)

# 回读样本
d = search(F1, 1)
for it in d["data"]:
    fd = it.get("formData") or {}
    if str(fd.get(F1_CODE) or "").strip() == sample["code"]:
        actual = str(fd.get(F1_REG) or "").strip()
        print(f"  回读: {actual[:80]!r}")
        if actual != sample["f4_val"]:
            print("\n✗ 样本测试失败！值未写入。")
            sys.exit(1)
        break
print("✓ 样本通过，继续批量\n")

# ========= 批量 =========
ok = fail = 0
fails = []
for u in updates[1:]:
    st, msg = put(u["iid"], {F1_REG: u["f4_val"]})
    if st == 200:
        ok += 1
    else:
        fail += 1
        fails.append((u["code"], st, msg))
    time.sleep(0.06)
print(f"批量完成：成功 {ok}，失败 {fail}")
if fails:
    for f in fails[:5]: print(f"  {f}")

# ========= 回读验证 =========
time.sleep(1.5)
all_v = []
p = 1
while True:
    o = search(F1, p); all_v += o.get("data", [])
    if len(o.get("data", [])) < 100: break
    p += 1

ok_v = 0
bad = []
upd_by_iid = {u["iid"]: u for u in updates}
for it in all_v:
    fd = it.get("formData") or {}
    iid = it.get("formInstanceId")
    u = upd_by_iid.get(iid)
    if not u: continue
    actual = str(fd.get(F1_REG) or "").strip()
    if actual == u["f4_val"]:
        ok_v += 1
    else:
        bad.append(f"{u['code']}: 期望={u['f4_val'][:30]!r}, 实际={actual[:30]!r}")

print(f"\n回读验证 {ok_v}/{len(updates)} 通过")
for b in bad[:5]: print(f"  {b}")
