# -*- coding: utf-8 -*-
"""优先度导入：表名识别、名次解析、代码映射。

这一层错了不会报错，只会把 A 项目的名次写到 B 项目上，或者整张表一行都读不出来
而只说「四张表一张也没认出来」。用例盯的是 2026-09 那版源表真实出现过的写法。
"""
from __future__ import annotations

import pytest

from scripts.load_priority import (
    ALIASES,
    PRIO_FIELDS,
    as_rank,
    classify,
    diff,
    plan,
    read_sheets,
    resolve,
)


# ---------- 1. 表名识别 ----------

@pytest.mark.parametrize("title, expected", [
    # 2026-09 那版：带 -1 ~ -4 的后缀，第二张还带结尾空格
    ("制剂（待）已申报（整合）-1", "（待）已申报"),
    ("制剂研发阶段-2 ", "在研"),
    ("原料药、辅料（待）已申报 -3", "（待）已申报"),
    ("原料药、辅料研发阶段-4", "在研"),
    # 上一版：没有后缀
    ("制剂（待）已申报（整合）", "（待）已申报"),
    ("制剂研发阶段 ", "在研"),
])
def test_sheet_names_are_matched_by_keyword_not_by_full_name(title, expected):
    """按全名匹配的话，下次发布改个后缀这个脚本就一行都读不出来，而且不报错。"""
    assert classify(title) == expected


@pytest.mark.parametrize("title", ["制剂已获批 ", "历史终止、暂停或暂缓制剂项目", "封面", ""])
def test_sheets_that_are_not_one_of_the_four_are_skipped(title):
    """已获批和历史终止不在这份文件里，但别的版本有过——认不出就跳过并报出来，不硬套。"""
    assert classify(title) is None


# ---------- 2. 名次 ----------

@pytest.mark.parametrize("value, rank, raw", [
    (1, 1, ""), (23.0, 23, ""), ("7", 7, ""),
    # A 列真出现过的文字写法：回原文交给上报，不猜名次
    ("待找到兴趣客户后再启动", None, "待找到兴趣客户后再启动"),
    ("不推荐", None, "不推荐"), ("已获批", None, "已获批"),
    ("持续跟进和观察项目", None, "持续跟进和观察项目"), ("N/A", None, "N/A"),
    (None, None, ""), ("", None, ""), ("   ", None, ""),
])
def test_text_ranks_keep_the_original_instead_of_guessing_a_number(value, rank, raw):
    assert as_rank(value) == (rank, raw)


def _sheet(tmp_path, rows):
    import openpyxl

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "制剂研发阶段-2"
    sheet.append(["序号", "项目代码", "项目名称", "中国市场排序"])
    for row in rows:
        sheet.append(row)
    path = tmp_path / "prio.xlsx"
    workbook.save(path)
    return path


def test_a_text_rank_is_reported_and_never_lands_in_the_payload(tmp_path):
    """prioRaw 删掉之后没有承接原文的列了。静默丢弃的话，这个项目在看板上就是

    「没名次、也没有任何解释」——源表其实写了话，没人看得到。
    """
    path = _sheet(tmp_path, [
        [1, "GO086", "戈舍瑞林", 3],
        ["待找到兴趣客户后再启动", "HY-1030", "氟维司群", "不推荐"],
    ])
    parsed, _notes, _unknown, texted = read_sheets(path)
    assert parsed["HY-1030"]["prio"] is None
    assert set(parsed["HY-1030"]) == {"prio", "prioCat", "_sheet"}
    assert texted == ["HY-1030（制剂研发阶段-2）：待找到兴趣客户后再启动"]


def test_the_china_market_column_is_no_longer_read(tmp_path):
    """D 列还在源表里，但本次起不读它——读了就得有地方存，而那两列已经删了。"""
    path = _sheet(tmp_path, [[1, "GO086", "戈舍瑞林", "不推荐"]])
    parsed, _notes, _unknown, texted = read_sheets(path)
    assert parsed["GO086"] == {"prio": 1, "prioCat": "在研", "_sheet": "制剂研发阶段-2"}
    assert texted == []


def test_a_rank_with_a_note_is_not_silently_truncated_to_a_number():
    """'1（暂缓）' 不能变成 1——那等于把一条带保留意见的排序当成正式第一名。"""
    assert as_rank("1（暂缓）") == (None, "1（暂缓）")


# ---------- 3. 代码映射 ----------

def test_a_row_covering_two_projects_lands_on_both():
    """源表里 GO086 和 GO086-1 写在同一行（一个品种两个规格），库里是两个项目。

    只挂上其中一个的话，另一个在看板上显示成「还没排序」。
    """
    assert resolve("GO086（中美英加）/GO086-1（中英加）", {"GO086", "GO086-1"}) == ["GO086", "GO086-1"]


def test_a_code_that_itself_contains_a_slash_is_matched_whole_first():
    """库里的 'CR287/CA288' 自己就带斜杠。先拆再匹配的话，会拆成两个都对不上的代码。"""
    known = {"CR287/CA288"}
    assert resolve("CR287/CA288", known) == ["CR287/CA288"]


@pytest.mark.parametrize("source, target", sorted(ALIASES.items()))
def test_the_alias_table_maps_onto_projects_that_really_exist(source, target):
    assert resolve(source, {target}) == [target]


def test_an_unknown_code_is_reported_not_guessed():
    """源表里有 6 个库里没有的项目（AC051、BU094-1、LO141…）。猜一个最像的过去，

    就是把名次写到别人身上，而页面上看不出来。
    """
    assert resolve("AC051", {"AC051-A", "AM059"}) == []


# ---------- 4. 汇总 ----------

def _src(code, prio, category="在研"):
    return {code: {"prio": prio, "prioCat": category, "_sheet": "t"}}


def test_two_source_rows_hitting_one_merged_project_keep_the_better_rank():
    """CR287（名次 2）和 CA288（名次 6）在库里是同一个项目 CR287/CA288。

    取 6 的话，这个项目在看板上会排到它实际优先级之后。
    """
    parsed = {**_src("CR287", 2), **_src("CA288", 6)}
    wanted, unmatched, notes = plan(parsed, {"CR287/CA288": {}})
    assert wanted["CR287/CA288"]["prio"] == 2
    assert unmatched == []
    assert any("取 2" in line for line in notes), notes


def test_unmatched_source_rows_are_collected_not_dropped():
    wanted, unmatched, _notes = plan(_src("LO141", 20), {"LA114": {}})
    assert wanted == {}
    assert unmatched == ["LO141"]


def test_diff_only_reports_rows_whose_values_really_change():
    """重复跑同一份文件不该产生写入——底单的 updated_at 会被刷一遍，

    「谁最后改了这张表」就此失真。
    """
    wanted = {"LA114": {field: value for field, value in
                        zip(PRIO_FIELDS, (2, "（待）已申报"))}}
    same = {"LA114": dict(wanted["LA114"], name="醋酸兰瑞肽")}
    assert diff(wanted, same) == {}
    moved = {"LA114": dict(wanted["LA114"], prio=9)}
    assert diff(wanted, moved) == wanted


def test_a_project_with_no_priority_yet_counts_as_a_change():
    """库里 14 个项目一个优先度都没有，第一次导入必须把它们算进去。"""
    wanted = {"LA114": {field: value for field, value in
                        zip(PRIO_FIELDS, (2, "（待）已申报"))}}
    assert diff(wanted, {"LA114": {"name": "醋酸兰瑞肽"}}) == wanted
