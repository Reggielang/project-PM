# -*- coding: utf-8 -*-
"""F4 制剂管线维护表单提交：3 个版本 97 条（已获批50+待已申报22+研发25）
跳过 7 条存量（管线类型+代码已存在），负责人/科室留空（无 userId/部门ID），
表格字段(研发投入明细)单独处理。流程: 测试1条 → 批量 → 回读抽查 → 报告"""
import json, sys, time, urllib.request, urllib.error, openpyxl
from datetime import datetime

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F4 = "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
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

# ===== 字段映射 =====
# 已获批版: 列->fieldId
MAP_APPROVED = {
    1: "selectField_mss9z58f", 2: "selectField_mssaohkf", 3: "selectField_msr8w7la",
    4: "textareaField_msr6yi0e", 5: "textareaField_msr8w7m4", 6: "textareaField_mssdigat",
    7: "selectField_mssdigav", 8: "selectField_mssdigaw", 9: "selectField_mssdigax",
    10: "textareaField_mssibj5h",
}
# 待已申报版
MAP_SUBMITTED = {
    1: "selectField_mss9z58f", 2: "selectField_mssaohkf", 3: "selectField_msskylcp",
    4: "textfield_bVDIATpL", 5: "datefield_cxir3Z4i", 6: "selectField_msr8w7la",
    7: "numberfield_lLfzMzy3", 8: "numberfield_8oiDy8Xq", 9: "textfield_azKnZuIq",
    11: "textareaField_msr6yi0e", 12: "textareaField_msr8w7lc", 13: "textareaField_msr8w7ld",
    14: "numberField_msr8w7lg", 15: "numberField_msr8w7lm", 16: "numberField_msr8w7ln",
    17: "numberField_msr8w7lo", 18: "numberField_msr8w7lp", 19: "numberField_msr8w7lr",
    20: "numberField_msr8w7lt", 21: "radioField_msr8w7lu", 22: "textareaField_msr8w7lw",
    23: "textareaField_msr8w7lx", 24: "textareaField_msr8w7ly", 25: "numberField_msr8w7lz",
    26: "numberField_msr8w7m0", 27: "textareaField_msr8w7m4", 28: "textareaField_msr8w7m7",
    29: "textareaField_msr8w7m8", 30: "radioField_msr8w7ma", 31: "textareaField_msr8w7mb",
    32: "textareaField_msr8w7mc", 33: "textareaField_msr8w7md", 34: "textareaField_msr8w7me",
    35: "textareaField_msr8w7mk", 38: "textareaField_msr8w7mp", 39: "textField_msr8w7mt",
    40: "textField_msr8w7mv", 44: "textareaField_mssdigat", 45: "textareaField_mssibj5i",
    46: "TEXT_note", 47: "numberField_mssjr33k",
    48: "textareaField_msshtrc4", 49: "textareaField_msshtrc3", 50: "textField_msshxm87",
    51: "textareaField_msshxm86", 52: "textareaField_msshxm82", 53: "textareaField_msshxm83",
    54: "textareaField_msshxm84", 55: "selectField_mssdigav", 56: "selectField_mssdigaw",
    57: "selectField_mssdigax", 58: "textareaField_msseizq4", 59: "textareaField_msseizq5",
    60: "textareaField_msseizq6", 61: "numberField_msskdwub", 62: "textareaField_mssrtm2c",
    63: "textareaField_mssrtm2d", 64: "textareaField_mssrq4ex",
}
# 研发阶段版
MAP_RD = {
    1: "selectField_mss9z58f", 2: "selectField_mssaohkf", 3: "selectField_msskylcp",
    4: "textfield_bVDIATpL", 5: "datefield_cxir3Z4i", 6: "selectField_msr8w7la",
    8: "textareaField_msr6yi0e", 9: "textareaField_msr8w7lc", 10: "numberField_msr8w7lg",
    11: "numberField_msr8w7lm", 12: "numberField_msr8w7ln", 13: "numberField_msr8w7lo",
    14: "numberField_msr8w7lp", 15: "numberField_msr8w7lr", 16: "numberField_msr8w7lt",
    17: "radioField_msr8w7lu", 18: "textareaField_msr8w7lw", 19: "textareaField_msr8w7lx",
    20: "textareaField_msr8w7ly", 21: "numberField_msr8w7lz", 22: "numberField_msr8w7m0",
    23: "textareaField_msr8w7m4", 24: "textareaField_msr8w7m7", 25: "textareaField_msr8w7m8",
    26: "radioField_msr8w7ma", 27: "textareaField_msr8w7mb", 28: "textareaField_msr8w7mc",
    29: "textareaField_msr8w7md", 30: "textareaField_msr8w7me", 31: "textareaField_msr8w7mk",
    34: "textareaField_msr8w7mp", 38: "textareaField_mssdigat", 39: "TEXT_note",
    40: "numberField_mssjr33k", 41: "textareaField_msshtrc4", 42: "textareaField_msshtrc3",
    43: "textField_msshxm87", 44: "textareaField_msshxm86", 45: "textareaField_msshxm82",
    46: "textareaField_msshxm83", 47: "textareaField_msshxm84", 48: "selectField_mssdigav",
    49: "selectField_mssdigaw", 50: "selectField_mssdigax", 51: "numberField_msskdwuc",
}
PIPE_TYPE = {"已获批": "已获批", "待已申报": "（待）已申报", "研发阶段": "研发阶段"}
DATE_FIELDS = {"datefield_cxir3Z4i"}
NUM_FIELDS = {"numberfield_lLfzMzy3", "numberfield_8oiDy8Xq", "numberField_msr8w7lg",
              "numberField_msr8w7lm", "numberField_msr8w7ln", "numberField_msr8w7lo",
              "numberField_msr8w7lp", "numberField_msr8w7lr", "numberField_msr8w7lt",
              "numberField_msr8w7lz", "numberField_msr8w7m0", "numberField_msskdwub",
              "numberField_msskdwuc", "numberField_mssjr33k"}

