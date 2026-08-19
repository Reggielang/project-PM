# -*- coding: utf-8 -*-
"""F5 原料药管线维护表单提交：已获批 26 + 待已申报 16 + 研发阶段 8 = 50 条，跳过存量 10 条，净提交 40 条"""
import json, time, urllib.request, urllib.error, openpyxl

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F5 = "FORM-AD41BE80270147A5AA41CE9C03D57AC55C3J"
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
        return e.code, e.read().decode()[:300]

# 存量实例（2026-08-14 录入），键 (管线类型, 代码) -> instId
EXISTING = {
    ("已获批", "AZ004-A"): "FINST-XE7668C1G2C8C4AMNUZFI5SW7HA72B12BNSSM57",
    ("已获批", "FL058-A"): "FINST-LL766JC1N1B8RFMBNWZ9ABGZ30FB3UYQBNSSMTW1",
    ("已获批", "SO053-A"): "FINST-7WG66R71A2B8I910LWLLQD3R6R542JXJCNSSMRJ9",
    ("（待）已申报", "GO086-F"): "FINST-5WG66LB10RA82JRUFXFJC6HDR5013DYLFNSSMKZB",
    ("（待）已申报", "GO086-1-F-1"): "FINST-E5B661B186A8TR7MHOHWZBHGAWPA2XVCONSSMKCD",
    ("（待）已申报", "GO086-1-F-2"): "FINST-K4I66891FFB8VZIMLW87HA8C56ST3FX9UNSSMCI4",
    ("（待）已申报", "IF145-A"): "FINST-3D666C81KUA8N8XILW8B68FFY8CX2ASFWNSSMVG7",
    ("研发阶段", "AV319-A"): "FINST-XE7668C1PUB8DDZWM5B604QA41TT3G48ZNSSM0C2",
    ("研发阶段", "FD242-A"): "FINST-8NE66171X2B884VJJN3PYB8JEVFE2MCW2OSSMQVD",
    ("研发阶段", "OL293-A"): "FINST-2MA66M81R0C8XDZJNZOGA6U7LY7N2UGE7OSSMXQ",
}

# 每版本：文件路径、管线值、数据行数、(列号, fieldId, 类型) 映射
VERS = [
    ("已获批", r"D:\project-PM\assets\补充文件\F5-原料药管线维护表单_已获批_补充_20260817.xlsx", 26, {
        2: ("numberField_msslzy5j", "已获批-排序"),
        3: ("textField_mssm92ry", "产品代码"),
        4: ("textField_mssm92rz", "产品名称"),
        5: ("textField_mssmb1vt", "原料药研发阶段"),
        6: ("textareaField_mssmxyuc", "外购API质量"),
        7: ("textareaField_mssmxyud", "厂家资料及配合度"),
        8: ("textfield_yNvlCicf", "API厂家情况"),
        9: ("textareaField_msr4ctqj", "已获批-备注"),
    }),
    ("（待）已申报", r"D:\project-PM\assets\补充文件\F5-原料药管线维护表单_待已申报_补充_20260817.xlsx", 16, {
        1: ("numberField_msslzy5k", "（待）已申报-排序"),
        3: ("textField_mssm92ry", "产品代码"),
        4: ("textField_mssm92rz", "产品名称"),
        5: ("selectField_mssc4xk1", "制剂项目阶段"),
        6: ("numberfield_KPIkAH9M", "制剂研发顺序"),
        7: ("textField_mssmb1vs", "原料药项目阶段"),
        8: ("textField_mssmb1vt", "原料药研发阶段"),
        11: ("textareaField_mssoalx5", "项目关键里程碑"),
        12: ("textareaField_msr4ctqd", "中国注册"),
        13: ("textareaField_msr4ctqe", "美国注册"),
        14: ("textareaField_msr4ctqf", "欧洲注册"),
        15: ("textareaField_mssmxyuc", "外购API质量"),
        16: ("textareaField_mssmxyud", "厂家资料及配合度"),
        17: ("textfield_yNvlCicf", "API厂家情况"),
        18: ("textareaField_msr4ctqg", "状态（一所补充）"),
        19: ("textareaField_msrc08zr", "PV情况"),
        20: ("textareaField_msr4ctqh", "技术难度"),
        21: ("textareaField_mswk7srm", "（待）已申报-备注"),
    }),
    ("研发阶段", r"D:\project-PM\assets\补充文件\F5-原料药管线维护表单_研发阶段_补充_20260817.xlsx", 8, {
        1: ("numberField_msslzy5l", "研发阶段-排序"),
        3: ("textField_mssm92ry", "产品代码"),
        4: ("textField_mssm92rz", "产品名称"),
        5: ("selectField_mssc4xk1", "制剂项目阶段"),
        6: ("numberfield_KPIkAH9M", "制剂研发顺序"),
        7: ("textField_mssmb1vs", "原料药项目阶段"),
        10: ("textareaField_mssoalx5", "项目关键里程碑"),
        11: ("textField_mssmb1vt", "原料药研发阶段"),
        12: ("textareaField_mssmxyuc", "外购API质量"),
        13: ("textareaField_mssmxyud", "厂家资料及配合度"),
        14: ("textfield_yNvlCicf", "API厂家情况"),
        15: ("textareaField_msr4ctqg", "状态（一所补充）"),
        16: ("textareaField_msrc08zr", "PV情况"),
        17: ("textareaField_msr4ctqh", "技术难度"),
    }),
]

