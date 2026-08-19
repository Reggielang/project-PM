# -*- coding: utf-8 -*-
"""删除 F1 中 48 条原料药产品实例（产品非项目）"""
import json, os, sys, time, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
TOKEN_FILE = r"D:\project-PM\_work\token.json"
token = json.load(open(TOKEN_FILE, encoding="utf-8"))["token"]

report = json.load(open(r"D:\project-PM\_work\submit_report.json", encoding="utf-8"))
inst = {o["code"]: o["instId"] for o in report["ok"]}

# 48 条原料药产品代码（来自 list_api_rows.py 输出）
API_CODES = """AC051-A AM059-A AV319-A AZ004-A BO008-A BU094-A CA026-A CA060-A CA214-A CL167-A
CY018-A CY062-A DE097-A ER175-A ET142-A FC181-A FD242-A FL058-A GO086-1-F-1 GO086-1-F-2
GO086-A GO086-F HY-2003-A IF145-A IN323-A IR012-A IX239-A LA114-A LA231-A LO141-A ME093-A
ME187-A ME220-A MI067-A MO156-A MT002-A NI225-A NU243-A OL293-A OR200-A PA280-A RO170-A
SO053-A SU083-A SZ273-A TH075-A TR285-A ZO014-A""".split()

def delete_inst(inst_id, body_key):
    body = json.dumps({
        "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
        body_key: inst_id,
    }, ensure_ascii=False).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                 data=body, method="DELETE",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()[:300]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]

# 1) 单条验证：SO053-A
code0 = "SO053-A"
iid0 = inst.get(code0)
print(f"验证删除 {code0} ({iid0}):")
for bk in ("formInstId", "formInstanceId"):
    st, body = delete_inst(iid0, bk)
    print(f"  body参数={bk}: [{st}] {body}")
    if st == 200:
        break
else:
    print("  两种参数均失败，中止"); sys.exit(1)

# 2) 批量删除
print(f"\n===== 批量删除 {len(API_CODES)} 条 =====")
ok_n = fail_n = 0
deleted, failed = [], []
for code in API_CODES:
    if code == code0:
        deleted.append(code); ok_n += 1
        print(f"  [OK] {code}（验证已删）")
        continue
    iid = inst.get(code)
    if not iid:
        failed.append((code, "无实例ID")); fail_n += 1
        print(f"  [X] {code} 无实例ID")
        continue
    st, body = delete_inst(iid, "formInstId")
    if st == 200:
        deleted.append(code); ok_n += 1
        print(f"  [OK] {code}")
    else:
        # 重试 formInstanceId 参数
        st2, body2 = delete_inst(iid, "formInstanceId")
        if st2 == 200:
            deleted.append(code); ok_n += 1
            print(f"  [OK] {code}（formInstanceId 参数）")
        else:
            failed.append((code, f"{st}/{st2}: {body[:120]}/{body2[:120]}"))
            fail_n += 1
            print(f"  [X] {code}: {st2} {body2[:200]}")
    time.sleep(0.3)

print(f"\n删除成功 {ok_n}，失败 {fail_n}")
if failed:
    for c, e in failed:
        print(f"  {c}: {e}")
json.dump({"deleted": deleted, "failed": failed},
          open(r"D:\project-PM\_work\delete_report.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("结果已保存: _work\\delete_report.json")
