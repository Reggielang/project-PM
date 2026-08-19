# -*- coding: utf-8 -*-
"""全量核对 F1 当前实例：列出所有 code，与期望（91 制剂 + 48 原料药）对比找多余/缺失"""
import json, urllib.request, urllib.error, collections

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
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())

# 全量拉取
all_inst = {}
page = 1
while True:
    obj = call(page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        code = fd.get("textfield_zKZ8Xu3y")
        all_inst[str(code).strip() if code else "(空)"] = it.get("formInstanceId")
    total = obj.get("totalCount", 0)
    if page * 100 >= total:
        break
    page += 1

print(f"totalCount={total}, 收集到 {len(all_inst)} 个唯一代码")

# 期望清单
exp_form = set("""AB300 AC051 AM059 AV319 AZ004 BE006 BL302 BO008 BU275 CA026 CA214 CA218 CA288 CL167
CR287 CY018 CY062-1 DE097 DI217 DO011 EP036 ER175-A""".split())  # 占位，从提交报告读
report = json.load(open(r"D:\project-PM\_work\submit_report.json", encoding="utf-8"))
ok_codes = {o["code"]: o["instId"] for o in report["ok"]}
print(f"submit_report 记录的代码: {len(ok_codes)} 个")

inst2code = {v: k for k, v in all_inst.items()}
# 报告里的 instId 是否都在库
missing_in_report = [c for c, i in ok_codes.items() if i not in inst2code]
print(f"报告中但库里找不到的 instId: {len(missing_in_report)} {missing_in_report[:10]}")

# 按 instId 列出全部（找出重复 code 实例）
code_insts = collections.defaultdict(list)
for code, iid in all_inst.items():
    code_insts[code].append(iid)
dups = {c: v for c, v in code_insts.items() if len(v) > 1}
print(f"\n重复代码实例: {len(dups)}")
for c, v in sorted(dups.items()):
    print(f"  {c}: {v}")
print(f"\n实例总数: {sum(len(v) for v in code_insts.values())}")
