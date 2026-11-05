# -*- coding: utf-8 -*-
"""人效比首次装载：默认只读预演，--apply才写入空底单。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from config import MYSQL
from data import staff_efficiency as staff
from data.datasets import patch_errors
from db import engine


def prepare(path: Path) -> dict:
    source = staff.read_workbook(path)
    for row in source["projects"]:
        patch = {k: row[k] for k in ("stageFactor", "difficultyFactor", "workloadFactor", "formulationPeople",
                                    "qualityPeople", "projectTotal", "remark")}
        errors = patch_errors(staff.PROJECTS, patch, previous=row)
        if errors:
            raise ValueError(f"{row['sourceCode']} 字段校验失败：{errors}")
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=staff.DEFAULT_SOURCE)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    source = prepare(args.source)
    masters = engine.fetch_dataset_rows_with_keys(("projects",)).get("projects", [])
    codes = {r["code"] for _key, r in masters if r.get("code")}
    unmatched = [r["sourceCode"] for r in source["projects"] if not staff.resolve_codes(r["sourceCode"], codes)]
    result = {"state": "dry_run", "target": {k: MYSQL[k] for k in ("host", "port", "db")},
              "source": source["source"], "departments": len(source["depts"]) - 1,
              "projects": len(source["projects"]), "masterProjects": len(codes),
              "matchedProjects": len(source["projects"]) - len(unmatched), "unmatchedCodes": unmatched,
              "missingPeople": [r["sourceCode"] for r in source["projects"] if
                                r["formulationPeople"] is None or r["qualityPeople"] is None],
              "summary": staff.summarize(source["depts"], source["projects"], "all")}
    if args.apply:
        result.update(engine.initialize_staff_efficiency(source))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
