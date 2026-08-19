# -*- coding: utf-8 -*-
"""各 sheet 全部列并集 + 阶段相关列取值分布"""
import json, collections

src = json.load(open(r"D:\project-PM\_work\source_full.json", encoding="utf-8"))

STAGE_COLS = {
    "制剂已获批 ": ["I"],
    "制剂（待）已申报（整合）": ["T", "H"],
    "制剂研发阶段 ": ["Q", "U"],
    "原料药已获批 ": ["D"],
    "原料药、辅料（待）已申报": ["F", "L", "G"],
    "原料药、辅料研发阶段": ["D", "F", "J"],
}
for name, sh in src.items():
    rows = sh.get("rows", [])
    allcols = set()
    for r in rows:
        if isinstance(r, dict):
            allcols |= set(r.keys())
    print(f"--- {name}: {len(rows)} 行, 列并集({len(allcols)}): {sorted(allcols)}")
    sc = STAGE_COLS.get(name, [])
    for col in sc:
        cnt = collections.Counter()
        for r in rows:
            v = r.get(col)
            if v not in (None, "", "N/A", "NA", "/"):
                cnt[str(v)] += 1
        if cnt:
            print(f"    列{col}: {len(cnt)}种 -> {dict(cnt.most_common(15))}")
