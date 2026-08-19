# -*- coding: utf-8 -*-
"""全量盘点：拉取表单全部实例，按代码汇总（找缺失/重复）"""
import json, urllib.request, urllib.error, collections, openpyxl, glob

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

all_insts = []
for page in range(1, 20):
    body = {
        "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
        "currentPage": page, "pageSize": 100,
    }
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    with urllib.request.urlopen(req, timeout=30) as resp:
        obj = json.loads(resp.read().decode())
    data = obj.get("data", [])
    if not data:
        break
    all_insts.extend(data)
    print(f"page{page}: {len(data)} 条")

print(f"\n共 {len(all_insts)} 条实例")
by_code = collections.defaultdict(list)
for inst in all_insts:
    iid = inst.get("formInstanceId")
    try:
        iv = json.loads(inst.get("instanceValue", "[]"))
        code = next((c["fieldData"].get("value", "") for c in iv
                     if c.get("fieldId") == "textfield_zKZ8Xu3y"), "")
    except Exception:
        code = ""
    by_code[code].append(iid)

with open(r"D:\project-PM\_work\audit.json", "w", encoding="utf-8") as f:
    json.dump({k: v for k, v in by_code.items()}, f, ensure_ascii=False, indent=1)

# 与 F1 140 个代码对比
w2 = openpyxl.load_workbook(glob.glob(r"D:\project-PM\assets\补充文件\F1-项目主数据表*.xlsx")[0])
ws = w2["数据"]
f1_codes = [str(ws.cell(r, 1).value).strip() for r in range(2, ws.max_row + 1) if ws.cell(r, 1).value]

missing = [c for c in f1_codes if not by_code.get(c)]
multi = {c: v for c, v in by_code.items() if len(v) > 1 and c in f1_codes}
print(f"\nF1 代码 {len(f1_codes)} 个")
print(f"系统实例 {len(all_insts)} 条")
print(f"\n缺失的代码 ({len(missing)}):")
for c in missing:
    print(f"  {c!r}")
print(f"\n重复的代码 ({len(multi)}):")
for c, ids in multi.items():
    print(f"  {c!r}: {len(ids)} 条 -> {ids}")
print("\n系统内但不在F1的代码:")
extra = {c: v for c, v in by_code.items() if c not in f1_codes}
for c, ids in extra.items():
    print(f"  {c!r}: {len(ids)} 条")
