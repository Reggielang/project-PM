# -*- coding: utf-8 -*-
"""F3 预算使用表单提交：205 条支出记录
字段: selectField_msoc7jhm=关联项目(代码) dateField_msqx68r8=使用月份(2026-06) numberField_msr3oivp=实际使用金额
流程: 2 条测试(制剂AB300 + 原料药SO053-A) → 批量 205 → 回读抽查 → 汇总"""
import json, sys, time, urllib.request, urllib.error, openpyxl
from datetime import datetime

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F3 = "FORM-855D895EB08F426AA57736A0C3FD3B77Z1KB"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

SRC_XLSX = r"D:\project-PM\assets\项目2026年实际支出及项目累计至20260631实际支出数据.xlsx"
TEST_CODES = ["AB300", "SO053-A"]  # 制剂 + 原料药 各 1 条

def api(method, url, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:500]

# 读取支出文件
wb = openpyxl.load_workbook(SRC_XLSX, data_only=True)
ws = wb["项目支出情况"]
rows = []  # (code, amount)
for r in range(2, ws.max_row + 1):
    code = ws.cell(r, 1).value
    amt = ws.cell(r, 3).value  # 2026年1-6月累计投入
    if code is None or str(code).strip() == "":
        continue
    code = str(code).strip()
    if amt is None or str(amt).strip() in ("N/A", "NA", "/", "-", ""):
        print(f"  !! 行{r} {code} 金额为空，跳过")
        continue
    rows.append((code, float(str(amt).replace(",", ""))))
print(f"待提交: {len(rows)} 条")

month_ts = int(datetime(2026, 6, 1).timestamp() * 1000)

def submit(code, amt):
    fd = {"selectField_msoc7jhm": code,
          "dateField_msqx68r8": month_ts,
          "numberField_msr3oivp": amt}
    st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances",
                   {"formUuid": FORM_F3, "appType": APP, "systemToken": SYSTEM_TOKEN,
                    "userId": USER_ID, "formDataJson": json.dumps(fd, ensure_ascii=False)})
    if st == 200:
        return resp.get("result") or resp.get("formInstanceId")
    return None

# ===== 1. 测试 2 条 =====
test_map = {}
for code in TEST_CODES:
    amt = next(a for c, a in rows if c == code)
    iid = submit(code, amt)
    if not iid:
        print(f"[FAIL 测试] {code}"); sys.exit(1)
    test_map[code] = iid
    print(f"[OK 测试] {code} -> {iid}")

# 回读验证测试条（search 精确）
for code, iid in test_map.items():
    st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                   {"formUuid": FORM_F3, "appType": APP, "systemToken": SYSTEM_TOKEN,
                    "userId": USER_ID, "currentPage": 1, "pageSize": 10,
                    "searchFieldJson": json.dumps({"selectField_msoc7jhm": code}, ensure_ascii=False)})
    for it in resp.get("data", []):
        fd = it.get("formData") or {}
        print(f"[回读] {code}: 关联项目={fd.get('selectField_msoc7jhm')!r} "
              f"月份={fd.get('dateField_msqx68r8')!r} 金额={fd.get('numberField_msr3oivp')!r}")

# ===== 2. 批量提交 =====
ok, fail = [], []
for code, amt in rows:
    if code in test_map:
        ok.append((code, test_map[code]))
        continue
    iid = submit(code, amt)
    if iid:
        ok.append((code, iid))
    else:
        fail.append(code)
        print(f"  [FAIL] {code}")
    time.sleep(0.25)
print(f"\n完成: 成功 {len(ok)}/{len(rows)}, 失败 {len(fail)} {fail}")

# ===== 3. 保存报告 =====
json.dump({"form": FORM_F3, "rows": [{"code": c, "instId": i} for c, i in ok],
           "failed": fail, "test": test_map},
          open(r"D:\project-PM\_work\f3_report.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("f3_report.json 已保存")
