# -*- coding: utf-8 -*-
"""校验生成的补充文件与源数据一致性"""
import openpyxl, json, os, random
D = r"D:\project-PM\assets\补充文件"
SRC = json.load(open(r"D:\project-PM\_work\source_full.json", encoding="utf-8"))

def find_row(ws, col, val):
    for r in range(2, ws.max_row + 1):
        if str(ws.cell(r, col).value) == str(val):
            return r
    return None

def check(label, exp, got):
    exp_v = None if exp is None or str(exp).strip() in ("N/A", "NA", "/", "") else (str(exp).strip() if not isinstance(exp, float) else exp)
    ok = (exp_v is None and got is None) or (exp_v is not None and str(exp_v) == str(got))
    if not ok:
        print(f"    X {label}: 期望={str(exp_v)[:45]!r} 实际={str(got)[:45]!r}")
        return 0
    return 1

total_ok = total_all = 0

# ===== F4 已获批 PE003 =====
src = SRC["制剂已获批 "]["rows"][1]
wb = openpyxl.load_workbook(os.path.join(D, "F4-制剂管线维护表单_已获批_补充_20260817.xlsx"))
ws = wb["数据"]; r = find_row(ws, 1, "PE003")
ok = 0
ok += check("产品名称", src.get("C"), ws.cell(r, 2).value)
ok += check("产品类别", src.get("E"), ws.cell(r, 3).value)
ok += check("一致性评价", src.get("H"), ws.cell(r, 4).value)
ok += check("原研上市", src.get("F"), ws.cell(r, 5).value)
ok += check("仿制药注册", src.get("G"), ws.cell(r, 6).value)
ok += check("市场阶段", src.get("I"), ws.cell(r, 7).value)
ok += check("市场阶段美", src.get("I"), ws.cell(r, 8).value)
ok += check("市场阶段欧", src.get("I"), ws.cell(r, 9).value)
ok += check("备注", src.get("J"), ws.cell(r, 10).value)
print(f"F4已获批 PE003: {ok}/9"); total_ok += ok; total_all += 9

# ===== F4 研发阶段 CR287 =====
src = SRC["制剂研发阶段 "]["rows"][3]
wb = openpyxl.load_workbook(os.path.join(D, "F4-制剂管线维护表单_研发阶段_补充_20260817.xlsx"))
ws = wb["数据"]; r = find_row(ws, 1, "CR287")
ok = 0
ok += check("产品名称", src.get("C"), ws.cell(r, 2).value)
ok += check("英文名称", src.get("D"), ws.cell(r, 3).value)
ok += check("在研规格", src.get("P"), ws.cell(r, 4).value)
ok += check("立项时间", "2025-03-28", ws.cell(r, 5).value)
ok += check("产品类别", src.get("O"), ws.cell(r, 6).value)
ok += check("管线类型", "研发阶段", ws.cell(r, 7).value)
ok += check("节点时间", src.get("F"), ws.cell(r, 9).value)
ok += check("米内网", src.get("V"), ws.cell(r, 10).value)
ok += check("中国利润", src.get("AB"), ws.cell(r, 11).value)
ok += check("总利润", src.get("AE"), ws.cell(r, 14).value)
ok += check("研发总投入", src.get("AG"), ws.cell(r, 15).value)
ok += check("投入产出比", src.get("AH"), ws.cell(r, 16).value)
ok += check("美国PIV", src.get("AK"), ws.cell(r, 19).value)
ok += check("是否需要PIV", src.get("AL"), ws.cell(r, 20).value)
ok += check("总体家数", src.get("AN"), ws.cell(r, 21).value)
ok += check("汇宇排位", src.get("AO"), ws.cell(r, 22).value)
ok += check("原研上市", src.get("AP"), ws.cell(r, 23).value)
ok += check("参比制剂", src.get("AU"), ws.cell(r, 25).value)
ok += check("PV状态", src.get("R"), ws.cell(r, 31).value)
ok += check("项目负责人", src.get("S"), ws.cell(r, 32).value)
ok += check("科室", src.get("T"), ws.cell(r, 33).value)
ok += check("一所反馈", src.get("AM"), ws.cell(r, 34).value)
ok += check("仿制药分类", src.get("AQ"), ws.cell(r, 38).value)
ok += check("国内基药", src.get("W"), ws.cell(r, 41).value)
ok += check("国内医保", src.get("X"), ws.cell(r, 42).value)
ok += check("赶得上集采", src.get("AV"), ws.cell(r, 44).value)
ok += check("制剂难度", src.get("Y"), ws.cell(r, 45).value)
ok += check("API难度", src.get("Z"), ws.cell(r, 46).value)
ok += check("排序", src.get("A"), ws.cell(r, 51).value)
print(f"F4研发阶段 CR287: {ok}/29"); total_ok += ok; total_all += 29

