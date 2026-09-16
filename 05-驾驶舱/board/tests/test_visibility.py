# -*- coding: utf-8 -*-
"""服务端可见范围过滤——数据隔离的唯一可靠防线。"""
from __future__ import annotations

from auth.permissions import SCOPE_ALL, SCOPE_DEPT, SCOPE_NONE, SCOPE_OWN
from data.visibility import filter_datasets, visible_projects


PROJECTS = [
    {"code": "P1", "dept": "化学研究一室", "owner": "杨琳", "team": ["杨琳", "刘云龙"]},
    {"code": "P2", "dept": "化学研究二室", "owner": "张锋", "team": ["张锋"]},
    {"code": "P3", "dept": "化学研究一室", "owner": "李彬", "team": ["李彬", "杨琳"]},
]
DATASETS = {
    "projects": PROJECTS,
    "goals": [{"code": "P1"}, {"code": "P2"}, {"code": "P3"}],
    "issues": [{"code": "P2", "desc": "二室问题"}, {"code": None, "desc": "无项目问题"}],
    "people": [{"name": "杨琳"}, {"name": "张锋"}],
    "achieve": [{"goal": "获批"}],
}


def test_view_all_returns_everything():
    assert visible_projects(PROJECTS, SCOPE_ALL, None, None) == PROJECTS


def test_dept_scope_matches_department_as_substring():
    rows = visible_projects(PROJECTS, SCOPE_DEPT, "化学研究一室", None)
    assert [row["code"] for row in rows] == ["P1", "P3"]


def test_own_scope_matches_owner_or_team_member():
    rows = visible_projects(PROJECTS, SCOPE_OWN, None, "杨琳")
    assert [row["code"] for row in rows] == ["P1", "P3"]


def test_own_scope_sees_nothing_when_the_person_is_unknown():
    assert visible_projects(PROJECTS, SCOPE_OWN, None, None) == []


def test_dept_scope_sees_nothing_when_the_department_is_unresolved():
    """通讯录查不到科室时必须返回空，绝不能退化成全量。"""
    assert visible_projects(PROJECTS, SCOPE_DEPT, None, None) == []


def test_scope_none_sees_nothing():
    assert visible_projects(PROJECTS, SCOPE_NONE, "化学研究一室", "杨琳") == []


def test_linked_datasets_follow_the_visible_project_codes():
    output = filter_datasets(DATASETS, SCOPE_DEPT, "化学研究二室", None)
    assert [row["code"] for row in output["projects"]] == ["P2"]
    assert [row["code"] for row in output["goals"]] == ["P2"]


def test_rows_without_a_project_code_are_kept():
    """与 V6 的 fCode() 一致：``!r.code`` 的行不参与过滤。"""
    output = filter_datasets(DATASETS, SCOPE_OWN, None, "张锋")
    descriptions = [row["desc"] for row in output["issues"]]
    assert descriptions == ["二室问题", "无项目问题"]


def test_unscoped_datasets_are_not_filtered():
    output = filter_datasets(DATASETS, SCOPE_OWN, None, "杨琳")
    assert len(output["people"]) == 2
    assert len(output["achieve"]) == 1


def test_all_scope_keeps_every_dataset_intact():
    output = filter_datasets(DATASETS, SCOPE_ALL, None, None)
    assert {name: len(rows) for name, rows in output.items()} == {
        name: len(rows) for name, rows in DATASETS.items()
    }
