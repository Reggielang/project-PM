# -*- coding: utf-8 -*-
"""用项目代码从源各管线表提取项目阶段候选值"""
import json, collections, openpyxl

src = json.load(open(r"D:\project-PM\_work\source_full.json", encoding="utf-8"))

# 各 sheet 的代码列 + 阶段列（按优先级排序）
SHEET_RULES = [
    ("制剂研发阶段 ", "B", ["Q", "U"]),          # 研发阶段：Q 简短阶段，U 状态
    ("制剂（待）已申报（整合）", "A", ["T"]),     # 项目最高阶段
    ("制剂已获批 ", "B", ["I"]),                 # 市场阶段（复杂文本，仅参考）
    ("原料药、辅料研发阶段", "B", ["D", "F"]),    # D=制剂项目阶段 F=原料药研发阶段
    ("原料药、辅料（待）已申报", "B", ["F"]),     # 原料药项目阶段
    ("原料药已获批 ", "B", ["D"]),               # 原料药研发阶段(已转A)
]

def norm(v):
    if v is None:
        return None
    s = str(v).strip()
    if s in ("N/A", "NA", "/", ""):
        return None
    return s

def find_code(sheet_name, code):
    """返回该 sheet 中匹配 code 的行（字典），代码列首段精确匹配"""
    rows = src[sheet_name]["rows"]
    for r in rows:
        v = norm(r.get(SHEET_RULES[0][1]))  # 占位，下面按 sheet 取
    code_col = next(c for name, c, _ in SHEET_RULES if name == sheet_name)
    out = []
    for r in rows:
        v = norm(r.get(code_col))
        if v is None:
            continue
        if v == code or v.split("\n")[0].strip() == code.split("\n")[0].strip():
            out.append(r)
    return out

wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]
results = []   # {code, f1_stage, candidates: [(sheet, col, value)]}
for r in range(2, ws.max_row + 1):
    code = norm(ws.cell(r, 1).value)
    if not code:
        continue
    f1_stage = norm(ws.cell(r, 7).value)
    cands = []
    for sheet, col, stage_cols in SHEET_RULES:
        for row in find_code(sheet, code):
            for sc in stage_cols:
                v = norm(row.get(sc))
                if v:
                    cands.append((sheet, sc, v))
    results.append({"code": code, "f1_stage": f1_stage, "cands": cands})

# 输出统计
have_cand = sum(1 for x in results if x["cands"])
print(f"140 条中: F1已有阶段值 {sum(1 for x in results if x['f1_stage'])} 条, 新找到候选 {have_cand} 条, 两者都无 {sum(1 for x in results if not x['f1_stage'] and not x['cands'])} 条")

print("\n===== 候选值分布（去重后）=====")
cnt = collections.Counter()
for x in results:
    seen = set()
    for sheet, col, v in x["cands"]:
        if v not in seen:
            seen.add(v)
            cnt[v] += 1
for v, n in cnt.most_common():
    print(f"  {v!r}: {n}")

print("\n===== 明细（代码 → 候选）=====")
for x in results:
    if x["cands"]:
        pairs = "; ".join(f"[{s[:4]}]{c}={v}" for s, c, v in x["cands"])
        print(f"  {x['code']}: {pairs[:200]}")
    elif x["f1_stage"]:
        print(f"  {x['code']}: (F1已有={x['f1_stage']!r}) 未找到其他候选")

json.dump(results, open(r"D:\project-PM\_work\stage_candidates.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n已保存 _work\\stage_candidates.json")
