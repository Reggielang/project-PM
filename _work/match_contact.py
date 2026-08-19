# -*- coding: utf-8 -*-
"""匹配通讯录与 F1 负责人/科室，生成映射草稿"""
import json, openpyxl, collections

contact = json.load(open(r"D:\project-PM\_work\contact_dept.json", encoding="utf-8"))
wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]

# 姓名 -> userId（保留重名）
name_map = collections.defaultdict(list)
for u in contact:
    nm = (u.get("name") or "").strip()
    uid = u.get("userid")
    if nm and uid:
        name_map[nm].append({"userid": uid, "dept": u.get("dept"), "dept_id": u.get("dept_id"),
                             "mobile": u.get("mobile", "")})

people = collections.Counter()
depts = collections.Counter()
for r in range(2, ws.max_row + 1):
    v = ws.cell(r, 8).value
    if v:
        people[str(v).strip()] += 1
    v = ws.cell(r, 20).value
    if v:
        depts[str(v).strip()] += 1

print("===== 负责人姓名匹配 =====")
for name in sorted(people):
    hits = name_map.get(name, [])
    if not hits:
        print(f"  [未命中] {name} ({people[name]}项目)")
    elif len(hits) == 1:
        print(f"  [命中] {name} -> {hits[0]['userid']} ({hits[0]['dept']})")
    else:
        for i, h in enumerate(hits, 1):
            print(f"  [重名{i}] {name} -> {h['userid']} ({h['dept']}) 手机={h['mobile']}")

print("\n===== 科室匹配 =====")
for name in sorted(depts):
    # 找名字含该简称的部门
    matches = [d for u in contact for d in [u["dept"]]]
    # 直接从部门树匹配：一室 -> 化学研究一室
    print(f"  {name}: {depts[name]}项目")

print("\n===== 全部成员姓名清单（供核对） =====")
for nm in sorted(name_map):
    info = name_map[nm][0]
    print(f"  {nm} -> {info['userid']} ({info['dept']})")

# 保存姓名映射 JSON
json.dump({k: v[0]["userid"] for k, v in name_map.items() if len(v) == 1},
          open(r"D:\project-PM\_work\name_to_userid.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
