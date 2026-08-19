# -*- coding: utf-8 -*-
"""刷新 F1/F4/F5 schema，识别新增字段（用户修改后的结构）"""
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

def get(url):
    req = urllib.request.Request(url, headers={"x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

def name_of(it):
    lab = it.get("label") or {}
    return lab.get("zh_CN") if isinstance(lab, dict) else str(lab)

for f, fid in FORMS.items():
    d = get(f"https://api.dingtalk.com/v1.0/yida/forms/definitions/{APP}/{fid}?systemToken={T}&userId={U}")
    json.dump(d, open(rf"D:\project-PM\_work\{f.lower()}_schema_new.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"\n===== {f} =====")
    for it in d.get("result", []):
        c = it.get("componentName") or ""
        n = name_of(it)
        if it.get("fieldId") and c in ("SelectField", "RadioField", "DateField"):
            print(f"  {c:14s} | {it['fieldId']:30s} | {n}")

# 特别列出 F4 中与"获批时间"相关的字段
print("\n===== F4 与 获批/阶段/市场/时间 相关的所有字段 =====")
d4 = json.load(open(r"D:\project-PM\_work\f4_schema_new.json", encoding="utf-8"))
for it in d4.get("result", []):
    n = name_of(it)
    if it.get("fieldId") and any(k in n for k in ("获批", "阶段", "市场", "时间")):
        print(f"  {it.get('componentName'):14s} | {it['fieldId']:30s} | {n}")
