# -*- coding: utf-8 -*-
"""F1 最终审计：库里 139 条 vs 补充文件 140 行（91 制剂+48 原料药），比对完整性"""
import json, urllib.request, collections, openpyxl

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def call(page, size=100):
    body = json.dumps({"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                       "userId": USER_ID, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

db_codes = collections.Counter()
page = 1
while True:
    obj = call(page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        c = str(fd.get("textfield_zKZ8Xu3y") or "").strip()
        db_codes[c] += 1
    if len(obj.get("data", [])) < 100:
        break
    page += 1
print(f"库内实例: {sum(db_codes.values())}, 唯一代码: {len(db_codes)}, 重复: {[(c,n) for c,n in db_codes.items() if n>1]}")

# 补充文件 140 行（91 制剂 + 48 原料药 + 1 表头）
wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]
file_codes = set()
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 1).value
    if v and str(v).strip():
        file_codes.add(str(v).strip())
print(f"补充文件代码: {len(file_codes)} 行")

db_set = set(db_codes)
print(f"\n文件中但库里没有: {len(file_codes - db_set)}")
for c in sorted(file_codes - db_set):
    print(f"  !! {c}")
print(f"库中但文件里没有: {len(db_set - file_codes)}")
for c in sorted(db_set - file_codes):
    print(f"  ?? {c}")

# 项目类型统计
types = collections.Counter()
page = 1
while True:
    obj = call(page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        types[str(fd.get("radioField_mss9ega9") or "(空)")] += 1
    if len(obj.get("data", [])) < 100:
        break
    page += 1
print(f"\n项目类型分布: {dict(types)}")
