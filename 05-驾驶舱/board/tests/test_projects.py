# -*- coding: utf-8 -*-
"""新增 / 删除项目的纯逻辑。

``related_codes`` 值得有自己的用例：它算错一个代码，删一个项目就会顺手把另一个
在管项目的进度、目标、节点一起软删掉，而页面上只会表现为「那个项目的数据忽然空了」。
"""
from __future__ import annotations

import pytest

from data.projects import (
    ProjectInputError,
    clean_new_project,
    related_codes,
    team_of,
    with_team,
)


# ---- 关联代码的展开 ----

def test_a_split_project_claims_its_sub_codes():
    """CR287/CA288 的台账挂在 CA288 名下，不认领的话那些行永远删不掉。"""
    assert related_codes("CR287/CA288", ["CR287/CA288", "LU172"]) == {
        "CR287/CA288", "CR287", "CA288",
    }


def test_a_sub_code_that_is_itself_a_live_project_is_not_claimed():
    """主数据里 MT002-2/3 与 MT002-3 是并存的两个项目（同名同科室同负责人）。

    认领子代码会把后者的底单一起删掉——本用例用 CA288 摆出同样的局面，
    因为守卫是通用的，不依赖 PROJECT_SPLITS 里登记了哪几个。
    """
    assert related_codes("CR287/CA288", ["CR287/CA288", "CA288"]) == {
        "CR287/CA288", "CR287",
    }


def test_an_ordinary_code_claims_only_itself():
    assert related_codes("LU172", ["LU172", "LU172-A"]) == {"LU172"}


def test_a_blank_code_claims_nothing():
    assert related_codes("", ["LU172"]) == set()
    assert related_codes("   ", ["LU172"]) == set()


def test_the_real_mt002_pair_stays_separate():
    """按库里真实的 76 个代码回归一次：删 MT002-2/3 不能碰 MT002-3。"""
    live = ["MT002-2/3", "MT002-3", "MT002-A", "CR287/CA288"]
    claimed = related_codes("MT002-2/3", live)
    assert "MT002-3" not in claimed
    assert claimed == {"MT002-2/3"}


# ---- 新项目的字段清洗 ----

def _payload(**over):
    base = {"code": "NEW01", "name": "测试项目", "big": "制剂",
            "dept": "化学研究一室", "owner": "杨琳", "stage": "工艺路线"}
    base.update(over)
    return base


def test_a_clean_project_gets_the_derived_fields():
    row = clean_new_project(_payload())
    assert row["code"] == "NEW01"
    # saveProject() 保存时会重算这几项，新建时不给出的话人员效率页会当成 0 人团队。
    assert row["team"] == ["杨琳"] and row["teamN"] == 1
    assert row["yrBelong"] == "其他预算(机动项目预算)"
    # 立项预算使用率是现算指标，新建行上不该有这一列——写个 None 进去只是多一列死数据。
    assert "totR" not in row


def test_required_fields_are_enforced():
    for field in ("code", "name", "dept", "owner"):
        with pytest.raises(ProjectInputError, match="必填项未填"):
            clean_new_project(_payload(**{field: "  "}))


def test_the_stage_and_big_are_optional_but_big_is_checked():
    assert clean_new_project(_payload(big="", stage=""))["big"] == ""
    with pytest.raises(ProjectInputError, match="项目大类"):
        clean_new_project(_payload(big="生物药"))


def test_unknown_fields_are_rejected_not_dropped():
    """静默丢弃会让「我明明填了预算」这类问题查不出来。"""
    with pytest.raises(ProjectInputError, match="不认识"):
        clean_new_project(_payload(totB=1832.96))


def test_codes_with_slashes_and_spaces_are_allowed():
    """库里真有 CR287/CA288 和 HY-0001-Plan A-X1 这种写法。"""
    assert clean_new_project(_payload(code="CR900/CA901"))["code"] == "CR900/CA901"
    assert clean_new_project(_payload(code="HY-0001-Plan A-X1"))["code"] == "HY-0001-Plan A-X1"


@pytest.mark.parametrize("code", ["-LEAD", "/P1", "a" * 64, "P1<script>", "项目一"])
def test_bad_codes_are_rejected(code):
    """code 同时是 row_key 和查询参数，收紧字符集。"""
    with pytest.raises(ProjectInputError):
        clean_new_project(_payload(code=code))


def test_values_are_trimmed():
    row = clean_new_project(_payload(code="  NEW02 ", owner=" 杨琳 "))
    assert row["code"] == "NEW02" and row["owner"] == "杨琳"


# ---- 团队与团队人数 ----

def test_team_is_owner_then_tech_qa_pharm_deduped_in_order():
    row = with_team({"owner": "杨琳", "tech": ["刘云龙", "杨琳"],
                     "qa": ["刘丹"], "pharm": []})
    assert row["team"] == ["杨琳", "刘云龙", "刘丹"], "负责人打头，去重保序"
    assert row["teamN"] == 3


def test_team_accepts_a_delimited_string_as_well_as_a_list():
    """CSV 导入按看板的 LISTF 转成数组，但手工构造的行可能还是顿号串。"""
    assert team_of({"owner": "杨琳", "tech": "刘云龙、刘丹"}) == ["杨琳", "刘云龙", "刘丹"]
    assert team_of({"owner": "杨琳", "tech": "刘云龙,刘丹；张三"}) == [
        "杨琳", "刘云龙", "刘丹", "张三"]


def test_a_project_with_nobody_gets_an_empty_team_not_null():
    """HY-1024-F 实测 teamN 是 null，页面上那一格显示空白而不是 0。"""
    row = with_team({"owner": "", "tech": None, "qa": [], "pharm": ""})
    assert row["team"] == [] and row["teamN"] == 0


def test_with_team_does_not_mutate_the_row_it_was_given():
    before = {"owner": "杨琳", "team": ["旧的"], "teamN": 9}
    after = with_team(before)
    assert before["team"] == ["旧的"], "整表导入会拿原始行留快照，不能就地改"
    assert after["team"] == ["杨琳"] and after["teamN"] == 1


def test_a_new_project_uses_the_same_team_algorithm():
    row = clean_new_project(_payload(owner="杨琳"))
    assert row["team"] == ["杨琳"] and row["teamN"] == 1
