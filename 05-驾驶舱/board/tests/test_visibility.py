# -*- coding: utf-8 -*-
"""服务端可见范围过滤——数据隔离的唯一可靠防线。"""
from __future__ import annotations

from auth.permissions import SCOPE_ALL, SCOPE_DEPT, SCOPE_NONE, SCOPE_OWN
from data.visibility import (
    derive_totals,
    filter_datasets,
    restrict_org_wide,
    visible_projects,
)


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


# ---- 不挂项目号的那几张表 ----

def _org_data():
    """depts / people / achieve / meta 上都没有 code，按可见项目裁剪够不着它们。"""
    return {
        "projects": [
            {"code": "P1", "dept": "化学研究一室", "owner": "杨琳", "team": ["杨琳", "傅光翊"],
             "yrB": 100.0, "yrS": 40.0},
            {"code": "P2", "dept": "化学研究二室", "owner": "张锋", "team": ["张锋"],
             "yrB": 900.0, "yrS": 300.0},
        ],
        "goals": [
            {"code": "P1", "srcGoal": "获批", "big": "制剂", "inKpi": "是"},
            {"code": "P1", "srcGoal": "获批", "big": "制剂", "inKpi": "是"},
            {"code": "P2", "srcGoal": "获批", "big": "制剂", "inKpi": "是"},
        ],
        "depts": [
            {"dept": "化学研究一室", "n": 49, "director": "李彬", "inEff": True},
            {"dept": "化学研究二室", "n": 34, "director": "张锋", "inEff": True},
            {"dept": "药理室", "n": 4, "director": "傅光翊", "inEff": True},
        ],
        "people": [
            {"name": "杨琳", "dept": "化学研究一室", "pos": "项目经理", "no": "5379"},
            {"name": "张锋", "dept": "化学研究二室", "pos": "主任", "no": "1234"},
            {"name": "傅光翊", "dept": "药理室", "pos": "研究员", "no": "9999"},
            {"name": "路人甲", "dept": "药理室", "pos": "研究员", "no": "8888"},
        ],
        "achieve": [{"srcGoal": "获批", "big": "制剂", "goal": "获得批件", "planN": 3}],
        "meta": {
            "yearBudget": 17860.52, "namedBudget": 9548.56, "otherBudget": 8311.96,
            "spendAll": 7939.62, "spendProj": 7873.58, "nonProj": 66.03,
            "directors": {"化学研究一室": "李彬", "化学研究二室": "张锋", "药理室": "傅光翊"},
            "asOf": "2026-06",
        },
    }


def _scoped(scope, department=None):
    data = _org_data()
    data["projects"] = visible_projects(data["projects"], scope, department, None)
    data["goals"] = [g for g in data["goals"]
                     if g["code"] in {p["code"] for p in data["projects"]}]
    # 与 build_board_payload() 同序：先现算汇总，再按可见范围收口。
    derive_totals(data)
    restrict_org_wide(data, scope, department)
    return data


def test_dept_head_does_not_get_other_departments_headcount():
    """科室编制带着各室人数和主任姓名，全量下发等于把兄弟科室的底交出去。"""
    data = _scoped(SCOPE_DEPT, "化学研究一室")
    assert [d["dept"] for d in data["depts"]] == ["化学研究一室"]


def test_dept_head_does_not_get_the_whole_roster():
    """只该拿到本科室的人，外加本科室项目团队里的外室成员——
    后者的名字本来就在 projects[].team 里，不带他们的名册行只会让人员页空两列。"""
    data = _scoped(SCOPE_DEPT, "化学研究一室")
    names = {p["name"] for p in data["people"]}
    assert "杨琳" in names, "本科室的人"
    assert "傅光翊" in names, "本科室项目的团队成员"
    assert "路人甲" not in names, "跟本科室毫无关系的外室人员不该下发"
    assert "张锋" not in names, "别的科室主任更不该下发"


def test_dept_head_goal_ratio_is_not_mixed_scope():
    """achieve.planN 是全所计划数，配上本科室完成数算出来的达成率是混口径的。"""
    data = _scoped(SCOPE_DEPT, "化学研究一室")
    assert data["achieve"][0]["planN"] == 2, "本科室 P1 有 2 条计入考核的目标，不是全所的 3"


