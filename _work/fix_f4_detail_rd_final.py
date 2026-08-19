# -*- coding: utf-8 -*-
"""两步法修复 GO086-1（中英加）：先 PUT 单行清掉脏行，再 PUT 双行重建
（已验证 SE322 同法成功：PUT 按整表替换行数，同索引未提供字段保留旧值，
 先缩行可让说明行以"新行"身份创建，无数值键 -> 空）"""
import json, time, urllib.request, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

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
        return e.code, e.read().decode()[:300]

def call(page, size=100):
    body = json.dumps({"formUuid": FORM_F4, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

def find_rows(code_prefix):
    page = 1
    while True:
        obj = call(page)
        for it in obj.get("data", []):
            fd = it.get("formData") or {}
            if str(fd.get("radioField_msr3ti4m") or "") != "研发阶段":
                continue
            code = str(fd.get("selectField_mss9z58f") or "").strip()
            if code.startswith(code_prefix):
                return it.get("formInstanceId"), (fd.get("tableField_mssjr33j") or [])
        if len(obj.get("data", [])) < 100:
            break
        page += 1

def put(iid, rows):
    body = {"formUuid": FORM_F4, "appType": APP, "systemToken": T,
            "userId": U, "formInstanceId": iid,
            "updateFormDataJson": json.dumps({"tableField_mssjr33j": rows})}
    return api("PUT", "https://api.dingtalk.com/v1.0/yida/forms/instances", body)

def check(code_prefix, exp_first):
    """回读并判断是否修复成功：首行有数值，次行为空"""
    _, rows = find_rows(code_prefix)
    vals = [r.get("numberField_mssjr33k") for r in rows]
    ok = len(rows) == 2 and vals[0] == exp_first and not vals[1]
    print(f"[{'OK' if ok else 'MISMATCH'}] {code_prefix}: "
          f"{[(r.get('textField_mssjr33l'), r.get('numberField_mssjr33k'), r.get('numberField_mssjr33k_value')) for r in rows]}")
    return ok

for prefix, num in (("GO086-1", 15658.82),):
    iid, rows = find_rows(prefix)
    print(f"{prefix}: {iid} 当前 {len(rows)} 行")
    val_row = {"textField_mssjr33l": "研发总投入", "numberField_mssjr33k": num}
    note_row = {"textField_mssjr33l": "10.8mg"}
    st, resp = put(iid, [val_row])
    print(f"第1步 单行: {st}")
    time.sleep(0.5)
    st, resp = put(iid, [val_row, note_row])
    print(f"第2步 双行: {st}")
    time.sleep(0.5)
    check(prefix, num)

# 最后全量确认两条
print("\n=== 最终确认 ===")
for prefix, num in (("SE322", 1072.38), ("GO086-1", 15658.82)):
    check(prefix, num)
