# -*- coding: utf-8 -*-
"""枚举审计明细：输出 F4/F1/F5 非标准枚举值的实例清单"""
import json, sys, io, urllib.request
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

FORMS = {
    "F1": "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1",
    "F4": "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1",
    "F5": "FORM-AD41BE80270147A5AA41CE9C03D57AC55C3J",
}

def search(form_uuid, page, size=100):
    body = json.dumps({"formUuid": form_uuid, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

def all_instances(fid):
    out = []
    page = 1
    while True:
        obj = search(fid, page)
        rows = obj.get("data", [])
        out.extend(rows)
        if len(rows) < 100:
            break
        page += 1
    return out

def s(v):
    return str(v or "").strip()

# F4 问题字段
F4 = FORMS["F4"]
f4_rows = all_instances(F4)
print(f"F4 实例 {len(f4_rows)}")

def code_of(fd):
    return s(fd.get("selectField_mss9z58f")) or "<空>"

def type_of(fd):
    return s(fd.get("radioField_msr3ti4m"))

print("\n--- 项目最高阶段(selectField_msscc3bg) 非空值 ---")
for it in f4_rows:
    fd = it.get("formData") or {}
    v = s(fd.get("selectField_msscc3bg"))
    if v:
        print(f"  {code_of(fd)} | {type_of(fd)} | {v!r}")

print("\n--- 是否集采(radioField_msr8w7ma) 非'是/否' ---")
for it in f4_rows:
    fd = it.get("formData") or {}
    v = s(fd.get("radioField_msr8w7ma"))
    if v and v not in ("是", "否"):
        print(f"  {code_of(fd)} | {type_of(fd)} | {v!r}")

print("\n--- 是否重点考虑国外市场(radioField_msr8w7lu) 非'是/否' ---")
for it in f4_rows:
    fd = it.get("formData") or {}
    v = s(fd.get("radioField_msr8w7lu"))
    if v and v not in ("是", "否"):
        print(f"  {code_of(fd)} | {type_of(fd)} | {v!r}")

print("\n--- 中/美/欧市场阶段 非'已获批'清单 ---")
for fld, name in [("selectField_mssdigav", "中国"), ("selectField_mssdigaw", "美国"), ("selectField_mssdigax", "欧洲")]:
    print(f"  [{name}]")
    for it in f4_rows:
        fd = it.get("formData") or {}
        v = s(fd.get(fld))
        if v and v != "已获批":
            one = v.replace("\n", " / ")
            print(f"    {code_of(fd)} | {type_of(fd)} | {one[:80]}")

print("\n--- 3条存量实例(AZ004/PE003/DO011)管线类型 ---")
for it in f4_rows:
    fd = it.get("formData") or {}
    if code_of(fd) in ("AZ004", "PE003", "DO011"):
        print(f"  {code_of(fd)} | 管线类型={type_of(fd)} | 产品={s(fd.get('selectField_mssaohkf'))[:30]}")

print("\n--- F4 产品类别与F1变体对照（F4非F1有的值） ---")
f1_rows = all_instances(FORMS["F1"])
f1_cats = set()
for it in f1_rows:
    fd = it.get("formData") or {}
    v = s(fd.get("selectField_mssa90q3"))
    if v:
        f1_cats.add(v)
f4_cats = {}
for it in f4_rows:
    fd = it.get("formData") or {}
    v = s(fd.get("selectField_msr8w7la"))
    if v:
        f4_cats.setdefault(v, []).append(code_of(fd))
print("  F4 有但 F1 没有的类别值:")
for v, codes in sorted(f4_cats.items()):
    if v not in f1_cats:
        print(f"    {v!r}: {len(codes)} 条 e.g. {codes[:6]}")

# F1 项目阶段 + F5 制剂项目阶段 实例清单
print("\n--- F1 项目阶段(selectField_mssc233l) 全部值分布 ---")
from collections import Counter
c = Counter()
for it in f1_rows:
    fd = it.get("formData") or {}
    v = s(fd.get("selectField_mssc233l"))
    c[v or "<空>"] += 1
for v, n in c.most_common():
    print(f"  {v}: {n}")

print("\n--- F5 制剂项目阶段(selectField_mssc4xk1) 全部值分布 ---")
f5_rows = all_instances(FORMS["F5"])
c5 = Counter()
for it in f5_rows:
    fd = it.get("formData") or {}
    v = s(fd.get("selectField_mssc4xk1"))
    c5[v or "<空>"] += 1
for v, n in c5.most_common():
    print(f"  {v}: {n}")
