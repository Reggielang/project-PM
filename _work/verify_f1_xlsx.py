# -*- coding: utf-8 -*-
"""验证更新后的 F1 补充文件：139 行、代码唯一、与库内 139 代码一致"""
import json, openpyxl, collections, urllib.request

# 文件代码
wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]
file_codes = []
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 1).value
    if v:
        file_codes.append(str(v).strip())
print(f"文件数据行: {len(file_codes)}, 唯一: {len(set(file_codes))}")
dups = [c for c, n in collections.Counter(file_codes).items() if n > 1]
print(f"重复: {dups if dups else '无'}")

# 库内代码
APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
db_codes = set()
page = 1
while True:
    body = json.dumps({"formUuid": FORM, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": 100}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    obj = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        db_codes.add(str(fd.get("textfield_zKZ8Xu3y") or "").strip())
    if len(obj.get("data", [])) < 100:
        break
    page += 1
print(f"库内唯一代码: {len(db_codes)}")

fs = set(file_codes)
print(f"文件有库无: {sorted(fs - db_codes)}")
print(f"库有文件无: {sorted(db_codes - fs)}")
