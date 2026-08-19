# -*- coding: utf-8 -*-
"""查看源数据结构与各 sheet 表头"""
import json

src = json.load(open(r"D:\project-PM\_work\source_full.json", encoding="utf-8"))
print("sheets:", list(src.keys()))
for name, sh in src.items():
    hdr = sh.get("headers") or sh.get("header") or []
    rows = sh.get("rows", [])
    print(f"--- {name}: {len(rows)} 行")
    if hdr:
        print("   headers:", json.dumps(hdr, ensure_ascii=False)[:400])
    if rows:
        first = rows[0]
        if isinstance(first, dict):
            cols = [k for k in first.keys()]
            print("   列字母:", json.dumps(cols, ensure_ascii=False)[:400])
