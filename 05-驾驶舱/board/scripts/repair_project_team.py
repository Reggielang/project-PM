# -*- coding: utf-8 -*-
"""核对项目团队派生列；默认只读，--commit 才校正。

    python scripts/repair_project_team.py
    python scripts/repair_project_team.py --commit
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data.projects import with_team  # noqa: E402
from db import engine  # noqa: E402


DATASET = "projects"
ACTOR = "repair-project-team"


def find_differences(rows, overlays):
    """按当前有效人员字段计算，保留版本号供写入时防并发覆盖。"""
    differences = []
    for key, stored, version in rows:
        overlay = overlays.get(key) or {}
        effective = {**stored, **overlay}
        expected = with_team(effective)
        patch = {
            field: expected[field]
            for field in ("team", "teamN")
            if effective.get(field) != expected[field] or stored.get(field) != expected[field]
        }
        if patch:
            differences.append((key, effective, patch, version))
    return differences


def current_rows():
    rows = engine.fetch_dataset_rows_with_versions((DATASET,)).get(DATASET, [])
    overlays = engine.fetch_row_edits().get(DATASET, {})
    return rows, overlays


def main(argv=None):
    parser = argparse.ArgumentParser(description="核对并校正项目团队派生列")
    parser.add_argument("--commit", action="store_true", help="留快照并写入差异行")
    args = parser.parse_args(argv)

    rows, overlays = current_rows()
    differences = find_differences(rows, overlays)
    print(f"项目 {len(rows)} 行；team/teamN 不一致 {len(differences)} 行")
    for key, effective, patch, _version in differences:
        print(f"{key}: owner={effective.get('owner')!r} tech={effective.get('tech')!r} "
              f"qa={effective.get('qa')!r} pharm={effective.get('pharm')!r}")
        for field, value in patch.items():
            print(f"  {field}: {effective.get(field)!r} -> {value!r}")

    if not differences:
        return 0
    if not args.commit:
        print("只看不写；确认后加 --commit。")
        return 0

    snapshot = json.dumps([row for _key, row, _version in rows], ensure_ascii=False)
    engine.save_file(
        "snapshot", "项目团队校正前快照_projects.json", dataset=DATASET,
        content_text=snapshot, content_xlsx=None, row_count=len(rows),
        created_by=ACTOR, created_by_name="项目团队校正脚本",
        content_hash=hashlib.sha256(snapshot.encode("utf-8")).hexdigest(),
    )
    changes = [
        {"dataset": DATASET, "rowKey": key, "patch": patch, "version": version}
        for key, _effective, patch, version in differences
    ]
    try:
        engine.apply_row_edits(changes, actor=ACTOR, actor_name="项目团队校正脚本")
    except engine.RowVersionConflict as exc:
        print(f"项目 {exc.row_key} 已被他人修改，本轮全部未写入；重新预检后再执行。")
        return 1

    remaining = find_differences(*current_rows())
    print(f"已校正 {len(changes)} 行；回读剩余差异 {len(remaining)} 行")
    return 1 if remaining else 0


if __name__ == "__main__":
    raise SystemExit(main())
