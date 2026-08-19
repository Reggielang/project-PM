# -*- coding: utf-8 -*-
"""定点修复 SE322 / GO086-1（中英加）：无数值说明行移到数值行之后
根因：Yida 表格组件中无数值行排在数值行之前时，回读会继承后行数值
（CA288 说明行在最后则正常）。修复 = 行序重排 + 说明行不带 numberField 键。"""
import json, time, urllib.request, urllib.error, sys, io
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

def get_table():
    """返回 {code: (instId, rows)}，仅研发阶段"""
    out = {}
    page = 1
    while True:
        obj = call(page)
        for it in obj.get("data", []):
            fd = it.get("formData") or {}
            if str(fd.get("radioField_msr3ti4m") or "") != "研发阶段":
                continue
            code = str(fd.get("selectField_mss9z58f") or "").strip()
            out[code] = (it.get("formInstanceId"), fd.get("tableField_mssjr33j") or [])
        if len(obj.get("data", [])) < 100:
            break
        page += 1
    return out

# 期望修复：数值行在前（带 numberField），说明行在最后
# 关键：说明行必须显式带 numberField_mssjr33k_value:""（Yida 表格 PUT 按行合并，缺字段保留旧值）
FIXES = [
    ("SE322", [
        {"textField_mssjr33l": "制剂研发投入", "numberField_mssjr33k": 1072.38},
        {"textField_mssjr33l": "其中原料药外购", "numberField_mssjr33k_value": ""},
    ]),
    ("GO086-1", [
        {"textField_mssjr33l": "研发总投入", "numberField_mssjr33k": 15658.82},
        {"textField_mssjr33l": "10.8mg", "numberField_mssjr33k_value": ""},
    ]),
]

table = get_table()
for code, expect_rows in FIXES:
    hits = [c for c in table if c.startswith(code)]
    if not hits:
        print(f"[{code}] 未找到实例，跳过")
        continue
    iid, rows = table[hits[0]]
    print(f"\n[{hits[0]}] {iid} 当前 {len(rows)} 行:")
    for r in rows:
        print(f"  {r.get('textField_mssjr33l')!r} | number={r.get('numberField_mssjr33k')!r}")
    # 校验：当前文本集合与期望一致（防止文本与我预期不符而覆盖）
    cur_texts = {r.get("textField_mssjr33l") for r in rows}
    exp_texts = {r["textField_mssjr33l"] for r in expect_rows}
    if cur_texts != exp_texts:
        print(f"  [SKIP] 文本与期望不一致: 当前{cur_texts} vs 期望{exp_texts}")
        continue
    body = {"formUuid": FORM_F4, "appType": APP, "systemToken": T,
            "userId": U, "formInstanceId": iid,
            "updateFormDataJson": json.dumps({"tableField_mssjr33j": expect_rows})}
    st, resp = api("PUT", "https://api.dingtalk.com/v1.0/yida/forms/instances", body)
    print(f"  PUT: {st} {resp}")
    time.sleep(0.3)

# 回读验证
print("\n=== 回读验证 ===")
table = get_table()
for code, expect_rows in FIXES:
    hits = [c for c in table if c.startswith(code)]
    if not hits:
        continue
    _, rows = table[hits[0]]
    vals = [r.get("numberField_mssjr33k") for r in rows]
    texts = [r.get("textField_mssjr33l") for r in rows]
    # 期望：数值行在前有值，说明行在后无值
    exp = [r.get("numberField_mssjr33k") for r in expect_rows]
    exp = [e for e in exp if e is not None]
    ok = (len(rows) == len(expect_rows)
          and vals[:len(exp)] == exp
          and all(not v for v in vals[len(exp):]))
    print(f"[{'OK' if ok else 'MISMATCH'}] {hits[0]}: {list(zip(texts, vals))}")