def test_dept_head_budget_is_recomputed_not_org_wide():
    data = _scoped(SCOPE_DEPT, "化学研究一室")
    meta = data["meta"]
    assert meta["yearBudget"] == 100.0, "本科室项目的年度预算之和"
    assert meta["spendAll"] == 40.0
    assert meta["otherBudget"] == 0.0, "机动预算是所级池子，落不到科室头上"
    assert meta["nonProj"] == 0.0
    assert meta["directors"] == {"化学研究一室": "李彬"}, "别的科室主任姓名也是全所信息"
    assert meta["asOf"] == "2026-06", "跟可见范围无关的字段要原样保留"


def test_owner_scope_gets_only_the_departments_behind_their_projects():
    data = _scoped(SCOPE_OWN, None)
    data2 = _org_data()
    data2["projects"] = visible_projects(data2["projects"], SCOPE_OWN, None, "杨琳")
    data2["goals"] = [g for g in data2["goals"] if g["code"] == "P1"]
    restrict_org_wide(data2, SCOPE_OWN, None)
    assert [d["dept"] for d in data2["depts"]] == ["化学研究一室"]
    assert data2["meta"]["yearBudget"] == 100.0
    assert data is not None


def test_view_all_is_untouched():
    """所长 / 董事长 / Admin 看到的必须还是全所那一份。"""
    data = _org_data()
    before = _org_data()
    restrict_org_wide(data, SCOPE_ALL, None)
    assert data["depts"] == before["depts"]
    assert data["people"] == before["people"]
    assert data["achieve"] == before["achieve"]
    assert data["meta"] == before["meta"]


# ---- 汇总一律现算，不用 meta 里存着的快照 ----

def test_named_budget_is_recomputed_from_the_project_rows():
    """meta 是首次装载时写死的，项目的年度预算天天在改，它不会跟着变。

    2026-09-18 实测真库：存的 namedBudget=9548.56，而 Σ projects.yrB=11919.63，
    差 2371 万元——成本页那个「已明确到项目」是两个月前的快照。
    """
    data = _org_data()
    derive_totals(data)
    assert data["meta"]["namedBudget"] == 1000.0, "= Σ projects.yrB，不是存着的 9548.56"


def test_the_budget_pool_is_kept_because_no_ledger_can_derive_it():
    """年度总预算是财务给的盘子，任何一张底单里都没有它的来源，只能沿用存的值。"""
    data = _org_data()
    derive_totals(data)
    meta = data["meta"]
    assert meta["yearBudget"] == 17860.52
    assert meta["otherBudget"] == 16860.52, "机动 = 盘子 − 已明确到项目，跟着现算"


def test_a_project_without_a_budget_does_not_break_the_sum():
    data = _org_data()
    data["projects"].append({"code": "P3", "dept": "药理室", "yrB": None})
    derive_totals(data)
    assert data["meta"]["namedBudget"] == 1000.0


def test_without_a_stored_pool_the_discretionary_budget_is_left_alone():
    """算不出来就别乱写——凭空写个 0 会让成本页显示「机动预算 0」，那是假的。"""
    data = _org_data()
    del data["meta"]["yearBudget"]
    derive_totals(data)
    assert data["meta"]["otherBudget"] == 8311.96


def test_plan_count_is_recomputed_for_everyone_not_only_scoped_users():
    """删一个项目会连带删掉它的年度目标。分母不跟着变，完成率当场虚高。

    以前只有「看不到全部」的人这里是现算的，全所可见的人读 achieve 行里存的 planN。
    """
    data = _org_data()
    data["goals"] = [g for g in data["goals"] if g["code"] != "P2"]   # P2 连目标一起删了
    derive_totals(data)
    assert data["achieve"][0]["planN"] == 2, "存的还是 3，现算应当是 2"


def test_restrict_org_wide_still_wins_for_scoped_users():
    """现算是给全所口径兜底的，科室口径仍由 restrict_org_wide 说了算。"""
    data = _scoped(SCOPE_DEPT, "化学研究一室")
    assert data["meta"]["namedBudget"] == 100.0, "本科室项目的年度预算之和"
    assert data["meta"]["otherBudget"] == 0.0, "机动预算是所级池子，落不到科室头上"