# ===== F5 已获批 SO053-A =====
src = SRC["原料药已获批 "]["rows"][3]
wb = openpyxl.load_workbook(os.path.join(D, "F5-原料药管线维护表单_已获批_补充_20260817.xlsx"))
ws = wb["数据"]; r = find_row(ws, 3, "SO053-A")
ok = 0
ok += check("管线类型", "已获批", ws.cell(r, 1).value)
ok += check("排序", src.get("A"), ws.cell(r, 2).value)
ok += check("产品名称", src.get("C"), ws.cell(r, 4).value)
ok += check("研发阶段", src.get("D"), ws.cell(r, 5).value)
ok += check("外购API质量", src.get("E"), ws.cell(r, 6).value)
ok += check("配合度", src.get("F"), ws.cell(r, 7).value)
ok += check("API厂家", src.get("G"), ws.cell(r, 8).value)
print(f"F5已获批 SO053-A: {ok}/7"); total_ok += ok; total_all += 7

# ===== F5 研发阶段 FD242-A =====
src = SRC["原料药、辅料研发阶段"]["rows"][3]
wb = openpyxl.load_workbook(os.path.join(D, "F5-原料药管线维护表单_研发阶段_补充_20260817.xlsx"))
ws = wb["数据"]; r = find_row(ws, 3, "FD242-A")
ok = 0
ok += check("排序", src.get("A"), ws.cell(r, 1).value)
ok += check("管线类型", "研发阶段", ws.cell(r, 2).value)
ok += check("制剂项目阶段", src.get("D"), ws.cell(r, 5).value)
ok += check("制剂研发顺序", src.get("E"), ws.cell(r, 6).value)
ok += check("负责人", src.get("G"), ws.cell(r, 8).value)
ok += check("科室", src.get("H"), ws.cell(r, 9).value)
ok += check("里程碑", src.get("I"), ws.cell(r, 10).value)
ok += check("原料药研发阶段", src.get("F"), ws.cell(r, 11).value)
ok += check("外购API质量", src.get("M"), ws.cell(r, 12).value)
ok += check("配合度", src.get("N"), ws.cell(r, 13).value)
ok += check("API厂家", src.get("O"), ws.cell(r, 14).value)
ok += check("状态一所", src.get("J"), ws.cell(r, 15).value)
ok += check("PV情况", src.get("K"), ws.cell(r, 16).value)
ok += check("技术难度", src.get("L"), ws.cell(r, 17).value)
print(f"F5研发阶段 FD242-A: {ok}/14"); total_ok += ok; total_all += 14

