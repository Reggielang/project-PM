# -*- coding: utf-8 -*-
"""统计 F1/F4/F5 所有 Select/Radio 字段的实例值分布，用于枚举对齐审计"""
import json, sys, io, urllib.request
from collections import Counter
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

def get(url):
    req = urllib.request.Request(url, headers={"x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

def search(form_uuid, page, size=100):
    body = json.dumps({"formUuid": form_uuid, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

def name_of(item):
    lab = item.get("label") or {}
    return lab.get("zh_CN") if isinstance(lab, dict) else str(lab)

def norm(v):
    if v is None:
        return "<空>"
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    return str(v).strip() or "<空>"

out = {}
for f, fid in FORMS.items():
    schema = json.load(open(rf"D:\project-PM\_work\{f.lower()}_schema.json", encoding="utf-8"))
    enum_fields = {}
    for item in schema.get("result", []):
        c = item.get("componentName") or ""
        if c in ("SelectField", "RadioField") and item.get("fieldId"):
            enum_fields[item["fieldId"]] = name_of(item)
    # 取全部实例
    dist = {fid_: Counter() for fid_ in enum_fields}
    page = 1
    total = 0
    while True:
        obj = search(fid, page)
        rows = obj.get("data", [])
        total += len(rows)
        for it in rows:
            fd = it.get("formData") or {}
            for fid_, cnt in dist.items():
                if fid_ in fd:
                    cnt[norm(fd[fid_])] += 1
        if len(rows) < 100:
            break
        page += 1
    out[f] = {"total": total, "fields": {fid_: {"label": lab, "dist": dict(cnt)} for fid_, (lab, cnt) in
              [(k, (enum_fields[k], v)) for k, v in dist.items()]}}

json.dump(out, open(r"D:\project-PM\_work\enum_dist.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

for f, info in out.items():
    print(f"===== {f} (实例 {info['total']}) =====")
    for fid_, fi in info["fields"].items():
        print(f"  [{fi['label']}] {fid_}: {dict(fi['dist'])}")
