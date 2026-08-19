# -*- coding: utf-8 -*-
"""全量更新 140 条项目阶段（selectField_mssc233l），F1 已有值优先"""
import json, time, urllib.request, urllib.error, collections

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
TOKEN_FILE = r"D:\project-PM\_work\token.json"

token = json.load(open(TOKEN_FILE, encoding="utf-8"))["token"]
report = json.load(open(r"D:\project-PM\_work\submit_report.json", encoding="utf-8"))
inst = {o["code"]: o["instId"] for o in report["ok"]}
plan = json.load(open(r"D:\project-PM\_work\stage_plan.json", encoding="utf-8"))

def update_inst(inst_id, data_dict):
    body = json.dumps({
        "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
        "formInstanceId": inst_id,
        "updateFormDataJson": json.dumps(data_dict, ensure_ascii=False),
    }, ensure_ascii=False).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                 data=body, method="PUT",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()[:200]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]

ok, fail, skipped = [], [], []
for p in plan["plan"]:
    code = p["code"]
    # F1 已有值优先，否则新提取值
    value = p.get("f1_stage") or p["value"]
    if not value:
        continue
    iid = inst.get(code)
    if not iid:
        skipped.append({"code": code, "err": "无实例ID"})
        continue
    st, body = update_inst(iid, {"selectField_mssc233l": value})
    if st == 200:
        ok.append({"code": code, "value": value})
    else:
        fail.append({"code": code, "value": value, "err": f"[{st}] {body[:200]}"})
    time.sleep(0.3)

# GO086 两条（F1 已有研发中，plan 里为空）
for code, val in [("GO086（中美英加）", "研发中"), ("GO086-1（中英加）", "研发中")]:
    iid = inst.get(code)
    if not iid:
        skipped.append({"code": code, "err": "无实例ID"})
        continue
    st, body = update_inst(iid, {"selectField_mssc233l": val})
    if st == 200:
        ok.append({"code": code, "value": val})
    else:
        fail.append({"code": code, "value": val, "err": f"[{st}] {body[:200]}"})
    time.sleep(0.3)

print(f"成功: {len(ok)}  失败: {len(fail)}  跳过: {len(skipped)}")
if fail:
    print("\n失败明细（值可能不在宜搭选项内）:")
    for f in fail:
        print(f"  {f['code']} 值={f['value']!r}: {f['err']}")
if skipped:
    print("\n跳过:")
    for s in skipped:
        print(f"  {s['code']}: {s['err']}")

dist = collections.Counter(o["value"] for o in ok)
print("\n成功值分布:")
for v, n in dist.most_common():
    print(f"  {v!r}: {n}")
json.dump({"ok": ok, "fail": fail, "skipped": skipped},
          open(r"D:\project-PM\_work\stage_submit_report.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
