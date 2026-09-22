# -*- coding: utf-8 -*-
"""派生底单的负责人对齐项目主数据。

负责人由项目主数据维护；年度目标 / 进度计划 / 风险里的 owner 是派生列，导出时顺带
带出来方便看。改项目负责人只写 projects 一张表，这三张表就留着旧名字——2026-09-20
实测 PA280-A 改成刘慕华之后，滞后清单里还是刘劲菲，人员效率也还算在刘劲菲头上。

``static/bridge-ui.js`` 的 syncOwnerFromProjects 是同一套规则的另一半（载入时归一，
管页面与导出），这里管库里已经写歪的行。用例清单两边保持一致，改一处要改两处。

这一层最危险的不是漏改，是**改多**：nodes.owner 和 dept 长得像但不是一回事，
覆盖过去会把真信息抹掉。所以下面盯得最紧的是「不该动的别动」。
"""
from __future__ import annotations

from scripts.sync_owner_from_projects import DERIVED, owner_index, patches_for


PROJECTS = [
    ("PA280-A", {"code": "PA280-A", "owner": "刘慕华", "dept": "化学研究三室"}),
    ("GO086-1", {"code": "GO086-1", "owner": "张吉旺", "dept": "化学研究一室"}),
    ("NOBODY", {"code": "NOBODY", "owner": None, "dept": "化学研究二室"}),
]


def test_only_the_three_derived_ledgers_are_in_scope():
    """nodes 不在这张表里。它的 owner 是节点负责人，库里有「临床部」这种值。"""
    assert DERIVED == ("goals", "tasks", "risks")


def test_stale_owner_is_brought_in_line():
    rows = [("PA280-A|完成PV", {"code": "PA280-A", "owner": "刘劲菲"})]
    assert patches_for(rows, owner_index(PROJECTS)) == {"PA280-A|完成PV": {"owner": "刘慕华"}}


def test_rows_already_in_line_are_left_alone():
    """已经一致的行不进 patch：多写一遍会平白刷掉 updated_at，也白涨一次版本号。"""
    rows = [("k", {"code": "PA280-A", "owner": "刘慕华"})]
    assert patches_for(rows, owner_index(PROJECTS)) == {}


def test_rows_whose_project_is_not_visible_are_left_alone():
    """查不到项目的行原样留着，不要清空成空白。"""
    rows = [("k1", {"code": "别的项目", "owner": "张三"}), ("k2", {"owner": "李四"})]
    assert patches_for(rows, owner_index(PROJECTS)) == {}


def test_a_project_without_an_owner_never_overwrites():
    """项目主数据自己没填负责人时，不能拿空值去盖掉派生表里已有的名字。"""
    rows = [("k", {"code": "NOBODY", "owner": "原来的人"})]
    assert patches_for(rows, owner_index(PROJECTS)) == {}
    assert "NOBODY" not in owner_index(PROJECTS)


def test_only_the_owner_field_is_touched():
    """dept 不动：目标可以跨科室，项目主数据只记牵头科室（实测 GO086-1）。"""
    rows = [("k", {"code": "GO086-1", "owner": "旧人", "dept": "化学研究一室、二室"})]
    patch = patches_for(rows, owner_index(PROJECTS))["k"]
    assert patch == {"owner": "张吉旺"}, "只有 owner 一个键，dept 不能跟着进去"
