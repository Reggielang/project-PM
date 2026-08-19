# -*- coding: utf-8 -*-
"""F3 补充提交：1) 删除"合计"行记录(用户指令) 2) 补 168 条 2025-12 记录(2026年之前投入有值的)"""
import json, time, urllib.request, urllib.error, openpyxl
from datetime import datetime

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F3 = "FORM-855D895EB08F426AA57736A0C3FD3B77Z1KB"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def api(method, url, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]

# ===== 1. 删除"合计"记录 =====
st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances/search",
               {"formUuid": FORM_F3, "appType": APP, "systemToken": SYSTEM_TOKEN,
                "userId": USER_ID, "currentPage": 1, "pageSize": 20,
                "searchFieldJson": json.dumps({"selectField_msoc7jhm": "合计"}, ensure_ascii=False)})
del_ids = [it.get("formInstanceId") for it in resp.get("data", [])]
print(f"搜索'合计': {len(del_ids)} 条 {del_ids}")
for iid in del_ids:
    st, r = api("DELETE", "https://api.dingtalk.com/v1.0/yida/forms/instances",
                {"formUuid": FORM_F3, "appType": APP, "systemToken": SYSTEM_TOKEN,
                 "userId": USER_ID, "formInstanceId": iid})
    print(f"  [{'OK' if st==200 else 'FAIL'}] 删除 {iid}: {r}")

# ===== 2. 读取源数据，收集 2026年之前投入有值的行（跳过合计与空值） =====
wb = openpyxl.load_workbook(r"D:\project-PM\assets\项目2026年实际支出及项目累计至20260631实际支出数据.xlsx", data_only=True)
ws = wb["项目支出情况"]
pre_rows = []  # (code, pre2026)
skipped = []
for r in range(2, ws.max_row + 1):
    code = ws.cell(r, 1).value
    pre = ws.cell(r, 2).value
    if code is None or str(code).strip() == "":
        continue
    code = str(code).strip()
    if code == "合计":
        continue
    if pre is None or (isinstance(pre, str) and pre.strip() in ("N/A", "NA", "/", "-", "")):
        skipped.append(code)
        continue
    pre_rows.append((code, float(str(pre).replace(",", ""))))
print(f"\n待提交 2025-12: {len(pre_rows)} 条；跳过(2026年之前投入为空): {len(skipped)} 条")

month_ts = int(datetime(2025, 12, 1).timestamp() * 1000)

def submit(code, amt):
    fd = {"selectField_msoc7jhm": code, "dateField_msqx68r8": month_ts,
          "numberField_msr3oivp": amt}
    st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances",
                   {"formUuid": FORM_F3, "appType": APP, "systemToken": SYSTEM_TOKEN,
                    "userId": USER_ID, "formDataJson": json.dumps(fd, ensure_ascii=False)})
    if st == 200:
        return resp.get("result") or resp.get("formInstanceId")
    return None

# ===== 3. 批量提交 =====
ok, fail = [], []
for code, amt in pre_rows:
    iid = submit(code, amt)
    if iid:
        ok.append((code, iid))
    else:
        fail.append(code)
        print(f"  [FAIL] {code}")
    time.sleep(0.25)
print(f"\n完成: 成功 {len(ok)}/{len(pre_rows)}, 失败 {len(fail)} {fail}")

# 合并进 f3_report
rep = json.load(open(r"D:\project-PM\_work\f3_report.json", encoding="utf-8"))
rep["pre2026"] = [{"code": c, "instId": i} for c, i in ok]
rep["skipped_no_pre2026"] = skipped
json.dump(rep, open(r"D:\project-PM\_work\f3_report.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("f3_report.json 已更新")
