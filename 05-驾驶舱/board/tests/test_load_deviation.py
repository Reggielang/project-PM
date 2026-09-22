# -*- coding: utf-8 -*-
"""纠偏措施底单的导入：三处脏数据的归一，以及两行并一个项目时的合并。

源表是人手填的月度表，同一列里混着好几种写法。这一层错了不会报错：日期认错变成空，
进度少乘 100 变成「1%」，都只是页面上一个不起眼的数字。
"""
from __future__ import annotations

import datetime

import pytest

from data import projects as project_rules
from scripts.load_deviation import as_due, as_pct, fold, plan, text


# ---------- 1. 空值与 datetime ----------

@pytest.mark.parametrize("value, expected", [
    ("/", ""),                                  # 源表用 / 表示「没有」
    ("  某段措施  ", "某段措施"),
    (None, ""),
    (datetime.datetime(2026, 8, 31), "2026-08-31"),
])
def test_slash_means_empty_not_a_value(value, expected):
    """不清掉的话，页面上会出现一栏「内江基地措施：/」——看着像填了，其实没填。"""
    assert text(value) == expected


# ---------- 2. 预计完成时间：一列三种写法 ----------

@pytest.mark.parametrize("value, due, raw", [
    ("2026.09.30", "2026-09-30", ""),
    ("2026-09-30", "2026-09-30", ""),
    (datetime.datetime(2026, 8, 31), "2026-08-31", ""),     # Excel 存成真 datetime 的那几行
    ("2026年9月30日", "2026-09-30", ""),
    # 文字写法：原样留着，不猜日子
    ("已完成", "", "已完成"),
    ("持续进行", "", "持续进行"),
    ("", "", ""), ("/", "", ""), (None, "", ""),
])
def test_dates_and_words_go_to_different_fields(value, due, raw):
    assert as_due(value) == (due, raw)


def test_a_date_that_does_not_exist_is_kept_as_text():
    """2026.02.30 格式像日期、日子不存在。四舍五入到月底就是编了一个不存在的承诺。"""
    assert as_due("2026.02.30") == ("", "2026.02.30")


# ---------- 3. 完成进度条：0–1 的小数 ----------

@pytest.mark.parametrize("value, expected", [
    (0, 0.0), (0.1, 10.0), (0.2, 20.0), (0.3, 30.0), (0.6, 60.0), (1, 100.0),
    ("0.1", 10.0),
    (None, None), ("", None), ("/", None), ("待定", None),
])
def test_fractions_become_percentages(value, expected):
    """源表实测就这 6 种取值。不乘 100 的话，页面上 0.1 的进度条画出来是 0.1%。"""
    assert as_pct(value) == expected


def test_a_value_above_one_is_not_multiplied():
    """哪天源表把这一列改成百分数（填 30 而不是 0.3），再乘 100 就是 3000%。

    比「少乘了」更糟：进度条会顶格，看着像已完成。
    """
    assert as_pct(30) == 30.0
    assert as_pct(100) == 100.0


# ---------- 4. 两行并一个项目 ----------

def _row(code, **over):
    row = {"code": code, "reason": "", "rdAct": "", "njAct": "", "promote": "",
           "cause": "", "delay": "", "actDept": "", "actOwner": "",
           "actDue": "", "actDueRaw": "", "actProg": "", "actPct": None}
    row.update(over)
    return row


def test_two_source_rows_on_one_merged_project_keep_both_measures():
    """CR287 与 CA288 在源表各写一条（一条讲 BE 临床与设备，一条讲图纸与 API），

    库里是一个合并在管的项目。取其中一条就丢掉另一条的措施，而报表上看不出少了什么。
    """
    parsed = {"CR287": _row("CR287", rdAct="调研 API 供货厂家", actOwner="李莎莎"),
              "CA288": _row("CA288", rdAct="图纸已签字确认", actOwner="李二永")}
    prepared, unmatched, notes = plan(parsed, {"CR287/CA288"})
    assert unmatched == []
    assert len(prepared) == 1
    _key, row = prepared[0]
    assert row["code"] == "CR287/CA288"
    assert "调研 API 供货厂家" in row["rdAct"] and "图纸已签字确认" in row["rdAct"]
    assert "【CA288】" in row["rdAct"], "并完了得看得出哪句话说的是哪个品种"
    assert any("合并保留" in line for line in notes), notes


def test_identical_paragraphs_are_not_duplicated():
    """两条记录的内江基地措施本来就是同一段。原样拼两遍，读的人会以为是两件事。"""
    same = "生产基地意见：尽快确定图纸"
    merged = fold(_row("X", njAct=same), _row("X", njAct=same), "CA288")
    assert merged["njAct"] == same


def test_long_text_joins_by_line_short_fields_by_semicolon():
    """责任人塞进换行会把表格撑断；几百字的措施挤在一行又读不了。"""
    merged = fold(_row("X", rdAct="甲措施", actOwner="张三"),
                  _row("X", rdAct="乙措施", actOwner="李四"), "CA288")
    assert merged["rdAct"] == "甲措施\n【CA288】乙措施"
    assert merged["actOwner"] == "张三；【CA288】李四"


def test_a_missing_date_or_progress_is_filled_from_the_other_row():
    merged = fold(_row("X", actDue="", actPct=None),
                  _row("X", actDue="2026-09-30", actPct=30.0), "CA288")
    assert merged["actDue"] == "2026-09-30"
    assert merged["actPct"] == 30.0


def test_rows_for_projects_that_do_not_exist_are_reported_not_dropped_silently():
    prepared, unmatched, _notes = plan({"NOPE": _row("NOPE")}, {"LA114"})
    assert prepared == []
    assert unmatched == ["NOPE"]


def test_the_shared_alias_table_is_what_maps_these_codes():
    """优先顺序表和纠偏表用的是同一份别名表。两个脚本各抄一份的话，

    补了一个忘了另一个，那个项目就在另一张报表上凭空消失。
    """
    assert project_rules.resolve_source_code("CR287", {"CR287/CA288"}) == ["CR287/CA288"]


def test_deviation_rows_die_with_their_project():
    """删项目是级联软删。漏了这张表，删掉的项目的纠偏记录会留成孤儿，

    下次有人建同代码的项目时又冒出来挂在新项目上。
    """
    assert "deviation" in project_rules.CASCADE_DATASETS
