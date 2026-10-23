# -*- coding: utf-8 -*-
"""月度投入 → 项目支出的加和。

这一层错了不会报错，只会让每个人看到的金额都少一截，所以用例盯的是口径本身：
哪些月份算进年度、期初怎么进累计、合并代码怎么摊、挂不上项目的钱有没有被吞掉。
"""
from __future__ import annotations

from data import spend


def test_year_spend_sums_the_months_of_that_year():
    projects = [{"code": "LU172", "pre": 240.28, "totB": 1867.58}]
    monthly = [
        {"code": "LU172", "ym": "2026-07", "amt": 801.72},
        {"code": "LU172", "ym": "2026-08", "amt": 10.39},
    ]
    out = spend.recompute(projects, monthly)
    assert out["year"] == "2026"
    assert out["updates"]["LU172"]["yrS"] == 812.11
    # 项目累计 = 上年结转 + 本年各月
    assert out["updates"]["LU172"]["totS"] == 1052.39


def test_previous_year_counts_into_the_running_total_but_not_this_year():
    projects = [{"code": "A", "pre": 0}]
    monthly = [
        {"code": "A", "ym": "2025-12", "amt": 100},
        {"code": "A", "ym": "2026-01", "amt": 20},
    ]
    out = spend.recompute(projects, monthly)
    assert out["updates"]["A"]["yrS"] == 20, "年度支出只看本年度"
    assert out["updates"]["A"]["totS"] == 120, "项目累计要把往年的也算上"


def test_merged_project_code_takes_both_cost_codes():
    """项目主数据把两个立项合成 CR287/CA288，月度底单按财务的代码分开记。

    不摊的话这个项目的支出永远是空的——页面上看就是「这个项目没花钱」。
    """
    projects = [{"code": "CR287/CA288", "pre": 50.19}]
    monthly = [
        {"code": "CR287", "ym": "2026-08", "amt": 40.48},
        {"code": "CA288", "ym": "2026-08", "amt": 70.47},
    ]
    out = spend.recompute(projects, monthly)
    assert out["updates"]["CR287/CA288"]["yrS"] == 110.95
    assert out["updates"]["CR287/CA288"]["totS"] == 161.14



def test_independent_mt002_subproject_takes_its_own_cost_before_merged_project():
    projects = [{"code": "MT002-2/3", "pre": 0}, {"code": "MT002-3", "pre": 0}]
    monthly = [
        {"code": "MT002-2", "ym": "2026-09", "amt": 9.61},
        {"code": "MT002-3", "ym": "2026-09", "amt": 63.45},
    ]
    for ordered_projects in (projects, list(reversed(projects))):
        out = spend.recompute(ordered_projects, monthly)
        assert out["updates"]["MT002-2/3"]["yrS"] == 9.61
        assert out["updates"]["MT002-2/3"]["totS"] == 9.61
        assert out["updates"]["MT002-3"]["yrS"] == 63.45
        assert out["updates"]["MT002-3"]["totS"] == 63.45
        project_sum = round(sum(row["yrS"] for row in out["updates"].values()), 2)
        assert project_sum == out["meta"]["spendProj"] == out["meta"]["spendAll"] == 73.06
        assert out["meta"]["nonProj"] == 0
        assert out["report"]["orphans"] == []


def test_independent_ca288_project_takes_its_own_cost_before_merged_project():
    projects = [{"code": "CR287/CA288", "pre": 0}, {"code": "CA288", "pre": 0}]
    monthly = [
        {"code": "CR287", "ym": "2026-09", "amt": 40.48},
        {"code": "CA288", "ym": "2026-09", "amt": 70.47},
    ]
    for ordered_projects in (projects, list(reversed(projects))):
        out = spend.recompute(ordered_projects, monthly)
        assert out["updates"]["CR287/CA288"]["yrS"] == 40.48
        assert out["updates"]["CR287/CA288"]["totS"] == 40.48
        assert out["updates"]["CA288"]["yrS"] == 70.47
        assert out["updates"]["CA288"]["totS"] == 70.47
        project_sum = round(sum(row["yrS"] for row in out["updates"].values()), 2)
        assert project_sum == out["meta"]["spendProj"] == out["meta"]["spendAll"] == 110.95
        assert out["meta"]["nonProj"] == 0
        assert out["report"]["orphans"] == []

def test_missing_opening_balance_counts_as_zero():
    out = spend.recompute([{"code": "A"}], [{"code": "A", "ym": "2026-08", "amt": 5}])
    assert out["updates"]["A"]["totS"] == 5


def test_the_rate_is_not_part_of_the_write_back():
    """立项预算使用率不在加和写回的范围里。

    它是「累计支出 ÷ 立项总预算」，分母 totB 在可写白名单里、随时能被改。
    加和写回它的话，改了分母不会触发重算，库里就留下一个和当前 totS/totB
    对不上的数——而页面、导出、AI 明细段都照着那个数报。现在它在每个读取点现算。
    """
    projects = [{"code": "LU172", "pre": 240.28, "totB": 1867.58}]
    out = spend.recompute(projects, [{"code": "LU172", "ym": "2026-08", "amt": 10.39}])
    assert set(out["updates"]["LU172"]) == {"yrS", "totS"}
    assert "totR" not in out["updates"]["LU172"]
    assert spend.SPEND_FIELDS == ("yrS", "totS")


def test_a_stale_rate_on_the_row_is_never_carried_forward():
    """行上存着的旧比率不会被原样带回去。

    改之前是 `rate = ... if budget else project.get("totR")`：没有立项总预算时
    保留旧值，于是一个预算被清空的项目会永远顶着它当年算出来的比率。
    """
    projects = [{"code": "A", "totB": None, "totR": 42}]
    out = spend.recompute(projects, [{"code": "A", "ym": "2026-08", "amt": 5}])
    assert "totR" not in out["updates"]["A"]
    assert 42 not in out["updates"]["A"].values()


def test_codes_with_no_project_are_reported():
    """挂不到项目上的成本代码：这些钱不会出现在任何一张页面上。"""
    projects = [{"code": "A"}]
    monthly = [
        {"code": "A", "ym": "2026-08", "amt": 1},
        {"code": "一所立项非引进", "ym": "2026-08", "amt": 80.1},
    ]
    out = spend.recompute(projects, monthly)
    assert out["report"]["orphans"] == ["一所立项非引进"]
    assert out["report"]["orphanAmount"] == 80.1


def test_projects_without_any_month_are_reported():
    out = spend.recompute([{"code": "AM059-A"}], [{"code": "X", "ym": "2026-08", "amt": 1}])
    assert out["report"]["withoutMonth"] == ["AM059-A"]
    assert "AM059-A" not in out["updates"], "没有月度数据就别动它，不能写成 0"


def test_unchanged_projects_are_not_rewritten():
    """算出来和库里一样就不写——每写一次行版本号 +1，会把别人的编辑弹窗顶成 409。"""
    projects = [{"code": "A", "pre": 0, "yrS": 5.0, "totS": 5.0, "totR": None}]
    out = spend.recompute(projects, [{"code": "A", "ym": "2026-08", "amt": 5}])
    assert out["updates"] == {}


def test_rows_without_an_amount_are_skipped():
    projects = [{"code": "A", "pre": 0}]
    monthly = [
        {"code": "A", "ym": "2026-08", "amt": None},
        {"code": "A", "ym": "2026-09", "amt": 3},
    ]
    out = spend.recompute(projects, monthly)
    assert out["updates"]["A"]["yrS"] == 3
