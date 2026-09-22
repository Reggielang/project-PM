# -*- coding: utf-8 -*-
"""把派生底单里的项目级字段，统一成项目主数据里的那一份。

年度目标 / 进度计划 / 风险各自存了一份 owner、name、big、sub——它们是**派生列**，
唯一真源是 ``projects``，存一份只是为了导出底单时顺带带出来方便看。

但改项目只写 projects 一张表，不级联。实测漂了两类：

* 2026-09-20  PA280-A 的负责人改成刘慕华之后，项目详情弹窗显示刘慕华，滞后清单还是
  刘劲菲。人员效率页按 ``goals.owner`` 归属，旧名字意味着这些目标一直算在前一个
  负责人头上。
* 2026-09-22  AV319 的项目名在年度目标里是「AV319-AVACINCAPTAD PEGOL SODIUM玻璃体内
  注射液」、在项目主数据里是「VACINCAPTAD…」——下钻列表和详情弹窗读的是两份数据，
  同一个项目显示成两个名字。另有 24 行的大类 / 子类是项目建好之后才补的，派生表里
  还停在空值上，按子类筛选一个都筛不出来。

**跟哪几个字段由 data/projects.py 的 DERIVED_FROM_PROJECT 定**，那里同时写着两个刻意的
例外（nodes.owner 是节点负责人、dept 可以跨科室）。这张表随首屏下发给前端，
``static/bridge-ui.js`` 的 ``syncFromProjects`` 在每次载入时按它归一——那边管页面、
统计和导出，这里管库里已经写歪的行。规则只有一份，不用两处对着改。

默认只看不写。确认无误后加 --commit，覆盖前自动存快照，回退用 restore_snapshot.py。

    python scripts/sync_derived_from_projects.py
    python scripts/sync_derived_from_projects.py --commit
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

from data.projects import DERIVED_FROM_PROJECT            # noqa: E402
from db import engine                                     # noqa: E402

SOURCE = "projects"
DERIVED = tuple(DERIVED_FROM_PROJECT)


def master_index(projects: list[tuple[str, dict]]) -> dict[str, dict]:
    """项目代码 → 项目主数据那一行。"""
    return {str(row["code"]): row for _key, row in projects if row.get("code")}


def patches_for(name: str, rows: list[tuple[str, dict]],
                master: dict[str, dict]) -> dict[str, dict]:
    """算这张表要改哪几行；查不到项目的行原样留着。

    主数据自己是空的那个字段跳过——拿空值去盖派生表里已有的内容是净损失。
    """
    patches: dict[str, dict] = {}
    for key, row in rows:
        source = master.get(str(row.get("code"))) if row.get("code") else None
        if not source:
            continue
        patch = {field: source[field]
                 for field in DERIVED_FROM_PROJECT[name]
                 if source.get(field) not in (None, "") and row.get(field) != source[field]}
        if patch:
            patches[key] = patch
    return patches


def main() -> int:
    parser = argparse.ArgumentParser(description="派生底单的项目级字段对齐项目主数据")
    parser.add_argument("--commit", action="store_true", help="真的写库")
    args = parser.parse_args()

    grouped = engine.fetch_dataset_rows_with_keys((SOURCE,) + DERIVED)
    master = master_index(grouped.get(SOURCE, []))
    print(f"项目主数据 {len(master)} 个项目；跟随的字段 " +
          "、".join(f"{n}({'/'.join(f)})" for n, f in DERIVED_FROM_PROJECT.items()) + "\n")

    plans = {name: patches_for(name, grouped.get(name, []), master) for name in DERIVED}
    total = sum(len(p) for p in plans.values())

    print(f"{'底单':<8}{'总行数':>8}{'要改':>6}")
    for name in DERIVED:
        print(f"{name:<8}{len(grouped.get(name, [])):>8}{len(plans[name]):>6}")
    print(f"{'合计':<8}{'':>8}{total:>6}")

    if total:
        before = {name: dict(grouped.get(name, [])) for name in DERIVED}
        print(f"\n{'底单':<8}{'项目':<20}{'字段':<7}{'旧':<34}→ 新")
        for name in DERIVED:
            for key, patch in sorted(plans[name].items()):
                row = before[name][key]
                for field, value in sorted(patch.items()):
                    old = row.get(field)
                    old = "(空)" if old in (None, "") else str(old)
                    print(f"{name:<8}{str(row.get('code')):<20}{field:<7}{old[:32]:<34}→ {str(value)[:32]}")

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
            "snapshot", f"派生列对齐前快照_{name}.json", dataset=name,
            content_text=snapshot, content_xlsx=None, row_count=len(rows),
            created_by="sync-derived", created_by_name="派生列对齐脚本",
            content_hash=hashlib.sha256(snapshot.encode("utf-8")).hexdigest(),
        )
    print("\n已存覆盖前快照（回退用 restore_snapshot.py --list 找它）")

    written = {name: engine.merge_payload_fields(name, plans[name], "sync-derived")
               for name in DERIVED if plans[name]}
    print("已写入：" + "、".join(f"{name} {n} 行" for name, n in written.items()))

    # 回读复算：还要改的行必须是 0，不然就是没写进去。
    again = engine.fetch_dataset_rows_with_keys((SOURCE,) + DERIVED)
    master = master_index(again.get(SOURCE, []))
    left = {name: patches_for(name, again.get(name, []), master) for name in DERIVED}
    remaining = sum(len(p) for p in left.values())
    print(f"回读复算：还要改的 {remaining} 行（应为 0）")
    return 1 if remaining else 0


if __name__ == "__main__":
    raise SystemExit(main())
