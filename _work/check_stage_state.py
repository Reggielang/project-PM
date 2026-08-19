# -*- coding: utf-8 -*-
"""只读：F1 两阶段字段现状 + F4 新数字字段现状（不修改任何数据）"""
import json, sys, io, urllib.request
from collections import Counter
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
F4 = "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1"

# F1 字段
F1_CODE = "textfield_zKZ8Xu3y"        # 项目代码
F1_TYPE = "radioField_mss9ega9"        # 项目类型 API/普通制剂
F1_STAGE_OLD = "selectField_mssc233l"  # 原料药项目阶段（原"项目阶段"）
F1_STAGE_ZJ = "selectField_msy1vtjj"   # 制剂项目阶段（新增）

def search(fid, page, size=100):
    body = json.dumps({"formUuid": fid, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

def alli(fid):
    out = []
    p = 1
    while True:
        o = search(fid, p)
        out += o.get("data", [])
        if len(o.get("data", [])) < 100:
            break
        p += 1
    return out

def s(v):
    return str(v or "").strip()

f1 = alli(F1)
print(f"F1 实例数 {len(f1)}")
c = Counter()
rows = []
for it in f1:
    fd = it.get("formData") or {}
    code, typ = s(fd.get(F1_CODE)), s(fd.get(F1_TYPE))
    old, zj = s(fd.get(F1_STAGE_OLD)), s(fd.get(F1_STAGE_ZJ))
    rows.append({"iid": it.get("formInstId") or it.get("processInstanceId"),
                 "code": code, "type": typ, "old": old, "zj": zj})
    c[(typ, bool(old), bool(zj))] += 1
json.dump(rows, open(r"D:\project-PM\_work\f1_stage_state.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("(类型, 有旧值, 有新制剂值) 分布:", dict(c))
print("\n按类型 × 旧值分布:")
d = Counter()
for r in rows:
    d[(r["type"], r["old"] or "<空>")] += 1
for k in sorted(d):
    print(f"  {k[0]:6s} | {k[1]:20s} x{d[k]}")
print("\n制剂项目阶段(msy1vtjj)非空的实例:")
for r in rows:
    if r["zj"]:
        print(f"  {r['code']} | {r['type']} | 制剂阶段={r['zj']} | 旧字段={r['old']}")

# F4 三个新数字字段
print("\n===== F4 获批时间数字字段现状 =====")
f4 = alli(F4)
NEW = {"numberField_msy31oce": "中国获批时间", "numberField_msy31ocf": "美国获批时间",
       "numberField_msy31ocg": "欧洲获批时间"}
nonempty = 0
f4rows = []
for it in f4:
    fd = it.get("formData") or {}
    code = s(fd.get("selectField_mss9z58f"))
    vals = {k: fd.get(k) for k in NEW}
    f4rows.append({"iid": it.get("formInstId") or it.get("processInstanceId"),
                   "code": code, "vals": vals,
                   "cn": s(fd.get("selectField_mssdigav")),
                   "us": s(fd.get("selectField_mssdigaw")),
                   "eu": s(fd.get("selectField_mssdigax"))})
    if any(v not in (None, "") for v in vals.values()):
        nonempty += 1
        print(f"  已有值: {code} | {vals}")
json.dump(f4rows, open(r"D:\project-PM\_work\f4_newdate_state.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print(f"F4 共 {len(f4)} 条，获批时间字段已有值的 {nonempty} 条")
