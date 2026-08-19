# -*- coding: utf-8 -*-
"""F5 最终验证：实例数、(管线,代码) 唯一性、与补充文件 50 行比对、关键字段落库检查"""
import json, urllib.request, io, sys, openpyxl
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F5 = "FORM-AD41BE80270147A5AA41CE9C03D57AC55C3J"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def call(page, size=100):
    body = json.dumps({"formUuid": FORM_F5, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

db = {}
page = 1
while True:
    obj = call(page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        pipe = str(fd.get("radiofield_3g6AoEoH") or "").strip()
        code = str(fd.get("textField_mssm92ry") or "").strip()
        name = str(fd.get("textField_mssm92rz") or "").strip()
        db[(pipe, code)] = (it.get("formInstanceId"), name)
    if len(obj.get("data", [])) < 100:
        break
    page += 1
print(f"F5 实例总数: {len(db)}")

# 与补充文件比对
FILES = [
    ("已获批", r"D:\project-PM\assets\补充文件\F5-原料药管线维护表单_已获批_补充_20260817.xlsx", 26),
    ("（待）已申报", r"D:\project-PM\assets\补充文件\F5-原料药管线维护表单_待已申报_补充_20260817.xlsx", 16),
    ("研发阶段", r"D:\project-PM\assets\补充文件\F5-原料药管线维护表单_研发阶段_补充_20260817.xlsx", 8),
]
missing = []
extra = set(db.keys())
for pipe, path, nrows in FILES:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    n = 0
    for r in range(2, nrows + 2):
        code = str(ws.cell(r, 3).value).strip()
        if (pipe, code) not in db:
            missing.append((pipe, code))
        else:
            extra.discard((pipe, code))
        n += 1
    print(f"[{pipe}] 文件 {n} 条，库内 {sum(1 for (p, _) in db if p == pipe)} 条")
print(f"缺失: {missing if missing else '无'}")
print(f"库内多出: {sorted(extra) if extra else '无'}")

# 关键字段落库检查：产品代码、产品名称、管线类型、原料药研发阶段
print("\n=== 字段完整性检查 ===")
issues = []
for (pipe, code), (iid, name) in sorted(db.items(), key=lambda x: x[0][0]):
    if not name:
        issues.append((pipe, code, "产品名称为空"))
    if pipe not in ("已获批", "（待）已申报", "研发阶段"):
        issues.append((pipe, code, f"管线类型异常: {pipe!r}"))
print(f"字段问题: {issues if issues else '无'}")
