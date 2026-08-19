# -*- coding: utf-8 -*-
"""只读规划：F1.项目阶段 -> F5.制剂项目阶段（F1代码+"-A"=F5产品代码）同步计划
阶段A：拉取 F1/F5 全量实例 + F5 制剂项目阶段选项集，生成映射计划并输出"""
import json, urllib.request, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
FORM_F5 = "FORM-AD41BE80270147A5AA41CE9C03D57AC55C3J"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
SEARCH = "https://api.dingtalk.com/v1.0/yida/forms/instances/search"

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
            fd = it.get("formData") or {}
            out.append({"instId": it.get("formInstanceId"), "fd": fd})
        if len(data) < 100:
            break
        page += 1
    return out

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
               "stage": stage.strip() if isinstance(stage, str) else stage})

print(f"F1 实例 {len(f1)} 条 / F5 实例 {len(f5)} 条")

# F1 代码 -> 阶段（F1 有值才同步；重复代码取首条并标记）
f1_by_code = {}
for it in f1:
    if not it["code"]:
        continue
    if it["code"] in f1_by_code:
        f1_by_code[it["code"]].setdefault("dup", True)
    else:
        f1_by_code[it["code"]] = {"stage": it["stage"], "dup": False}

# F5 代码 -> 实例（重复检查）
f5_by_code = {}
for it in f5:
    if not it["code"]:
        f5_by_code.setdefault("__EMPTY__", []).append(it)
    else:
        f5_by_code.setdefault(it["code"], []).append(it)

# 生成计划
plan = []  # {f1_code, f5_code, f1_stage, f5_old, equal, instId, pipe}
for f1_code, info in sorted(f1_by_code.items()):
    if info["dup"]:
        continue
    target = f1_code + "-A"
    if target not in f5_by_code:
        continue
    for inst in f5_by_code[target]:
        plan.append({"f1_code": f1_code, "f5_code": target,
                     "f1_stage": info["stage"], "f5_old": inst["stage"],
                     "instId": inst["instId"], "pipe": inst["pipe"]})

print(f"\n匹配 {len(plan)} 条（含 已获批 版本等）")
todo = [p for p in plan if p["f1_stage"] and p["f1_stage"] != p["f5_old"]]
skip_empty = [p for p in plan if not p["f1_stage"]]
skip_equal = [p for p in plan if p["f1_stage"] and p["f1_stage"] == p["f5_old"]]
print(f"需更新: {len(todo)}  已一致(跳过): {len(skip_equal)}  F1无值(跳过): {len(skip_empty)}")

print("\n===== 需更新明细 =====")
for p in todo:
    print(f"  {p['f5_code']:18s} [{p['pipe']}] F1={p['f1_stage']!r}  F5旧值={p['f5_old']!r}")
print("\n===== 已一致 =====")
for p in skip_equal:
    print(f"  {p['f5_code']:18s} [{p['pipe']}] = {p['f1_stage']!r}")
print("\n===== F1 无值（跳过） =====")
for p in skip_empty:
    print(f"  {p['f5_code']:18s} [{p['pipe']}] F5旧值={p['f5_old']!r}")

# F5 制剂项目阶段选项集（只读 schema，用于值合规预检）
try:
    req = urllib.request.Request(
        "https://api.dingtalk.com/yida/formDesign/getFormComponentDefinationList.json",
        data=json.dumps({"formUuid": FORM_F5, "appType": APP, "systemToken": T,
                         "language": "zh_CN", "userId": U}).encode(),
        headers={"Content-Type": "application/json"})
    obj = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
    options = []
    for f in (obj.get("result") or []):
        if f.get("key") == "selectField_mssc4xk1":
            for o in (f.get("options") or []):
                label = o.get("label")
                if isinstance(label, dict):
                    label = label.get("zh_CN", "")
                options.append(label)
    print(f"\nF5 制剂项目阶段选项集（{len(options)} 项）: {options}")
    bad = sorted({p["f1_stage"] for p in todo} - set(options))
    if bad:
        print(f"!! F1 值不在 F5 选项集内（PUT 将失败，需先决策）: {bad}")
    else:
        print("F1 待更新值全部在 F5 选项集内 ✓")
except Exception as e:
    print(f"选项集拉取失败: {e}")

json.dump({"plan": plan}, open(r"D:\project-PM\_work\f5_stage_plan.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n已保存 f5_stage_plan.json")