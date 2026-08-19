# -*- coding: utf-8 -*-
"""补提交：已获批版 OX013 新增规格行（行23，200mg/40ml，测试判断误跳过）"""
import json, urllib.request, urllib.error, openpyxl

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

MAP_APPROVED = {
    1: "selectField_mss9z58f", 2: "selectField_mssaohkf", 3: "selectField_msr8w7la",
    4: "textareaField_msr6yi0e", 5: "textareaField_msr8w7m4", 6: "textareaField_mssdigat",
    7: "selectField_mssdigav", 8: "selectField_mssdigaw", 9: "selectField_mssdigax",
    10: "textareaField_mssibj5h",
}

wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F4-制剂管线维护表单_已获批_补充_20260817.xlsx", data_only=True)
ws = wb[wb.sheetnames[0]]
r = 23
fd = {"radioField_msr3ti4m": "已获批"}
for col, fid in MAP_APPROVED.items():
    v = ws.cell(r, col).value
    if v is None:
        continue
    if isinstance(v, str):
        v = v.strip()
        if v == "":
            continue
    fd[fid] = v
print(f"补提交 OX013 行23: {json.dumps(fd, ensure_ascii=False)[:300]}")

st, resp = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances",
               {"formUuid": FORM_F4, "appType": APP, "systemToken": T,
                "userId": U, "formDataJson": json.dumps(fd, ensure_ascii=False)})
print(f"[{'OK' if st==200 else 'FAIL'}] {resp}")

if st == 200:
    iid = resp.get("result") or resp.get("formInstanceId")
    rep = json.load(open(r"D:\project-PM\_work\f4_report.json", encoding="utf-8"))
    rep["submitted"].append({"pipe": "已获批", "code": "OX013", "instId": iid, "note": "新增规格200mg/40ml行"})
    json.dump(rep, open(r"D:\project-PM\_work\f4_report.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("f4_report.json 已更新")
