# -*- coding: utf-8 -*-
"""生成三份手动填写数据清单"""
import json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

# ====== Task A: 82 条制剂项目阶段 ======
stage_map = {
    "已获批": "已获批",
    "完成PV": "申报资料撰写及稳定性考察",
    "已完成PV": "申报资料撰写及稳定性考察",
    "处方工艺开发中": "处方工艺",
    "研发中": "处方工艺",
    "小试处方工艺开发": "处方工艺",
    "小试处方工艺开发研究": "处方工艺",
    "小试处方工艺研究": "处方工艺",
    "待启动": "待启动",
    "待有客户后启动": "待启动",
    "技术转移进行中": "技术转移",
    "技术转移阶段": "技术转移",
    "原料药审计": "处方工艺",
    "专业审评中": "注册审评",
}

rows = json.load(open(r"D:\project-PM\_work\f1_stage_state.json", encoding="utf-8"))
task_a = []
for r in rows:
    if r["type"] == "普通制剂" and r["old"] and not r["zj"]:
        new_val = stage_map.get(r["old"])
        if new_val:
            task_a.append({"code": r["code"], "old": r["old"], "new": new_val})

print(f"=" * 70)
print(f"Task A：F1 制剂项目阶段（82 条）")
print(f"=" * 70)
print(f"字段：制剂项目阶段 (selectField_msy1vtjj)")
print(f"说明：82 条普通制剂项目，按旧值映射到新枚举值")
print(f"\n{'项目代码':15s} | {'当前值（原料药阶段字段）':20s} | {'目标值（制剂阶段字段）'}")
print("-" * 70)
for t in sorted(task_a, key=lambda x: x["code"]):
    print(f"{t['code']:15s} | {t['old']:20s} | {t['new']}")

# 统计
from collections import Counter
c = Counter(t["new"] for t in task_a)
print(f"\n目标值分布：")
for k, v in c.most_common():
    print(f"  {k}: {v} 条")

# ====== Task B: 4 条 F4 获批日期 ======
print(f"\n\n{'=' * 70}")
print(f"Task B：F4 获批时间（4 条）")
print(f"=" * 70)
print(f"字段：中国获批时间 (numberField_msy31oce)")
print(f"      美国获批时间 (numberField_msy31ocf)")
print(f"      欧洲获批时间 (numberField_msy31ocg)")
print(f"说明：从市场阶段长文本中提取的明确获批日期，格式 YYYYMMDD")
print(f"\n{'项目代码':15s} | {'中国获批':12s} | {'美国获批':12s} | {'欧洲获批'}")
print("-" * 70)
task_b = [
    {"code": "TE069", "cn": 20241029, "us": None, "eu": 20240212},
    {"code": "AM059", "cn": 20241122, "us": None, "eu": None},
    {"code": "CY018", "cn": 20240820, "us": 20241219, "eu": None},
    {"code": "FL058", "cn": None, "us": 20260220, "eu": None},
]
for t in task_b:
    cn = str(t["cn"]) if t["cn"] else "—"
    us = str(t["us"]) if t["us"] else "—"
    eu = str(t["eu"]) if t["eu"] else "—"
    print(f"{t['code']:15s} | {cn:12s} | {us:12s} | {eu}")

print(f"\n另有 2 条需人工判断（文本模糊）：")
print(f"  AC051: 文本含 EOP 日期，非明确获批日期")
print(f"  MT002: 中国有两个获批日期（2ml 和 10ml 规格）")

# ====== Task C: 74 条注册分类 ======
print(f"\n\n{'=' * 70}")
print(f"Task C：F1 注册分类（74 条）")
print(f"=" * 70)
print(f"字段：注册分类 (textField_mss9egae)")
print(f"说明：从 F4 仿制药新注册分类字段复制")

task_c = json.load(open(r"D:\project-PM\_work\task_c_updates.json", encoding="utf-8"))
print(f"\n{'项目代码':15s} | {'目标值（注册分类）'}")
print("-" * 70)
for t in sorted(task_c, key=lambda x: x["code"]):
    val = t["f4_val"].replace("\n", " / ")[:60]
    print(f"{t['code']:15s} | {val}")

print(f"\n共 {len(task_c)} 条")

# 保存为 Excel 方便查看
try:
    import openpyxl
    wb = openpyxl.Workbook()

    # Task A
    ws_a = wb.active
    ws_a.title = "Task A 制剂项目阶段"
    ws_a.append(["项目代码", "当前值（原料药阶段）", "目标值（制剂阶段）"])
    for t in sorted(task_a, key=lambda x: x["code"]):
        ws_a.append([t["code"], t["old"], t["new"]])

    # Task B
    ws_b = wb.create_sheet("Task B F4获批时间")
    ws_b.append(["项目代码", "中国获批时间", "美国获批时间", "欧洲获批时间", "说明"])
    for t in task_b:
        ws_b.append([t["code"], t["cn"], t["us"], t["eu"], ""])
    ws_b.append(["AC051", "", "", "", "需人工判断：EOP日期"])
    ws_b.append(["MT002", "", "", "", "需人工判断：两个日期"])

    # Task C
    ws_c = wb.create_sheet("Task C 注册分类")
    ws_c.append(["项目代码", "目标值（注册分类）"])
    for t in sorted(task_c, key=lambda x: x["code"]):
        ws_c.append([t["code"], t["f4_val"]])

    out_path = r"D:\project-PM\_work\手动填写清单_20260818.xlsx"
    wb.save(out_path)
    print(f"\n\n已保存 Excel 清单：{out_path}")
except Exception as e:
    print(f"\n\nExcel 生成失败：{e}")
