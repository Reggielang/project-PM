# -*- coding: utf-8 -*-
"""统计 F1 实例构成（项目代码去重）与 F3 使用月份范围"""
import json, urllib.request, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
F3 = "FORM-855D895EB08F426AA57736A0C3FD3B77Z1KB"

def search(form_uuid, page, size=100):
    body = json.dumps({"formUuid": form_uuid, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

# F1: 项目代码去重
codes = {}
page = 1
while True:
    obj = search(F1, page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        c = str(fd.get("textfield_zKZ8Xu3y") or "").strip()
        if not c:
            c = "<空代码>"
        codes[c] = codes.get(c, 0) + 1
    if len(obj.get("data", [])) < 100:
        break
    page += 1
dup = {c: n for c, n in codes.items() if n > 1}
print(f"F1 总实例 {sum(codes.values())}, 不同项目代码 {len(codes)}, 重复代码 {len(dup)}")
for c, n in sorted(dup.items()):
    print(f"  重复: {c} x{n}")

# F3: 使用月份范围
months = {}
page = 1
while True:
    obj = search(F3, page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        m = fd.get("dateField_msqx68r8")
        if m:
            months.setdefault(m, 0)
            months[m] += 1
        else:
            months.setdefault("<空>", 0)
            months["<空>"] += 1
    if len(obj.get("data", [])) < 100:
        break
    page += 1
import datetime
def fmt(ms):
    try:
        return datetime.datetime.fromtimestamp(ms / 1000).strftime("%Y-%m")
    except Exception:
        return str(ms)
print(f"\nF3 总实例 {sum(months.values())}, 不同月份 {len(months)}")
for m in sorted(months, key=lambda x: (x == "<空>", fmt(x))):
    print(f"  {fmt(m)}: {months[m]} 条")
