# -*- coding: utf-8 -*-
"""生成2026年度预算提取报告"""
import json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

# 读取提取结果
with open(r"D:\project-PM\_work\budget_2026_extract.json", encoding="utf-8") as f:
    data = json.load(f)

budgets = data["budgets"]

# 过滤掉非项目代码
exclude = ["合计", "历史投入累计", "26年预算合计", "其他项目", "XX项目"]
filtered = {k: v for k, v in budgets.items() if k not in exclude}

# 读取 F1 项目列表
import urllib.request
APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def search_f1(page, size=100):
    body = json.dumps({"formUuid": "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1",
                       "appType": APP, "systemToken": T, "userId": U,
                       "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

f1_projects = {}
page = 1
while True:
    d = search_f1(page)
    for it in d["data"]:
        fd = it.get("formData") or {}
        code = str(fd.get("textfield_zKZ8Xu3y") or "").strip()
        name = str(fd.get("textfield_82iteo3G") or "").strip()
        budget_2026 = fd.get("numberField_mss9egay")  # 年度预算-2026
        if code:
            f1_projects[code] = {
                "name": name,
                "current_budget": budget_2026
            }
    if len(d["data"]) < 100:
        break
    page += 1

print(f"F1 项目数: {len(f1_projects)}")
print(f"提取的项目数: {len(filtered)}")

# 匹配项目
matched = []
unmatched_budget = []
unmatched_f1 = []

# 对于带 -A 后缀的项目，去掉后缀再匹配
budget_to_f1 = {}
for budget_code in filtered:
    # 去掉 -A 后缀
    base_code = budget_code.replace("-A", "")
    if base_code in f1_projects:
        budget_to_f1[budget_code] = base_code
    elif budget_code in f1_projects:
        budget_to_f1[budget_code] = budget_code
    else:
        unmatched_budget.append(budget_code)

# 计算每个 F1 项目的总预算（可能来自多个部门）
f1_budget_map = {}
for budget_code, f1_code in budget_to_f1.items():
    dept_budgets = filtered[budget_code]
    total = sum(dept_budgets.values())
    if f1_code not in f1_budget_map:
        f1_budget_map[f1_code] = {
            "total": 0,
            "breakdown": {},
            "source_codes": []
        }
    f1_budget_map[f1_code]["total"] += total
    f1_budget_map[f1_code]["breakdown"].update(dept_budgets)
    f1_budget_map[f1_code]["source_codes"].append(budget_code)

# 检查 F1 中没有预算的项目
for f1_code in f1_projects:
    if f1_code not in f1_budget_map:
        unmatched_f1.append(f1_code)

# 生成报告
print(f"\n{'='*80}")
print(f"2026年度预算提取报告")
print(f"{'='*80}")

print(f"\n【匹配成功】{len(f1_budget_map)} 个项目")
print(f"{'项目代码':15s} | {'产品名称':30s} | {'当前预算':15s} | {'提取预算':15s} | {'差异':15s}")
print("-" * 80)

for f1_code in sorted(f1_budget_map.keys()):
    info = f1_projects[f1_code]
    extracted = f1_budget_map[f1_code]["total"]
    current = info["current_budget"] or 0
    diff = extracted - current

    name = info["name"][:28] if len(info["name"]) > 28 else info["name"]
    print(f"{f1_code:15s} | {name:30s} | {current:15,.2f} | {extracted:15,.2f} | {diff:15,.2f}")

print(f"\n\n【预算文件中有但 F1 中没有的项目】{len(unmatched_budget)} 个")
for code in sorted(unmatched_budget):
    total = sum(filtered[code].values())
    print(f"  {code}: {total:,.2f}")

print(f"\n\n【F1 中有但预算文件中没有的项目】{len(unmatched_f1)} 个")
for code in sorted(unmatched_f1)[:20]:  # 只显示前20个
    print(f"  {code}: {f1_projects[code]['name']}")
if len(unmatched_f1) > 20:
    print(f"  ... 还有 {len(unmatched_f1) - 20} 个")

# 保存详细结果
output = {
    "matched": {k: {
        "f1_name": f1_projects[k]["name"],
        "current_budget": f1_projects[k]["current_budget"],
        "extracted_budget": f1_budget_map[k]["total"],
        "difference": f1_budget_map[k]["total"] - (f1_projects[k]["current_budget"] or 0),
        "source_codes": f1_budget_map[k]["source_codes"],
        "dept_breakdown": f1_budget_map[k]["breakdown"]
    } for k in f1_budget_map},
    "unmatched_budget": unmatched_budget,
    "unmatched_f1": unmatched_f1
}

with open(r"D:\project-PM\_work\budget_2026_report.json", "w", encoding="utf-8") as f:
    json.dump(output, f, ensure_ascii=False, indent=2)

print(f"\n\n详细结果已保存到: budget_2026_report.json")
