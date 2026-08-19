# -*- coding: utf-8 -*-
"""匹配主源文件的 API 项目阶段到 F1"""
import json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

# 读取主源文件的 API 项目
with open(r"D:\project-PM\_work\api_stages_from_main_source.json", encoding="utf-8") as f:
    source_stages = json.load(f)

# 读取 F1 的 API 项目列表
with open(r"D:\project-PM\_work\task_a_api_stages.json", encoding="utf-8") as f:
    f1_data = json.load(f)

f1_api_codes = set()
for m in f1_data["matched"]:
    f1_api_codes.add(m["code"])
for u in f1_data["unmatched"]:
    f1_api_codes.add(u["code"])

print(f"F1 API 项目数: {len(f1_api_codes)}")
print(f"主源文件 API 项目数: {len(source_stages)}")

# 匹配
matched = []
unmatched_source = []
for code, stage in source_stages.items():
    if code in f1_api_codes:
        matched.append({"code": code, "stage": stage})
    else:
        unmatched_source.append(code)

print(f"\n匹配成功: {len(matched)}")
print(f"主源文件有但 F1 无: {len(unmatched_source)}")

# 统计阶段分布
from collections import Counter
stage_counts = Counter(m["stage"] for m in matched)
print(f"\n匹配项目的阶段分布:")
for stage, count in stage_counts.most_common():
    print(f"  {stage}: {count} 个")

# 输出清单
print(f"\n{'='*70}")
print(f"原料药项目阶段（从主源文件提取，匹配 F1）")
print(f"{'='*70}")
print(f"{'项目代码':15s} | {'项目阶段'}")
print("-"*70)
for m in sorted(matched, key=lambda x: x["code"]):
    print(f"{m['code']:15s} | {m['stage']}")

# 保存
output = {
    "matched": matched,
    "unmatched_source": unmatched_source
}
with open(r"D:\project-PM\_work\api_stages_matched.json", "w", encoding="utf-8") as f:
    json.dump(output, f, ensure_ascii=False, indent=2)

print(f"\n\n已保存到: api_stages_matched.json")

# 检查阶段映射问题
print(f"\n\n⚠️ 注意：主源文件的'历史终止、暂停或暂缓'需要映射到 F1 的枚举选项")
print(f"F1 的原料药项目阶段选项：")
print(f"  待启动 / 工艺路线 / 技术转移 / 申报资料撰写及稳定性考察 / 注册审评 / 发补研究 / 已获批 / 暂缓 / 暂停 / 终止")
print(f"\n建议映射：")
print(f"  已获批 → 已获批")
print(f"  （待）已申报 → 申报资料撰写及稳定性考察 （或其他？需确认）")
print(f"  研发阶段 → 待启动 或 工艺路线 （需确认具体阶段）")
print(f"  历史终止、暂停或暂缓 → 暂缓 / 暂停 / 终止 （需确认具体是哪一个）")
