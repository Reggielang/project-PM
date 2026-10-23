# -*- coding: utf-8 -*-
"""年度财务源表：真实控制合计、归集、零值和清空前预检。"""
from pathlib import Path

import pytest
from openpyxl import Workbook

from data.annual_finance import read_workbook, prepare


SOURCE = next((Path(__file__).resolve().parents[3] / "assets").glob("*1-9*.xlsx"))


def workbook(tmp_path, rows, total=None):
    w = Workbook()
    w.active.title = "不要读取此表"
    w.active.append(["错误口径", 999999])
    s = w.create_sheet("1-9月预算执行")
    s.append(["2026年1-9月一所各研究室研发项目预算执行汇总表（单位：万元）"])
    s.append(["科室", "项目", "年度预算", "1-9月实际"])
    for row in rows:
        s.append(row)
    s.append(["合计", None, *(total or (sum(r[2] for r in rows), sum(r[3] for r in rows)))])
    path = tmp_path / "source.xlsx"
    w.save(path)
    return path


def test_real_second_sheet_reconciles():
    source = read_workbook(SOURCE)
    assert source["sheet"] == "1-9月预算执行"
    assert source["asOf"] == "2026-09"
    assert len(source["rows"]) == 192
    assert source["yearBudget"] == 17746.50
    assert source["spendAll"] == 10692.48
    assert source["sourceHash"] == "d19b06f427273c1a9279dadddcbca11ce73f7afbf6ecd5733639236324619819"


def test_mismatched_control_total_is_rejected(tmp_path):
    path = workbook(tmp_path, [["一室", "A", 0, -2.54]], total=(1, -2.54))
    with pytest.raises(ValueError, match="合计"):
        read_workbook(path)


@pytest.mark.parametrize("bad", [None, "不是金额", True, "=1+1"])
def test_missing_or_invalid_money_is_not_silently_zero(tmp_path, bad):
    path = workbook(tmp_path, [["一室", "A", 0, 1]])
    from openpyxl import load_workbook
    w = load_workbook(path)
    w.worksheets[1]["D3"] = bad
    w.save(path)
    with pytest.raises(ValueError, match="第3行"):
        read_workbook(path)


def test_codes_are_claimed_once_and_missing_projects_are_zeroed(tmp_path):
    path = workbook(tmp_path, [
        ["一室", "CA288", 431, 76.73],
        ["一室", "CR287", 373.8, 40.88],
        ["一室", "MT002-2", 7.7, 9.61],
        ["一室", "MT002-3", 54.2, 63.45],
        ["一室", "HY-1024", 0, 56.25],
        ["二室", "HY-1024", 172, 0],
        ["一室", "FC181-2024ZYD0319-自筹", 128.4, 320.89],
        ["一室", "MD1240", 61, 0],
        ["一室", "FU021", 0, -2.54],
    ])
    projects = [{"code": c, "yrB": 999, "yrS": 999, "pre": 100, "totB": 2000, "name": "保留"}
                for c in ["CR287/CA288", "MT002-2/3", "MT002-3", "HY-1024", "FC181"]]
    plan = prepare(projects, read_workbook(path))
    updates = plan["updates"]
    assert updates["CR287/CA288"]["yrS"] == 117.61
    assert updates["MT002-2/3"]["yrS"] == 9.61
    assert updates["MT002-3"]["yrS"] == 63.45
    assert updates["HY-1024"]["yrB"] == 172
    assert updates["HY-1024"]["yrS"] == 56.25
    assert updates["FC181"]["yrB"] == updates["FC181"]["yrS"] == 0
    assert updates["FC181"]["totS"] == 100
    assert set(updates["FC181"]) == {"yrB", "yrS", "totS", "yrBelong"}
    assert plan["withoutSource"] == ["FC181"]
    assert plan["meta"]["nonProj"] == 318.35
    assert plan["meta"]["otherBudget"] == 189.4
    assert plan["meta"]["spendAll"] == 565.27
    assert plan["baseline"]["amounts"]["FC181"] == 0
    assert len(plan["unmatched"]) == 3
