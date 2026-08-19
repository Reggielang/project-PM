# -*- coding: utf-8 -*-
"""任务 A（第二次尝试）：82 条 普通制剂 项目阶段值搬到新字段 selectField_msy1vtjj
策略：
  1. 单样本测试 1 条，验证 PUT 能否写入新字段
  2. 测试通过 → 批量 82 条
  3. 回读验证
"""
import json, sys, io, urllib.request, urllib.error, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"

F1_CODE = "textfield_zKZ8Xu3y"
F1_TYPE = "radioField_mss9ega9"
F1_STAGE_API = "selectField_mssc233l"   # 原料药项目阶段（旧字段，将清空）
F1_STAGE_ZJ = "selectField_msy1vtjj"    # 制剂项目阶段（新字段，将写入）

# 13 种旧值 → 6 种新值 映射
MAP = {
    "已获批": "已获批",
    "完成PV": "申报资料撰写及稳定性考察",
    "已完成PV": "申报资料撰写及稳定性考察",
    "处方工艺开发中": "处方工艺",
    "研发中": "处方工艺",
    "小试处方工艺开发": "处方工艺",
    "小试处方工艺开发研究": "处方工艺",
    "小试处方工艺研究": "处方工艺",
    "待启动": "待启动",
    "待有客户后启动": "待启动",
    "技术转移进行中": "技术转移",
    "技术转移阶段": "技术转移",
    "原料药审计": "处方工艺",       # 用户确认 2026-08-18（原推断为技术转移，改为处方工艺）
    "专业审评中": "注册审评",
}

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
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                 data=json.dumps(body).encode(), method="PUT",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode()[:200]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]

def alli(fid):
    out = []; p = 1
    while True:
        o = search(fid, p); out += o.get("data", [])
        if len(o.get("data", [])) < 100: break
        p += 1
    return out

# 构建待处理 targets
all_rows = alli(F1)
targets = []
for it in all_rows:
    fd = it.get("formData") or {}
    code = str(fd.get(F1_CODE) or "").strip()
    typ = str(fd.get(F1_TYPE) or "").strip()
    old = str(fd.get(F1_STAGE_API) or "").strip()
    zj = str(fd.get(F1_STAGE_ZJ) or "").strip()
    iid = it.get("formInstanceId")
    if typ == "普通制剂" and old and not zj:
        if old not in MAP:
            print(f"警告：未知旧值 {old!r} for {code}")
            continue
        targets.append({"iid": iid, "code": code, "old": old, "new": MAP[old]})

print(f"待处理 {len(targets)} 条")
# 统计映射分布
from collections import Counter
c = Counter(t["new"] for t in targets)
for k, v in c.most_common(): print(f"  → {k}: {v}")

# ========= 单样本测试 =========
print("\n--- 单样本测试（第 1 条） ---")
sample = targets[0]
print(f"  样本: {sample['code']} {sample['old']!r} → {sample['new']!r}")
st, msg = put(sample["iid"], {F1_STAGE_ZJ: sample["new"], F1_STAGE_API: ""})
print(f"  PUT 返回: {st} {msg}")
time.sleep(1)

# 回读样本
all_after = alli(F1)
sample_after = next(x for x in all_after if x.get("formInstanceId") == sample["iid"])
fd_a = sample_after.get("formData") or {}
zj_v = str(fd_a.get(F1_STAGE_ZJ) or "").strip()
api_v = str(fd_a.get(F1_STAGE_API) or "").strip()
print(f"  回读: 制剂阶段={zj_v!r}, 原料药阶段={api_v!r}")
if zj_v != sample["new"] or api_v != "":
    print("\n✗ 样本测试失败！停止执行，不继续批量。请检查新字段选项。")
    sys.exit(1)
print("✓ 样本通过，继续批量\n")

# ========= 批量（剩余 81 条）=============
ok = fail = 0
fails = []
for t in targets[1:]:
    st, msg = put(t["iid"], {F1_STAGE_ZJ: t["new"], F1_STAGE_API: ""})
    if st == 200:
        ok += 1
    else:
        fail += 1
        fails.append((t["code"], st, msg))
    time.sleep(0.06)
print(f"批量完成：成功 {ok}，失败 {fail}")
if fails:
    print("失败明细：")
    for f in fails[:10]: print(f"  {f}")

# ========= 全量回读验证 =========
time.sleep(1.5)
all_v = alli(F1)
ok_v = 0
bad = []
target_by_iid = {t["iid"]: t for t in targets}
for it in all_v:
    fd = it.get("formData") or {}
    iid = it.get("formInstanceId")
    t = target_by_iid.get(iid)
    if not t: continue
    zj = str(fd.get(F1_STAGE_ZJ) or "").strip()
    api = str(fd.get(F1_STAGE_API) or "").strip()
    if zj == t["new"] and api == "":
        ok_v += 1
    else:
        bad.append(f"{t['code']}: 期望={t['new']!r}/空, 实际={zj!r}/{api!r}")
print(f"\n回读验证 {ok_v}/{len(targets)} 通过")
for b in bad[:10]: print(f"  {b}")
