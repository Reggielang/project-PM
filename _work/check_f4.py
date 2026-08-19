# -*- coding: utf-8 -*-
"""F4 导入前核对：3 个版本文件 97 条 —— 代码唯一性、是否在 F1 库、日期格式、空值统计"""
import json, openpyxl, collections, urllib.request

# 1) 拉 F1 库代码
APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
f1_codes = set()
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
        f1_codes.add(str(fd.get("textfield_zKZ8Xu3y") or "").strip())
    if len(obj.get("data", [])) < 100:
        break
    page += 1
print(f"F1 库代码: {len(f1_codes)}")

FILES = {
    "已获批": r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_已获批_补充_20260817.xlsx",
    "待已申报": r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_待已申报_补充_20260817.xlsx",
    "研发阶段": r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_研发阶段_补充_20260817.xlsx",
}
all_codes = collections.Counter()
for ver, path in FILES.items():
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    codes, empty_required, bad_dates = [], [], []
    for r in range(2, ws.max_row + 1):
        code = ws.cell(r, 1).value
        if code is None or str(code).strip() == "":
            empty_required.append(r)
            continue
        code = str(code).strip()
        codes.append(code)
        all_codes[code] += 1
        # 日期列检查：待已申报列5、研发列5
        date_v = ws.cell(r, 5).value
        if date_v is not None and not isinstance(date_v, (int, float)):
            dv = str(date_v).strip()
            if dv and not (len(dv) == 10 and dv[4] == "-" and dv[7] == "-"):
                bad_dates.append((code, dv[:40]))
    print(f"\n[{ver}] 数据行: {len(codes)}, 代码为空行: {empty_required}")
    print(f"  代码唯一: {len(set(codes))}")
    not_in_f1 = sorted(set(codes) - f1_codes)
    print(f"  不在F1库的代码: {len(not_in_f1)}")
    for c in not_in_f1:
        print(f"    ?? {c}")
    if bad_dates:
        print(f"  非标准日期: {len(bad_dates)}")
        for c, d in bad_dates[:10]:
            print(f"    {c}: {d!r}")
    else:
        print("  日期格式 OK（均为 YYYY-MM-DD 或空）")

cross = {c: n for c, n in all_codes.items() if n > 1}
print(f"\n跨版本重复代码: {cross if cross else '无'}")
print(f"合计数据行: {sum(len(set(all_codes)) for _ in [0])}（唯一）")