def to_num(v):
    """数字列取值：数字/数字字符串 -> int 或 float，文本 -> None"""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    s = str(v).strip().replace(",", "")
    if s == "":
        return None
    try:
        f = float(s)
        return int(f) if f == int(f) else f
    except ValueError:
        return None

def build_fd(pipe, ws, r, mapping):
    fd = {"radiofield_3g6AoEoH": pipe}
    for col, (fid, cname) in mapping.items():
        v = ws.cell(r, col).value
        if v is None or (isinstance(v, str) and v.strip() == ""):
            continue
        if isinstance(v, str):
            v = v.strip()
            if v == "":
                continue
        if fid.startswith("number"):
            nv = to_num(v)
            if nv is None:
                print(f"  [跳过-非数字] {cname} 列{col}: {str(v)[:40]!r}")
                continue
            v = nv
        fd[fid] = v
    return fd

def submit(pipe, code, fd):
    st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances",
                   {"formUuid": FORM_F5, "appType": APP, "systemToken": T,
                    "userId": U, "formDataJson": json.dumps(fd, ensure_ascii=False)})
    return st, resp

import sys
MODE = sys.argv[1] if len(sys.argv) > 1 else "test"
TEST = ("已获批", "MT002-A")  # 测试行：已获批 MT002-A + 待已申报首行

# 主流程
print("=== 测试提交 2 条 ===")
rows_plan = []
for pipe, path, nrows, mapping in VERS:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    for r in range(2, nrows + 2):
        code = str(ws.cell(r, 3).value).strip()
        if (pipe, code) in EXISTING:
            continue
        rows_plan.append((pipe, code, r, path, mapping, ws))

tests = [t for t in rows_plan if t[0] == TEST[0] and t[1] == TEST[1]]
tests += [t for t in rows_plan if t[0] == "（待）已申报"][:1]
for pipe, code, r, path, mapping, ws in tests:
    fd = build_fd(pipe, ws, r, mapping)
    st, resp = submit(pipe, code, fd)
    print(f"[{'OK' if st==200 else 'FAIL'}] {pipe} {code}: {resp}")
    time.sleep(0.3)

if MODE != "all":
    print(f"\n[test 模式] 计划提交 {len(rows_plan)} 条（跳过存量 10 条）。确认后运行: python submit_f5.py all")
    raise SystemExit

print(f"\n=== 全量提交 {len(rows_plan)} 条（跳过存量 10 条）===")

rep = {"form": FORM_F5, "existing": len(EXISTING), "submitted": [], "skipped_nonnum": []}
for pipe, code, r, path, mapping, ws in rows_plan:
    fd = build_fd(pipe, ws, r, mapping)
    st, resp = submit(pipe, code, fd)
    if st == 200:
        iid = resp.get("result") or resp.get("formInstanceId")
        rep["submitted"].append({"pipe": pipe, "code": code, "instId": iid})
        print(f"[OK] {pipe} {code} -> {iid}")
    else:
        rep["submitted"].append({"pipe": pipe, "code": code, "instId": None, "error": resp})
        print(f"[FAIL] {pipe} {code}: {resp}")
    time.sleep(0.3)

json.dump(rep, open(r"D:\project-PM\_work\f5_report.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print(f"\n完成：成功 {sum(1 for s in rep['submitted'] if s.get('instId'))}/{len(rows_plan)}，报告 f5_report.json")
