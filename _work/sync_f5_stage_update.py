# -*- coding: utf-8 -*-
"""F1.项目阶段 -> F5.制剂项目阶段 同步执行（F1代码+"-A"=F5产品代码）
流程: 重拉最新数据 -> 生成执行清单 -> 试跑1条+回读验证 -> 批量PUT -> 全部回读验证
注意: 宜搭 PUT 存在 200 静默丢弃的坑, 一律回读验证; 旧值全程保留在报告中可回滚
"""
import json, time, urllib.request, urllib.error, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
FORM_F5 = "FORM-AD41BE80270147A5AA41CE9C03D57AC55C3J"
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
        obj = call(form, page)
        data = obj.get("data", [])
        if not data:
            break
        for it in data:
            out.append({"instId": it.get("formInstanceId"), "fd": it.get("formData") or {}})
        if len(data) < 100:
            break
        page += 1
    return out

def put_instance(inst_id, data_dict):
    body = json.dumps({"formUuid": FORM_F5, "appType": APP, "systemToken": T, "userId": U,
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

# ---- 1. 重拉最新数据 ----
print("== 拉取最新实例 ==")
f1 = []
for it in fetch_all(FORM_F1):
    fd = it["fd"]
    code = str(fd.get("textfield_zKZ8Xu3y") or "").strip()
    stage = fd.get("selectField_mssc233l")
    f1.append({"instId": it["instId"], "code": code,
               "stage": stage.strip() if isinstance(stage, str) else stage})
f5 = []
for it in fetch_all(FORM_F5):
    fd = it["fd"]
    code = str(fd.get("textField_mssm92ry") or "").strip()
    stage = fd.get("selectField_mssc4xk1")
    f5.append({"instId": it["instId"], "code": code, "pipe": fd.get("radiofield_3g6AoEoH"),
               "stage": stage.strip() if isinstance(stage, str) else stage,
               "has_field": "selectField_mssc4xk1" in fd})
print(f"F1 {len(f1)} 条 / F5 {len(f5)} 条")

f1_by_code = {}
for it in f1:
    if it["code"]:
        f1_by_code.setdefault(it["code"], it)  # 重复代码保留首条
f5_by_code = {}
for it in f5:
    f5_by_code.setdefault(it["code"], []).append(it)

# ---- 2. 执行清单 ----
args = sys.argv[1:]
mode = args[0] if args else "test"
todos = []
for f1_code, it1 in sorted(f1_by_code.items()):
    target = f1_code + "-A"
    if target not in f5_by_code:
        continue
    lst = it1["stage"].strip() if isinstance(it1["stage"], str) else it1["stage"]
    if not lst or lst is None:
        continue
    for inst in f5_by_code[target]:
        old = inst["stage"]
        if old == lst:
            continue
        todos.append({"f1_code": f1_code, "f5_code": target, "instId": inst["instId"],
                      "pipe": inst["pipe"], "f1_stage": lst, "f5_old": old,
                      "has_field": inst["has_field"]})
# SU083-A 特例: F1 值为变体「已完成PV」, F5 已是标准「完成PV」, 不写入避免制造新变体
todos = [t for t in todos if not (t["f5_code"] == "SU083-A")]
print(f"执行清单 {len(todos)} 条")
for t in todos:
    flag = " [无字段]" if not t["has_field"] else ""
    print(f"  {t['f5_code']:16s} [{t['pipe']}]{flag:8s} {t['f5_old']!r} -> {t['f1_stage']!r}")
print("（跳过: SU083-A F1=已完成PV 为变体，F5 已是标准 完成PV；F1 无值/已一致的未列出）")

# ---- 3. 试跑 1 条 + 回读验证 ----
def verify_readback():
    cur = {}
    for it in fetch_all(FORM_F5):
        fd = it["fd"]
        code = str(fd.get("textField_mssm92ry") or "").strip()
        stage = fd.get("selectField_mssc4xk1")
        cur[code] = stage.strip() if isinstance(stage, str) else stage
    return cur

if mode == "test":
    t0 = todos[0]
    st, body = put_instance(t0["instId"], {"selectField_mssc4xk1": t0["f1_stage"]})
    print(f"\n[试跑] {t0['f5_code']}: PUT -> {st} {body[:150]}")
    time.sleep(0.5)
    cur = verify_readback()
    landed = cur.get(t0["f5_code"])
    print(f"[试跑回读] {t0['f5_code']}: 现值 {landed!r} (期望 {t0['f1_stage']!r}) ->",
          "OK 落库" if landed == t0["f1_stage"] else "FAIL 未落库")
    if landed != t0["f1_stage"]:
        print("试跑失败，终止批量。")
        raise SystemExit(1)
    print("试跑通过，继续批量...")
    time.sleep(0.3)
    start = 1
else:
    start = 0

# ---- 4. 批量 PUT ----
rpt = {"updated": [], "fail": [], "skipped": []}
for t in todos[start:]:
    st, body = put_instance(t["instId"], {"selectField_mssc4xk1": t["f1_stage"]})
    row = {**t, "status": st, "body": body[:150]}
    if st == 200:
        rpt["updated"].append(row)
        print(f"[OK] {t['f5_code']:16s} {t['f5_old']!r} -> {t['f1_stage']!r}")
    else:
        rpt["fail"].append(row)
        print(f"[FAIL] {t['f5_code']:16s} [{st}] {body[:120]}")
    time.sleep(0.3)

# ---- 5. 全部回读验证 ----
print("\n== 回读验证 ==")
cur = verify_readback()
no = 0
for row in rpt["updated"]:
    landed = cur.get(row["f5_code"])
    okv = landed == row["f1_stage"]
    if not okv:
        no += 1
        row["verify"] = "MISS"
        print(f"  [MISS] {row['f5_code']:16s} 期望={row['f1_stage']!r} 实际={landed!r}")
    else:
        row["verify"] = "OK"
        print(f"  [OK]   {row['f5_code']:16s} = {landed!r}")
rpt["verify_miss"] = no
rpt["skipped"] = [{"note": "SU083-A: F1=已完成PV 变体不写入(F5已为标准完成PV)"},
                  {"note": "F1 无值 / 已一致 / 无 -A 匹配: 见 f5_stage_plan.json"}]
json.dump(rpt, open(r"D:\project-PM\_work\f5_stage_update_report.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print(f"\n完成: 成功更新 {len(rpt['updated'])} 条, 失败 {len(rpt['fail'])}, 回读未落库 {no}")
print("报告: f5_stage_update_report.json")