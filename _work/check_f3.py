# -*- coding: utf-8 -*-
"""F3 更新前核对：支出文件项目代码 vs 源文件代码全集 vs F1 制剂项目"""
import json, openpyxl, collections

SRC = json.load(open(r"D:\project-PM\_work\source_full.json", encoding="utf-8"))

# ===== 1. 支出文件 =====
wb = openpyxl.load_workbook(r"D:\project-PM\assets\项目2026年实际支出及项目累计至20260631实际支出数据.xlsx", data_only=True)
ws = wb["项目支出情况"]
print(f"支出文件行数: {ws.max_row - 1}，列数: {ws.max_column}")
print("表头:", [ws.cell(1, c).value for c in range(1, ws.max_column + 1)])

exp_codes = collections.Counter()
no_amount = []
for r in range(2, ws.max_row + 1):
    code = ws.cell(r, 1).value
    amt = ws.cell(r, 3).value
    if code is None or str(code).strip() == "":
        print(f"  !! 行{r}: 项目代码为空，金额={amt!r}")
        continue
    code = str(code).strip()
    exp_codes[code] += 1
    if amt is None or str(amt).strip() == "" or str(amt).strip() in ("N/A", "NA", "/", "-"):
        no_amount.append((r, code, amt))

print(f"支出唯一代码: {len(exp_codes)}")
repeated = {c: n for c, n in exp_codes.items() if n > 1}
print(f"重复代码: {len(repeated)} {repeated}")
print(f"金额为空的行: {len(no_amount)}")
for r, c, a in no_amount[:10]:
    print(f"  行{r}: {c} 金额={a!r}")

# ===== 2. 源文件代码全集 =====
api_codes = set()
form_codes = set()
for sheet, col, start, kind in [("制剂已获批 ", "B", 2, "制剂"), ("制剂（待）已申报（整合）", "A", 3, "制剂"),
                                 ("制剂研发阶段 ", "B", 3, "制剂"), ("原料药已获批 ", "B", 2, "原料药"),
                                 ("原料药、辅料（待）已申报", "B", 4, "原料药"),
                                 ("原料药、辅料研发阶段", "B", 3, "原料药")]:
    for rr in SRC[sheet]["rows"][start - 1:]:
        v = rr.get(col)
        if v and str(v).strip() not in ("N/A", "NA", "/", ""):
            (api_codes if kind == "原料药" else form_codes).add(str(v).strip())

# 拆分 GO086 组合
if "GO086（中美英加）/GO086-1（中英加）" in form_codes:
    form_codes.discard("GO086（中美英加）/GO086-1（中英加）")
    form_codes.add("GO086（中美英加）"); form_codes.add("GO086-1（中英加）")
print(f"\n源文件制剂项目代码: {len(form_codes)}，原料药产品代码: {len(api_codes)}")

# ===== 3. 交叉分析 =====
exp_set = set(exp_codes)
in_form = exp_set & form_codes          # 支出代码 → 制剂项目
in_api = exp_set & api_codes            # 支出代码 → 原料药产品
unknown = exp_set - form_codes - api_codes  # 支出代码 → 源文件找不到
form_no_exp = form_codes - exp_set      # 制剂项目 → 无支出记录

print(f"\n=== 交叉分析 ===")
print(f"支出代码中属制剂项目: {len(in_form)}")
print(f"支出代码中属原料药产品: {len(in_api)}")
print(f"支出代码中源文件找不到: {len(unknown)}")
if unknown:
    for c in sorted(unknown):
        print(f"  ?? {c}: 支出{exp_codes[c]}行")
print(f"制剂项目无支出记录: {len(form_no_exp)}")
for c in sorted(form_no_exp):
    print(f"  -- {c}")

# 明细：每个支出代码 → 属于哪个集合
print(f"\n=== 支出代码全量分类 ===")
for code in sorted(exp_set):
    kind = "制剂" if code in in_form else ("原料药" if code in in_api else "??未知")
    print(f"  {code} ({exp_codes[code]}行) -> {kind}")
