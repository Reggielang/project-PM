# -*- coding: utf-8 -*-
"""Excel「预计总投资规模」→ F1「立项总预算」回填（仅精确匹配）
流程: 读Excel -> 重拉F1最新 -> 执行清单 -> 试跑1条+回读 -> 批量PUT -> 全量回读验证
宜搭 PUT 有 200 静默丢弃坑, 一律回读; 现值全空, 无覆盖风险
"""
import json, time, urllib.request, urllib.error, io, sys, openpyxl
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
SEARCH = "https://api.dingtalk.com/v1.0/yida/forms/instances/search"
PUTURL = "https://api.dingtalk.com/v1.0/yida/forms/instances"

def call(form, page, size=100):
    body = json.dumps({"formUuid": form, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request(SEARCH, data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

def fetch_all(form):
    out, page = [], 1
    while True:
        data = call(form, page).get("data", [])
        if not data: break
        for it in data:
            out.append({"instId": it.get("formInstanceId"), "fd": it.get("formData") or {}})
        if len(data) < 100: break
        page += 1
    return out

def put_instance(inst_id, data_dict):
    body = json.dumps({"formUuid": FORM_F1, "appType": APP, "systemToken": T, "userId": U,
                       "formInstanceId": inst_id,
                       "updateFormDataJson": json.dumps(data_dict, ensure_ascii=False)},
                      ensure_ascii=False).encode()
    req = urllib.request.Request(PUTURL, data=body, method="PUT",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()[:200]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]

# ---- 1. 读 Excel 映射 ----
wb = openpyxl.load_workbook(r"D:\project-PM\assets\在研项目-更新至20260630-用于数据看板.xlsx", data_only=True)
ws = wb["Sheet1"]
xls = {}
for r in range(2, ws.max_row + 1):
    code = ws.cell(row=r, column=3).value
    inv = ws.cell(row=r, column=4).value
    if code is None or str(code).strip() == "":
        continue
    if inv is not None:
        xls[str(code).strip()] = float(inv)
print(f"Excel 代码 {len(xls)} 个")

# ---- 2. 重拉 F1 最新 ----
f1 = []
for it in fetch_all(FORM_F1):
    fd = it["fd"]
    code = str(fd.get("textfield_zKZ8Xu3y") or "").strip()
    cur = fd.get("numberField_mss9egaw_value") or fd.get("numberField_mss9egaw")
    f1.append({"instId": it["instId"], "code": code, "cur": cur})
print(f"F1 {len(f1)} 条")
f1_by_code = {}
for it in f1:
    if it["code"]:
        f1_by_code.setdefault(it["code"], it)

# ---- 3. 执行清单（仅精确匹配且现值空） ----
todos = []
for code, inv in sorted(xls.items()):
    it = f1_by_code.get(code)
    if not it or it["cur"] is not None:
        continue
    todos.append({"code": code, "instId": it["instId"], "inv": inv})
print(f"执行清单 {len(todos)} 条（精确匹配且现值空）")
for t in todos:
    print(f"  {t['code']:14s} -> {t['inv']:,.0f}")

# ---- 4. 回读函数 ----
def verify_readback():
    cur = {}
    for it in fetch_all(FORM_F1):
        fd = it["fd"]
        code = str(fd.get("textfield_zKZ8Xu3y") or "").strip()
        v = fd.get("numberField_mss9egaw_value") or fd.get("numberField_mss9egaw")
        cur[code] = float(v) if v is not None else None
    return cur

args = sys.argv[1:]
mode = args[0] if args else "test"
if mode == "test":
    t0 = todos[0]
    st, body = put_instance(t0["instId"], {"numberField_mss9egaw": t0["inv"]})
    print(f"\n[试跑] {t0['code']}: PUT -> {st} {body[:150]}")
    time.sleep(0.5)
    cur = verify_readback()
    landed = cur.get(t0["code"])
    ok = landed is not None and abs(landed - t0["inv"]) < 1
    print(f"[试跑回读] {t0['code']}: 现值 {landed!r} (期望 {t0['inv']}) ->", "OK 落库" if ok else "FAIL")
    if not ok:
        raise SystemExit(1)
    print("试跑通过，继续批量...")
    time.sleep(0.3)
    start = 1
else:
    start = 0

# ---- 5. 批量 PUT ----
rpt = {"updated": [], "fail": []}
for t in todos[start:]:
    st, body = put_instance(t["instId"], {"numberField_mss9egaw": t["inv"]})
    row = {**t, "status": st, "body": body[:150]}
    if st == 200:
        rpt["updated"].append(row)
        print(f"[OK] {t['code']:14s} -> {t['inv']:,.0f}")
    else:
        rpt["fail"].append(row)
        print(f"[FAIL] {t['code']:14s} [{st}] {body[:120]}")
    time.sleep(0.3)

# ---- 6. 全量回读验证 ----
print("\n== 回读验证 ==")
cur = verify_readback()
miss = 0
for row in rpt["updated"]:
    landed = cur.get(row["code"])
    okv = landed is not None and abs(landed - row["inv"]) < 1
    row["verify"] = "OK" if okv else "MISS"
    if not okv:
        miss += 1
        print(f"  [MISS] {row['code']:14s} 期望={row['inv']:,.0f} 实际={landed!r}")
    else:
        print(f"  [OK]   {row['code']:14s} = {landed:,.0f}")
rpt["verify_miss"] = miss
json.dump(rpt, open(r"D:\project-PM\_work\f1_total_budget_report.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print(f"\n完成: 写入 {len(rpt['updated'])} 条, 失败 {len(rpt['fail'])}, 回读未落库 {miss}")
print("报告: f1_total_budget_report.json")