# ===== F5 待已申报 GO086-1-F-2 =====
src = SRC["原料药、辅料（待）已申报"]["rows"][5]
wb = openpyxl.load_workbook(os.path.join(D, "F5-原料药管线维护表单_待已申报_补充_20260817.xlsx"))
ws = wb["数据"]; r = find_row(ws, 3, "GO086-1-F-2")
ok = 0
ok += check("排序", src.get("A"), ws.cell(r, 1).value)
ok += check("管线类型", "（待）已申报", ws.cell(r, 2).value)
ok += check("产品名称", src.get("C"), ws.cell(r, 4).value)
ok += check("制剂项目阶段", src.get("D"), ws.cell(r, 5).value)
ok += check("制剂研发顺序", src.get("E"), ws.cell(r, 6).value)
ok += check("原料药项目阶段", src.get("F"), ws.cell(r, 7).value)
ok += check("负责人", src.get("G"), ws.cell(r, 9).value)
ok += check("科室", src.get("H"), ws.cell(r, 10).value)
ok += check("中国注册", src.get("I"), ws.cell(r, 12).value)
ok += check("美国注册", src.get("J"), ws.cell(r, 13).value)
ok += check("欧洲注册", src.get("K"), ws.cell(r, 14).value)
ok += check("外购API质量", src.get("O"), ws.cell(r, 15).value)
ok += check("配合度", src.get("P"), ws.cell(r, 16).value)
ok += check("API厂家", src.get("Q"), ws.cell(r, 17).value)
ok += check("状态一所", src.get("L"), ws.cell(r, 18).value)
ok += check("PV情况", src.get("M"), ws.cell(r, 19).value)
ok += check("技术难度", src.get("N"), ws.cell(r, 20).value)
ok += check("备注", src.get("R"), ws.cell(r, 21).value)
print(f"F5待已申报 GO086-1-F-2: {ok}/18"); total_ok += ok; total_all += 18

# ===== F3 抽查 =====
wb = openpyxl.load_workbook(os.path.join(D, "F3-预算使用表单_补充_20260817.xlsx"))
ws = wb["数据"]
wb2 = openpyxl.load_workbook(r"D:\project-PM\assets\项目2026年实际支出及项目累计至20260631实际支出数据.xlsx", data_only=True)
ws2 = wb2["项目支出情况"]
random.seed(1)
bad = 0
for _ in range(10):
    src_r = random.randint(2, 206)
    code = ws2.cell(src_r, 1).value
    if code is None:
        continue
    r = find_row(ws, 2, str(code).strip())
    if r is None:
        print(f"  X {code} 未找到"); bad += 1; continue
    if ws.cell(r, 3).value != "2026-06":
        print(f"  X {code} 月份错误"); bad += 1
    if abs(float(ws.cell(r, 4).value) - float(ws2.cell(src_r, 3).value)) > 0.001:
        print(f"  X {code} 金额错误"); bad += 1
print(f"F3 抽查10条: 异常 {bad}"); total_ok += (10 - bad); total_all += 10

# ===== F1 代码覆盖 =====
wb = openpyxl.load_workbook(os.path.join(D, "F1-项目主数据表_补充_20260817.xlsx"))
ws = wb["数据"]
codes_out = set(str(ws.cell(r, 1).value) for r in range(2, ws.max_row + 1) if ws.cell(r, 1).value)
src_codes = set()
for sheet, col, start in [("制剂已获批 ", "B", 2), ("制剂（待）已申报（整合）", "A", 3),
                          ("制剂研发阶段 ", "B", 3), ("原料药已获批 ", "B", 2),
                          ("原料药、辅料（待）已申报", "B", 4), ("原料药、辅料研发阶段", "B", 3)]:
    for rr in SRC[sheet]["rows"][start - 1:]:
        v = rr.get(col)
        if v and str(v).strip() not in ("N/A", "NA", "/", ""):
            src_codes.add(str(v).strip())
src_codes.discard("GO086（中美英加）/GO086-1（中英加）")
src_codes.add("GO086（中美英加）"); src_codes.add("GO086-1（中英加）")
missing = src_codes - codes_out
print(f"F1 代码覆盖: 源 {len(src_codes)}，输出 {len(codes_out)}，缺失 {len(missing)}")
if missing:
    print("  缺失:", sorted(missing))
total_ok += len(src_codes) - len(missing); total_all += len(src_codes)

print(f"\n===== 总校验: {total_ok}/{total_all} =====")
