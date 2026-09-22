# -*- coding: utf-8 -*-
"""派生底单的项目级字段对齐项目主数据。

年度目标 / 进度计划 / 风险各自存了一份 owner、name、big、sub——它们是派生列，导出时
顺带带出来方便看，唯一真源是 ``projects``。改项目只写 projects 一张表，这几张就留着旧值：

* 2026-09-20  PA280-A 的负责人改成刘慕华之后，滞后清单里还是刘劲菲，人员效率也还算在
  刘劲菲头上（那一页按 ``goals.owner`` 归属）。
* 2026-09-22  AV319 的项目名在下钻列表里和详情弹窗里是两个——列表读 ``goals.name``，
  弹窗读 ``projects.name``。另有 24 行的大类 / 子类是项目建好之后才补的，派生表还停在
  空值上，按子类筛选一个都筛不出来。

``static/bridge-ui.js`` 的 ``syncFromProjects`` 是同一套规则的另一半（载入时归一，管页面
与导出），这里管库里已经写歪的行。**规则本身只有 data/projects.py 一份**，随首屏下发，
两边不会各自漂。

这一层最危险的不是漏改，是**改多**：nodes.owner 和 dept 长得像但不是一回事，
覆盖过去会把真信息抹掉。所以下面盯得最紧的仍然是「不该动的别动」。
"""
from __future__ import annotations

from data.projects import DERIVED_FROM_PROJECT
from scripts.sync_derived_from_projects import DERIVED, master_index, patches_for


PROJECTS = [
    ("PA280-A", {"code": "PA280-A", "owner": "刘慕华", "dept": "化学研究三室",
                 "name": "帕替罗姆山梨醇钙", "big": "原料药", "sub": "原料药"}),
    ("GO086-1", {"code": "GO086-1", "owner": "张吉旺", "dept": "化学研究一室",
                 "name": "戈舍瑞林植入剂", "big": "制剂", "sub": "复杂制剂"}),
    ("NOBODY", {"code": "NOBODY", "owner": None, "dept": "化学研究二室",
                "name": "", "big": "", "sub": ""}),
]
MASTER = master_index(PROJECTS)


# ---------- 1. 范围 ----------

def test_only_the_three_derived_ledgers_are_in_scope():
    """nodes 不在这张表里。它的 owner 是节点负责人，库里有「临床部」这种值。"""
    assert DERIVED == ("goals", "tasks", "risks")


def test_the_rule_lives_in_one_place_and_is_shipped_to_the_front_end():
    """前端自己抄一份清单的话，后端加了字段前端还是旧的那几个，而且页面上看不出来。

    这条守着 DERIVED_FROM_PROJECT 是唯一真源；下发那一步由 test_api 守。
    """
    assert DERIVED_FROM_PROJECT["goals"] == ("owner", "name", "big", "sub")
    assert DERIVED_FROM_PROJECT["tasks"] == ("owner", "big", "sub")
    assert DERIVED_FROM_PROJECT["risks"] == ("owner",), "风险只跟负责人"
    assert "nodes" not in DERIVED_FROM_PROJECT
    assert all("dept" not in fields for fields in DERIVED_FROM_PROJECT.values())


# ---------- 2. 该改的 ----------

def test_stale_owner_is_brought_in_line():
    rows = [("PA280-A|完成PV", dict(PROJECTS[0][1], owner="刘劲菲"))]
    assert patches_for("goals", rows, MASTER) == {"PA280-A|完成PV": {"owner": "刘慕华"}}


def test_a_project_renamed_afterwards_shows_the_new_name_everywhere():
    """一个项目不能在下钻列表里叫一个名字、在详情弹窗里叫另一个（实测 AV319）。"""
    rows = [("k", dict(PROJECTS[0][1], name="旧名字"))]
    assert patches_for("goals", rows, MASTER) == {"k": {"name": "帕替罗姆山梨醇钙"}}


def test_a_subtype_filled_in_later_reaches_the_derived_ledgers():
    """项目建好之后才补的子类，派生表里还是空的——按子类筛选时这些项目筛不出来。"""
    rows = [("k", dict(PROJECTS[1][1], big="", sub=""))]
    assert patches_for("goals", rows, MASTER) == {"k": {"big": "制剂", "sub": "复杂制剂"}}


# ---------- 3. 不该改的 ----------

def test_rows_already_in_line_are_left_alone():
    """已经一致的行不进 patch：多写一遍会平白刷掉 updated_at，也白涨一次版本号。"""
    rows = [("k", {"code": "PA280-A", "owner": "刘慕华", "name": "帕替罗姆山梨醇钙",
                   "big": "原料药", "sub": "原料药"})]
    assert patches_for("goals", rows, MASTER) == {}


def test_rows_whose_project_is_not_visible_are_left_alone():
    """查不到项目的行原样留着，不要清空成空白。"""
    rows = [("k1", {"code": "别的项目", "owner": "张三"}), ("k2", {"owner": "李四"})]
    assert patches_for("goals", rows, MASTER) == {}


def test_a_blank_value_in_the_master_never_overwrites():
    """主数据自己是空的时候，不能拿空值去盖掉派生表里已有的内容——那是净损失。"""
    rows = [("k", {"code": "NOBODY", "owner": "原来的人", "name": "原来的名字",
                   "big": "制剂", "sub": "普通制剂"})]
    assert patches_for("goals", rows, MASTER) == {}


def test_dept_is_never_touched():
    """目标可以跨科室，项目主数据只记牵头科室（实测 GO086-1 写「化学研究一室、二室」）。"""
    rows = [("k", dict(PROJECTS[1][1], owner="旧人", dept="化学研究一室、二室"))]
    assert patches_for("goals", rows, MASTER) == {"k": {"owner": "张吉旺"}}, "只有 owner，dept 不进去"


def test_each_ledger_only_gets_the_fields_it_declares():
    """风险表只跟负责人。风险描述里的标题是风险自己的事，跟着项目改会把人写的话改掉。"""
    rows = [("k", dict(PROJECTS[0][1], owner="旧人", name="风险自己的标题"))]
    assert patches_for("risks", rows, MASTER) == {"k": {"owner": "刘慕华"}}, "风险不跟项目名"
    # 进度计划跟 owner/big/sub，不跟 name——夹具里 name 是歪的，它也不该出现在 patch 里。
    assert patches_for("tasks", rows, MASTER) == {"k": {"owner": "刘慕华"}}
