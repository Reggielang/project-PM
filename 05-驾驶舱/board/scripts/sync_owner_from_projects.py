# -*- coding: utf-8 -*-
"""把年度目标 / 进度计划 / 风险底单里的负责人，统一成项目主数据里的那个。

负责人这个字段由**项目主数据**维护，唯一真源是 ``projects.owner``。另外三张底单里的
owner 是派生列——导出底单时顺带带一个出来方便看，值取自项目主数据。

但改项目负责人只写 projects 一张表，不级联。2026-09-20 实测：PA280-A 的负责人改成
刘慕华之后，项目详情弹窗显示刘慕华，项目进度页的滞后清单还是刘劲菲。影响不止于看着
别扭——人员效率页是按 ``goals.owner`` 归属的（board.html 的 ``perPerson[g.owner]``），
旧名字意味着这些目标一直算在前一个负责人头上。

``static/bridge-ui.js`` 的 ``syncOwnerFromProjects`` 是同一套规则的另一半：那边在每次
载入时归一，管的是页面、统计和导出；这里管的是库里已经写歪的行。改一处要改两处。

**只动这三张表的 owner，不要顺手推广：**

* ``nodes.owner`` 是**节点**负责人，不是项目负责人。库里有「临床部」「张瑜（项目经理）」
  「张西彪（Excel记刘慕华）」这种值，按项目覆盖会把真信息抹掉（实测 95 行会被改）。
* ``dept`` 不动。目标可以跨科室（GO086-1 的 goals/risks 写「化学研究一室、二室」），
  项目主数据只记牵头科室。

默认只看不写。确认无误后加 --commit，覆盖前自动存快照，回退用 restore_snapshot.py。

    python scripts/sync_owner_from_projects.py
    python scripts/sync_owner_from_projects.py --commit
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# 只在直接跑这个脚本时接管输出：规则要被 tests/ 引进来跑，
# 导入的时候把 stdout 换掉会把 pytest 的捕获弄坏。
if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from db import engine                                     # noqa: E402

SOURCE = "projects"
# 派生表：owner 跟着项目主数据走。nodes 不在这里，那是节点负责人。
DERIVED = ("goals", "tasks", "risks")


def owner_index(projects: list[tuple[str, dict]]) -> dict[str, str]:
    """项目代码 → 负责人。项目自己没填负责人的不进表，免得拿空值去覆盖。"""
    index: dict[str, str] = {}
    for _key, row in projects:
        code, owner = row.get("code"), row.get("owner")
        if code and owner:
            index[str(code)] = str(owner)
    return index


def patches_for(rows: list[tuple[str, dict]], owners: dict[str, str]) -> dict[str, dict]:
    """算这张表要改哪几行；查不到项目的行原样留着。"""
    patches: dict[str, dict] = {}
    for key, row in rows:
        code = row.get("code")
        owner = owners.get(str(code)) if code else None
        if owner and row.get("owner") != owner:
            patches[key] = {"owner": owner}
    return patches


def main() -> int:
    parser = argparse.ArgumentParser(description="派生底单的负责人对齐项目主数据")
    parser.add_argument("--commit", action="store_true", help="真的写库")
    args = parser.parse_args()

    grouped = engine.fetch_dataset_rows_with_keys((SOURCE,) + DERIVED)
    owners = owner_index(grouped.get(SOURCE, []))
    print(f"项目主数据里有负责人的项目 {len(owners)} 个\n")

    plans = {name: patches_for(grouped.get(name, []), owners) for name in DERIVED}
    total = sum(len(p) for p in plans.values())

    print(f"{'底单':<8}{'总行数':>8}{'要改':>6}")
    for name in DERIVED:
        print(f"{name:<8}{len(grouped.get(name, [])):>8}{len(plans[name]):>6}")
    print(f"{'合计':<8}{'':>8}{total:>6}")

    if total:
        before = {name: dict(grouped.get(name, [])) for name in DERIVED}
        print(f"\n{'底单':<8}{'行':<26}{'项目':<20}{'旧':<10}→ 新")
        for name in DERIVED:
            for key, patch in sorted(plans[name].items()):
                row = before[name][key]
                print(f"{name:<8}{key:<26}{str(row.get('code')):<20}"
                      f"{str(row.get('owner')):<10}→ {patch['owner']}")

    if not total:
        print("\n没有要改的，各表的负责人都和项目主数据一致。")
        return 0
    if not args.commit:
        print("\n只看不写。确认无误后加 --commit。")
        return 0

    for name in DERIVED:
        if not plans[name]:
            continue
        rows = [row for _key, row in grouped.get(name, [])]
        snapshot = json.dumps(rows, ensure_ascii=False)
        engine.save_file(
            "snapshot", f"负责人对齐前快照_{name}.json", dataset=name,
            content_text=snapshot, content_xlsx=None, row_count=len(rows),
            created_by="sync-owner", created_by_name="负责人对齐脚本",
            content_hash=hashlib.sha256(snapshot.encode("utf-8")).hexdigest(),
        )
    print("\n已存覆盖前快照（回退用 restore_snapshot.py --list 找它）")

    written = {name: engine.merge_payload_fields(name, plans[name], "sync-owner")
               for name in DERIVED if plans[name]}
    print("已写入：" + "、".join(f"{name} {n} 行" for name, n in written.items()))

    # 回读复算：还要改的行必须是 0，不然就是没写进去。
    again = engine.fetch_dataset_rows_with_keys((SOURCE,) + DERIVED)
    owners = owner_index(again.get(SOURCE, []))
    left = {name: patches_for(again.get(name, []), owners) for name in DERIVED}
    remaining = sum(len(p) for p in left.values())
    print(f"回读复算：还要改的 {remaining} 行（应为 0）")
    return 1 if remaining else 0


if __name__ == "__main__":
    raise SystemExit(main())
