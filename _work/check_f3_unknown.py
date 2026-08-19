# -*- coding: utf-8 -*-
"""88 个未知支出代码归因：查历史 sheet + 全表模糊匹配"""
import json, openpyxl

SRC = json.load(open(r"D:\project-PM\_work\source_full.json", encoding="utf-8"))

# 支出文件未知代码（从上一脚本结果手工整理）
unknown = ["AD227","AP308","AR103","AR318","AR318-A","BU342","BU342-A","CDMO前期评估项目",
"CDP-111","CO321","CO321-A","CV279","CY062","DE309","DO016","EL266","EP329","EP329-A",
"ES334","ET142-1","ET305","FL058-1","FO325","FO336","GO086","GO086-1","HE341","HY-0001-Plan A-X1",
"HY-0002a-X1","HY-0003","HY-1009","HY-1010","HY-1015","HY-1019","HY-1023-A","HY-1027","HY-1028",
"HY-1031","HY-1032","HY-1033","HY-1034","IM333","IM333-A","IN340","IX239","LBTD-CDMO-2412（注射用芦比替定）",
"LE290","LE335","MDSY-1240","MI316","MI316-1","ML141","ML141C","MO292","OA153","OC034-1","OL337",
"PA023-1","PA312","PA312-A","PE003-1","PE327","PE332","PE332-1","RI313","RejuvaNAD+ (NAD+ Lyophilized Powder for IV Infusion)",
"SE322-A","ST324","TE326","TR330","TY-9591","VA246","VU328","VU328-A","WT2201","WT2202","WT2203",
"WT2205","WT2206","ZI331","ZO014","一所知识产权非引进","一所立项非引进","合计","吉西他滨注射液RIC266",
"氟维司群注射液RIC446","注射用QP-6211","紫杉醇注射液RIC452"]

# 1) 历史 sheet 扫描（所有列）
hist_found = set()
hist_by_code = {}
for sheet in SRC:
    if "历史" not in sheet:
        continue
    for i, rr in enumerate(SRC[sheet]["rows"]):
        for col, v in rr.items():
            if v and str(v).strip() in unknown:
                hist_found.add(str(v).strip())
                hist_by_code.setdefault(str(v).strip(), []).append(f"{sheet}@{col}{i+2}")

# 2) 全表模糊匹配（代码前缀）
def scan_all_sheets(prefix, sheets=None):
    hits = []
    for sheet in (sheets or SRC):
        for i, rr in enumerate(SRC[sheet]["rows"]):
            for col, v in rr.items():
                if v and prefix in str(v):
                    hits.append(f"{sheet} {col}行{i+2}: {str(v)[:60]}")
    return hits

print("=== 1) 历史 sheet 中的未知代码 ===")
for c in sorted(hist_found):
    print(f"  {c} <- {hist_by_code[c][:3]}")

print(f"\n=== 2) 未在历史 sheet 的代码逐一模糊检索 ===")
not_hist = [c for c in unknown if c not in hist_found]
for c in sorted(not_hist):
    hits = scan_all_sheets(c[:6] if len(c) >= 6 else c)
    if hits:
        print(f"  {c}:")
        for h in hits[:4]:
            print(f"      {h}")
    else:
        print(f"  {c}: 源文件完全无匹配")

print(f"\n统计: 未知共 {len(unknown)}，历史sheet命中 {len(hist_found)}，剩余 {len(not_hist)}")
