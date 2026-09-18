# -*- coding: utf-8 -*-
"""问题闭环底单的月份归一 + 进度与状态对齐。

这一层错了不会报错，只会让逾期判定静默失效（月份认不出来时页面照样画得出来），
所以用例盯的是那几个真实出现过的写法，以及「认不出来就别动」这条底线。

``static/bridge.js`` 第 13 节的 normYm / normIssue 是同一套规则的另一半：那边管以后
每次导入，这边管库里已经写坏的行。用例里的写法清单两边保持一致，改一处要改两处。
"""
from __future__ import annotations

import pytest

from scripts.normalize_issues import norm_ym, patch_for, progress


@pytest.mark.parametrize("text, expected", [
    ("26-Aug", "2026-08"),       # Excel 把 2026-08 当日期，另存 CSV 出来的就是这个
    ("26-9月", "2026-09"),        # 同一列里中英文混着
    ("25-Oct", "2025-10"),
    ("26-8", "2026-08"),
    ("Aug-26", "2026-08"),
    ("August-2026", "2026-08"),
    ("2026-8", "2026-08"),
    ("2026年8月", "2026-08"),
    ("2026/08", "2026-08"),
    ("2026.8", "2026-08"),
    ("2026-08-15", "2026-08"),
    ("2026-08", "2026-08"),      # 本来就是对的，碰一下还是它
    ("", ""),
    (None, ""),
])
def test_recognises_the_shapes_excel_actually_writes(text, expected):
    assert norm_ym(text) == expected


@pytest.mark.parametrize("text", ["待定", "不认识的写法", "2026-13", "26-13月", "Aug-1900年", "2026-00"])
def test_unrecognised_values_are_left_alone(text):
    """认不出来就原样留着。猜一个月份写进底单，比显示得怪更糟。"""
    assert norm_ym(text) == text


def test_patch_only_touches_what_changed():
    row = {"raiseYm": "26-Aug", "targetYm": "2026-09", "status": "进行中", "prog": 90}
    assert patch_for(row) == {"raiseYm": "2026-08"}


@pytest.mark.parametrize("prog, status, expected", [
    (100, "进行中", "已闭环"),
    ("100", "进行中", "已闭环"),
    (100, "持续跟进", "已闭环"),
    (None, "已完成", "已闭环"),        # 进度没填，但状态就是这个意思
    (90, "进行中", None),
    (None, "进行中", None),
    (30, "持续跟进", None),
    (None, "已闭环", None),
])
def test_progress_100_and_已完成_become_已闭环(prog, status, expected):
    """只往「已闭环」一个方向改：拿「已闭环」反推 100% 不成立。"""
    patch = patch_for({"status": status, "prog": prog})
    assert patch.get("status") == expected


def test_progress_tolerates_a_percent_sign_and_empty_string():
    assert progress("90%") == 90
    assert progress("100％") == 100     # 全角百分号
    assert progress("") is None
    assert progress(None) is None
    assert progress("—") is None
