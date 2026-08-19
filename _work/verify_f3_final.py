# -*- coding: utf-8 -*-
"""F3 最终核对：371 条 = 204(2026-06) + 167(2025-12)，与源文件比对完整性"""
import json, urllib.request, collections, openpyxl

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F3 = "FORM-855D895EB08F426AA57736A0C3FD3B77Z1KB"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def call(page, size=100):
    body = json.dumps({"formUuid": FORM_F3, "appType": APP, "systemToken": SYSTEM_TOKEN,
                       "userId": USER_ID, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

months = {1764518400000: "2025-12", 1780243200000: "2026-06"}
groups = collections.defaultdict(set)
total = 0
page = 1
while True:
    obj = call(page)
    for it in obj.get("data", []):
        total += 1
        fd = it.get("formData") or {}
        code = str(fd.get("selectField_msoc7jhm") or "(空)").strip()
        ts = fd.get("dateField_msqx68r8")
        groups[months.get(ts, f"未知{ts}")].add(code)
    if len(obj.get("data", [])) < 100:
        break
    page += 1

print(f"实例总数: {total}")
for m, codes in sorted(groups.items()):
    print(f"  {m}: {len(codes)} 个唯一代码")

# 与源文件比对
wb = openpyxl.load_workbook(r"D:\project-PM\assets\项目2026年实际支出及项目累计至20260631实际支出数据.xlsx", data_only=True)
ws = wb["项目支出情况"]
src_cur, src_pre = set(), set()
for r in range(2, ws.max_row + 1):
    code = ws.cell(r, 1).value
    pre, cur = ws.cell(r, 2).value, ws.cell(r, 3).value
    if code is None or str(code).strip() == "":
        continue
    code = str(code).strip()
    if code == "合计":
        continue
    if cur is not None and str(cur).strip() not in ("N/A", "NA", "/", "-", ""):
        src_cur.add(code)
    if pre is not None and str(pre).strip() not in ("N/A", "NA", "/", "-", ""):
        src_pre.add(code)

d206 = groups.get("2026-06", set())
d2512 = groups.get("2025-12", set())
print(f"\n2026-06: 源 {len(src_cur)} vs 库 {len(d206)}")
print(f"  库缺: {sorted(src_cur - d206)}")
print(f"  库多: {sorted(d206 - src_cur)}")
print(f"2025-12: 源有值 {len(src_pre)} vs 库 {len(d2512)}")
print(f"  库缺: {sorted(src_pre - d2512)}")
print(f"  库多: {sorted(d2512 - src_pre)}")
