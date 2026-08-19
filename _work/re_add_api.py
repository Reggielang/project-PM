# -*- coding: utf-8 -*-
"""把之前删除的 48 条原料药产品重新提交到 F1，项目类型=API（用户已在单选字段 radioField_mss9ega9 新增 API 选项）
流程：1) 测试 1 条验证 API 选项被接受 → 2) 批量提交 → 3) 回读验证 → 4) 更新 submit_report.json"""
import json, os, sys, time, urllib.request, urllib.error, openpyxl
from datetime import datetime

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
TOKEN_FILE = r"D:\project-PM\_work\token.json"
token = json.load(open(TOKEN_FILE, encoding="utf-8"))["token"]

API_CODES = """AC051-A AM059-A AV319-A AZ004-A BO008-A BU094-A CA026-A CA060-A CA214-A CL167-A
CY018-A CY062-A DE097-A ER175-A ET142-A FC181-A FD242-A FL058-A GO086-1-F-1 GO086-1-F-2
GO086-A GO086-F HY-2003-A IF145-A IN323-A IR012-A IX239-A LA114-A LA231-A LO141-A ME093-A
ME187-A ME220-A MI067-A MO156-A MT002-A NI225-A NU243-A OL293-A OR200-A PA280-A RO170-A
SO053-A SU083-A SZ273-A TH075-A TR285-A ZO014-A""".split()

COL_MAP = {
    1: "textfield_zKZ8Xu3y", 2: "textfield_82iteo3G", 3: "textField_msskv4aq",
    4: "dateField_mssrfx7c", 5: "selectField_mssa90q3", 7: "selectField_mssc233l",
    9: "textField_mss9ega8", 10: "textField_mss9egab", 11: "textField_mss9egac",
    12: "textField_mss9egad", 13: "textField_mss9egae", 14: "textField_mss9egaf",
    15: "textField_mss9egag", 16: "textareaField_mss9egah", 17: "textareaField_mss9egai",
    18: "textareaField_mss9egaj", 19: "textareaField_mss9egak",
    22: "dateField_mss9egap", 23: "dateField_mss9egaq", 24: "dateField_mss9egar",
    25: "dateField_mss9egas", 26: "dateField_mss9egat", 27: "dateField_mss9egau",
    28: "dateField_mss9egav", 29: "numberField_mss9egb1", 30: "numberField_mss9egaw",
    31: "numberField_mss9egax", 32: "numberField_mss9egay", 33: "numberField_mss9egaz",
    34: "numberField_mss9egb0",
}
DATE_FIELDS = {"dateField_mssrfx7c", "dateField_mss9egap", "dateField_mss9egaq",
               "dateField_mss9egar", "dateField_mss9egas", "dateField_mss9egat",
               "dateField_mss9egau", "dateField_mss9egav"}
NUM_FIELDS = {"numberField_mss9egb1", "numberField_mss9egaw", "numberField_mss9egax",
              "numberField_mss9egay", "numberField_mss9egaz", "numberField_mss9egb0"}
SKIP_COLS = {8, 20, 21}  # 负责人/科室/团队成员无映射；本次只补 6项目类型=API

def to_ts(text):
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return int(datetime.strptime(str(text).strip(), fmt).timestamp() * 1000)
        except ValueError:
            continue
    return None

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

# 从补充文件读 48 条原料药行数据（140 行版：第1列=项目代码）
wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]
code2row = {}
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 1).value
    if v:
        code2row[str(v).strip()] = r
missing = [c for c in API_CODES if c not in code2row]
if missing:
    print(f"!! 补充文件中找不到的原料药代码: {missing}")
    sys.exit(1)