def to_ts(text):
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return int(datetime.strptime(str(text).strip(), fmt).timestamp() * 1000)
        except ValueError:
            continue
    return None

def row_to_fd(ws, r, cmap, pipe):
    fd = {"radioField_msr3ti4m": pipe}
    note = None
    for col, fid in cmap.items():
        v = ws.cell(r, col).value
        if v is None:
            continue
        if isinstance(v, str):
            v = v.strip()
            if v == "":
                continue
        if fid == "TEXT_note":
            note = v
            continue
        if fid in DATE_FIELDS:
            ts = to_ts(v)
            if ts is None:
                print(f"  !! 日期无法解析 {code}: {v!r}")
                continue
            v = ts
        elif fid in NUM_FIELDS:
            try:
                v = float(str(v).replace(",", ""))
                v = int(v) if v.is_integer() else v
            except ValueError:
                print(f"  !! 数字无法解析: {v!r}")
                continue
        fd[fid] = v
    if note is not None:
        fd["tableField_mssjr33j"] = [{"numberField_mssjr33k": fd.pop("numberField_mssjr33k", 0),
                                      "textField_mssjr33l": str(note)}]
    return fd

# ===== 读取 3 个版本 =====
VERS = [
    ("已获批", r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_已获批_补充_20260817.xlsx", MAP_APPROVED),
    ("待已申报", r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_待已申报_补充_20260817.xlsx", MAP_SUBMITTED),
    ("研发阶段", r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_研发阶段_补充_20260817.xlsx", MAP_RD),
]
EXISTING = {("已获批", "AZ004"), ("已获批", "PE003"), ("已获批", "DO011"),
            ("待已申报", "HY-2003-X1"), ("待已申报", "NU243"), ("待已申报", "LA114"),
            ("研发阶段", "GO086（中美英加）")}

all_rows = []  # (pipe, code, r, ws, cmap)
for pipe, path, cmap in VERS:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    for r in range(2, ws.max_row + 1):
        code = ws.cell(r, 1).value
        if code is None or str(code).strip() == "":
            continue
        code = str(code).strip()
        all_rows.append((pipe, code, r, ws, cmap))
print(f"总行: {len(all_rows)}, 其中存量跳过: {sum(1 for p, c, *_ in all_rows if (p, c) in EXISTING)}")

def submit(fd):
    st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances",
                   {"formUuid": FORM_F4, "appType": APP, "systemToken": T,
                    "userId": U, "formDataJson": json.dumps(fd, ensure_ascii=False)})
    if st == 200:
        return resp.get("result") or resp.get("formInstanceId")
    return None

# ===== 1. 测试 1 条（找一条非存量的） =====
test_row = next((x for x in all_rows if (x[0], x[1]) not in EXISTING), None)
pipe, code, r, ws, cmap = test_row
fd = row_to_fd(ws, r, cmap, PIPE_TYPE[pipe])
print(f"测试: {pipe} {code}")
print(f"  formData: {json.dumps(fd, ensure_ascii=False)[:400]}")
iid = submit(fd)
if not iid:
    print("测试失败，中止"); sys.exit(1)
print(f"[OK 测试] -> {iid}")

# ===== 2. 批量 =====
ok, skip, fail = [], [], []
for pipe, code, r, ws, cmap in all_rows:
    if (pipe, code) in EXISTING:
        skip.append((pipe, code))
        continue
    if (pipe, code) == (test_row[0], test_row[1]):
        ok.append((pipe, code, iid))
        continue
    fd = row_to_fd(ws, r, cmap, PIPE_TYPE[pipe])
    iid2 = submit(fd)
    if iid2:
        ok.append((pipe, code, iid2))
    else:
        fail.append((pipe, code))
        print(f"  [FAIL] {pipe} {code}")
    time.sleep(0.25)
print(f"\n完成: 提交成功 {len(ok)}, 存量跳过 {len(skip)}, 失败 {len(fail)} {fail}")

# ===== 3. 报告 =====
json.dump({"form": FORM_F4, "submitted": [{"pipe": p, "code": c, "instId": i} for p, c, i in ok],
           "skipped_existing": [f"{p}:{c}" for p, c in skip], "failed": fail},
          open(r"D:\project-PM\_work\f4_report.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("f4_report.json 已保存")
