# -*- coding: utf-8 -*-
"""覆盖2026年度财务并清空旧月度底单；默认只读预检。"""
from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from data.annual_finance import read_workbook
from db import engine

DEFAULT_SOURCE = ROOT.parents[1] / "assets" / "2026年1-9月一所各研究室研发项目预算执行汇总表.xlsx"


def show_plan(source: dict, preview: dict) -> None:
    print("来源：%s / 第二个sheet“%s”" % (source["filename"], source["sheet"]))
    print("SHA256：%s" % source["sourceHash"])
    print("截止月：%s；明细%s行；年度预算%.2f万元；年度支出%.2f万元" %
          (source["asOf"], len(source["rows"]), source["yearBudget"], source["spendAll"]))
    if preview["state"] == "already_applied":
        print("同一来源已执行，未修改数据；快照#%s，批次%s。" % (preview["snapshotId"], preview["batchId"]))
        return
    plan = preview["plan"]
    print("命中%s个项目；机动预算%.2f万元；非项目归集支出%.2f万元；拟清空月度%s行。" %
          (plan["matchedProjects"], plan["meta"]["otherBudget"], plan["meta"]["nonProj"],
           preview["monthlyCount"]))
    print("缺少源行、年度金额归零的在管项目：%s" % ("、".join(plan["withoutSource"]) or "无"))
    for code, patch in plan["updates"].items():
        old = preview["beforeProjects"][code]
        print("%s：年度预算%s→%s，年度支出%s→%s，累计支出%s→%s" %
              (code, old.get("yrB"), patch["yrB"], old.get("yrS"), patch["yrS"],
               old.get("totS"), patch["totS"]))
    print("未匹配源行（保留并归入机动）：")
    for row in plan["unmatched"]:
        print("第%s行 %s %s：预算%.2f，实际%.2f" %
              (row["row"], row["dept"], row["code"], row["budget"], row["spend"]))
    print("预检指纹：%s" % preview["fingerprint"])


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--excel", type=Path, default=DEFAULT_SOURCE)
    group.add_argument("--restore", type=int, help="本批整体恢复快照ID")
    parser.add_argument("--apply", action="store_true", help="实际写库；默认只预检")
    args = parser.parse_args(argv)
    actor = getpass.getuser()[:64]
    try:
        if args.restore is not None:
            preview = engine.restore_annual_finance(args.restore)
            print("整体恢复快照#%s：拟恢复月度%s行，项目财务、meta和覆盖层一并恢复。" %
                  (args.restore, preview["monthlyCount"]))
            if args.apply:
                result = engine.restore_annual_finance(
                    args.restore, expected_fingerprint=preview["fingerprint"], apply=True, actor=actor)
                print("整体恢复完成：%s；已留审计。" % result["state"])
            else:
                print("只读恢复预检，未写库。加--apply才执行。")
            return
        source = read_workbook(args.excel)
        preview = engine.refresh_annual_finance(source)
        show_plan(source, preview)
        if preview["state"] == "already_applied":
            return
        if not args.apply:
            print("只读预检，未写库、未保存档案。加--apply才执行覆盖和清空。")
            return
        result = engine.refresh_annual_finance(
            source, source_bytes=args.excel.read_bytes(), expected_fingerprint=preview["fingerprint"],
            apply=True, actor=actor)
        if result["state"] == "already_applied":
            show_plan(source, result)
            return
        print("覆盖完成：%s；快照#%s；来源档案#%s；批次%s。" %
              (result["state"], result["snapshotId"], result["sourceFileId"], result["batchId"]))
        rows = engine.fetch_dataset_rows_with_keys(("projects", "monthly", "meta"))
        meta = dict(rows.get("meta", [])).get("meta", {})
        print("回读：项目%s行，月度有效%s行；截止月%s；总预算%s；总支出%s；机动预算%s；非项目归集%s。" %
              (len(rows.get("projects", [])), len(rows.get("monthly", [])), meta.get("asOf"),
               meta.get("yearBudget"), meta.get("spendAll"), meta.get("otherBudget"), meta.get("nonProj")))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