def row_to_fd(r):
    fd = {"radioField_mss9ega9": "API"}  # 项目类型=API（原料药）
    for col, fid in COL_MAP.items():
        v = ws.cell(r, col).value
        if v is None or (isinstance(v, str) and v.strip() == ""):
            continue
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        if fid in DATE_FIELDS:
            ts = to_ts(v)
            if ts is None:
                continue
            v = ts
        elif fid in NUM_FIELDS:
            try:
                v = float(str(v).replace(",", ""))
                v = int(v) if v.is_integer() else v
            except ValueError:
                continue
        elif isinstance(v, (int, float)):
            v = str(v)
        fd[fid] = v
    return fd

def submit(fd, verbose=False):
    st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances",
                   {"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                    "userId": USER_ID, "formDataJson": json.dumps(fd, ensure_ascii=False)})
    if st == 200:
        return resp.get("result") or resp.get("formInstanceId")
    if verbose:
        print(f"  [HTTP {st}] {resp}")
    return None

# ===== 0. 搜索 F1 现有实例，48 条中已有的跳过（防重复） =====
def search_all():
    inst = {}
    page, size = 1, 100
    while True:
        st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                       {"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                        "userId": USER_ID, "currentPage": page, "pageSize": size})
        if st != 200:
            print(f"搜索失败: {resp}"); break
        data = resp.get("data", [])
        for it in data:
            fd = json.loads(it.get("formDataJson") or "{}")
            code = fd.get("textfield_zKZ8Xu3y")
            if code:
                inst[str(code).strip()] = it.get("formInstanceId")
        if len(data) < size or resp.get("totalCount", 0) <= page * size:
            break
        page += 1
    return inst

existing = search_all()
print(f"F1 现有实例: {len(existing)} 条")

# ===== 1. 测试：若 SO053-A 已存在（上一步已提交）则回读验证 API 选项 =====
test_code = "SO053-A"
iid = existing.get(test_code)
if iid:
    print(f"{test_code} 已存在 -> {iid}，回读验证项目类型")
    st, resp = api("GET", f"https://api.dingtalk.com/v1.0/yida/forms/instances/{iid}?appType={APP}&formUuid={FORM}&systemToken={SYSTEM_TOKEN}&userId={USER_ID}")
    back = json.loads(resp["data"]["formDataJson"])
    print(f"[验证] 项目类型={back.get('radioField_mss9ega9')!r}")
    if back.get("radioField_mss9ega9") != "API":
        # 更新为 API
        st, resp = api("PUT", "https://api.dingtalk.com/v1.0/yida/forms/instances",
                       {"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                        "userId": USER_ID, "formInstanceId": iid,
                        "updateFormDataJson": json.dumps({"radioField_mss9ega9": "API"}, ensure_ascii=False)})
        print(f"[更新为API] [{st}] {resp}")
else:
    fd = row_to_fd(code2row[test_code])
    print(f"测试提交 {test_code}")
    iid = submit(fd, verbose=True)
    if not iid:
        print("测试失败，中止批量"); sys.exit(1)
    print(f"[OK] {test_code} -> {iid}")

# ===== 2. 批量提交缺失的 =====
ok, fail = [(c, existing[c]) for c in API_CODES if c in existing], []
to_submit = [c for c in API_CODES if c not in existing]
print(f"\n已存在 {len(ok)} 条（跳过），需提交 {len(to_submit)} 条")
for code in to_submit:
    fd = row_to_fd(code2row[code])
    iid2 = submit(fd)
    if iid2:
        ok.append((code, iid2))
        print(f"  [OK] {code} -> {iid2}")
    else:
        fail.append(code)
        print(f"  [FAIL] {code}")
    time.sleep(0.3)
print(f"\n完成: 成功 {len(ok)}/48, 失败 {len(fail)} {fail}")

# ===== 3. 更新报告 =====
if not fail:
    report = json.load(open(r"D:\project-PM\_work\submit_report.json", encoding="utf-8"))
    for code, iid2 in ok:
        if not any(o["code"] == code for o in report["ok"]):
            report["ok"].append({"code": code, "instId": iid2})
    json.dump(report, open(r"D:\project-PM\_work\submit_report.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("submit_report.json 已更新")
