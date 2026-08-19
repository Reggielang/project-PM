# -*- coding: utf-8 -*-
"""生成原料药项目阶段手动填写清单"""
import json, sys, io, urllib.request
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

# 获取 F1 的 API 项目
def search(fid, page=1, size=100):
    body = json.dumps({"formUuid": fid, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

# F1 项目
f1_all = []
page = 1
while True:
    d = search("FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1", page)
    f1_all += d.get("data", [])
    if len(d.get("data", [])) < 100:
        break
    page += 1

f1_api_projects = {}
for it in f1_all:
    fd = it.get("formData") or {}
    code = str(fd.get("textfield_zKZ8Xu3y") or "").strip()
    ptype = str(fd.get("radioField_mss9ega9") or "").strip()
    stage_api = str(fd.get("selectField_mssc233l") or "").strip()
    if ptype == "API" and code:
        f1_api_projects[code] = {
            "iid": it.get("formInstanceId"),
            "current_stage": stage_api
        }

print(f"F1 API 项目数: {len(f1_api_projects)}")

# F5 项目（原料药管线表）
f5_all = []
page = 1
while True:
    d = search("FORM-AD41BE80270147A5AA41CE9C03D57AC55C3J", page)
    f5_all += d.get("data", [])
    if len(d.get("data", [])) < 100:
        break
    page += 1

# F5 的阶段字段
f5_stages = {}
for it in f5_all:
    fd = it.get("formData") or {}
    code = str(fd.get("textField_mssm92ry") or "").strip()  # 产品代码
    stage = str(fd.get("radiofield_3g6AoEoH") or "").strip()  # 项目阶段
    if code:
        f5_stages[code] = stage

print(f"F5 项目数: {len(f5_stages)}")

# 匹配
matched = []
unmatched = []
for code, info in sorted(f1_api_projects.items()):
    # 尝试匹配 F5
    f5_stage = f5_stages.get(code, "")
    if not f5_stage:
        # 尝试去掉 -A 后缀
        base_code = code.replace("-A", "")
        f5_stage = f5_stages.get(base_code, "")

    if f5_stage:
        matched.append({
            "code": code,
            "f1_current": info["current_stage"],
            "f5_stage": f5_stage,
            "target": f5_stage  # 用 F5 的值作为目标
        })
    else:
        unmatched.append({
            "code": code,
            "f1_current": info["current_stage"]
        })

print(f"\nF5 有数据的 API 项目: {len(matched)}")
print(f"F5 无数据的 API 项目: {len(unmatched)}")

# 输出清单
print(f"\n{'='*80}")
print(f"Task A 补充：原料药项目阶段（48 个 API 项目）")
print(f"{'='*80}")
print(f"字段：原料药项目阶段 (selectField_mssc233l)")
print(f"\n【F5 有数据，可直接使用】{len(matched)} 个")
print(f"{'项目代码':15s} | {'F1当前值':20s} | {'F5值（目标值）'}")
print("-"*80)
for m in sorted(matched, key=lambda x: x["code"]):
    print(f"{m['code']:15s} | {m['f1_current'] or '<空>':20s} | {m['f5_stage']}")

print(f"\n\n【F5 无数据，需人工填写】{len(unmatched)} 个")
print(f"{'项目代码':15s} | {'F1当前值'}")
print("-"*80)
for u in sorted(unmatched, key=lambda x: x["code"]):
    print(f"{u['code']:15s} | {u['f1_current'] or '<空>'}")

# 保存
output = {
    "matched": matched,
    "unmatched": unmatched
}
with open(r"D:\project-PM\_work\task_a_api_stages.json", "w", encoding="utf-8") as f:
    json.dump(output, f, ensure_ascii=False, indent=2)

print(f"\n\n已保存到: task_a_api_stages.json")
