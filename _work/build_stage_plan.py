# -*- coding: utf-8 -*-
"""按规则生成 140 条项目阶段的取值计划（不实际提交）"""
import json, openpyxl

src = json.load(open(r"D:\project-PM\_work\source_full.json", encoding="utf-8"))
cands = json.load(open(r"D:\project-PM\_work\stage_candidates.json", encoding="utf-8"))
cand_map = {x["code"]: x for x in cands}

def norm(v):
    if v is None:
        return None
    s = str(v).strip()
    if s in ("N/A", "NA", "/", ""):
        return None
    return s

def simple(v):
    """是否简短单行值（适合下拉选项）"""
    return v is not None and "\n" not in v and len(v) <= 12

wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]

plan = []      # {code, value, source, note}
empty = []
for r in range(2, ws.max_row + 1):
    code = norm(ws.cell(r, 1).value)
    f1_stage = norm(ws.cell(r, 7).value)
    if not code:
        continue
    x = cand_map.get(code, {"cands": []})
    value, source, note = None, None, None

    # 1. 制剂已获批 -> 已获批
    hits = [c for c in x["cands"] if c[0] == "制剂已获批 "]
    if hits:
        value, source = "已获批", "制剂已获批.I"
    else:
        # 2. 制剂（待）已申报 -> T
        hits = [c for c in x["cands"] if c[0] == "制剂（待）已申报（整合）"]
        if hits:
            value, source = hits[0][2], "制剂待申报.T"
        else:
            # 3. 制剂研发阶段 -> Q 简短，否则 U 简短
            hits = [c for c in x["cands"] if c[0] == "制剂研发阶段 "]
            if hits:
                q = next((c[2] for c in hits if c[1] == "Q"), None)
                u = next((c[2] for c in hits if c[1] == "U"), None)
                if simple(q):
                    value, source = q, "制剂研发.Q"
                elif simple(u):
                    value, source = u, "制剂研发.U"
                else:
                    note = f"Q/U均复杂: Q={str(q)[:40]!r} U={str(u)[:40]!r}"
            else:
                # 4. 原料药（待）已申报 -> F
                hits = [c for c in x["cands"] if c[0] == "原料药、辅料（待）已申报"]
                if hits:
                    value, source = hits[0][2], "原料药待申报.F"
                else:
                    # 5. 原料药研发阶段 -> D（制剂项目阶段）优先，F 次之
                    hits = [c for c in x["cands"] if c[0] == "原料药、辅料研发阶段"]
                    if hits:
                        d = next((c[2] for c in hits if c[1] == "D"), None)
                        f = next((c[2] for c in hits if c[1] == "F"), None)
                        if simple(d):
                            value, source = d, "原料药研发.D"
                        elif simple(f):
                            value, source = f, "原料药研发.F"
                        else:
                            note = f"D/F均复杂: D={str(d)[:40]!r} F={str(f)[:40]!r}"
                    else:
                        # 6. 原料药已获批 -> 已转A
                        hits = [c for c in x["cands"] if c[0] == "原料药已获批 "]
                        if hits:
                            value, source = "已转A", "原料药已获批.D"

    if value is None:
        empty.append({"code": code, "f1_stage": f1_stage, "note": note})
        continue
    # 与 F1 已有值冲突检查
    conflict = (f1_stage is not None and f1_stage != value)
    plan.append({"code": code, "value": value, "source": source,
                 "f1_stage": f1_stage, "conflict": conflict})

import collections
dist = collections.Counter(p["value"] for p in plan)
print(f"取值成功: {len(plan)}  留空: {len(empty)}")
print("\n值分布:")
for v, n in dist.most_common():
    print(f"  {v!r}: {n}")
print("\n与 F1 已有值冲突:")
for p in plan:
    if p["conflict"]:
        print(f"  {p['code']}: F1={p['f1_stage']!r} -> 新值={p['value']!r} ({p['source']})")
print("\n留空明细:")
for e in empty:
    print(f"  {e['code']}: F1={e['f1_stage']!r} note={e['note']}")

json.dump({"plan": plan, "empty": empty},
          open(r"D:\project-PM\_work\stage_plan.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n已保存 _work\\stage_plan.json")
