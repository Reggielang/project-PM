# -*- coding: utf-8 -*-
"""多项目负责人必须逐人获得本人范围，不能靠子串或过时team碰巧放行。"""
import pytest
from auth.permissions import SCOPE_OWN
from data.projects import clean_new_project
from data.visibility import filter_datasets, restrict_org_wide


@pytest.mark.parametrize("owner", ["张三、李四", "张三,李四", "张三；李四"])
@pytest.mark.parametrize("person", ["张三", "李四"])
def test_each_owner_sees_project_and_related_rows_without_cached_team(owner, person):
    data={"projects":[{"code":"P1","owner":owner,"team":[]},
                      {"code":"P2","owner":"王五","team":[]}],
          "goals":[{"code":"P1"},{"code":"P2"}],"monthly":[{"code":"P1"},{"code":"P2"}]}
    result=filter_datasets(data,SCOPE_OWN,None,person)
    for ds in ["projects","goals","monthly"]:
        assert [r["code"] for r in result[ds]]==["P1"]


@pytest.mark.parametrize("person", ["张", "李", "王五", None])
def test_owner_names_match_whole_name_only(person):
    data={"projects":[{"code":"P1","owner":"张三、李四","team":[]}]}
    assert filter_datasets(data,SCOPE_OWN,None,person)["projects"]==[]


def test_each_co_owner_roster_entry_is_available_without_team_cache():
    data={"projects":[{"code":"P1","owner":"张三、李四","team":[],"dept":"一室"}],
          "people":[{"name":"张三","dept":"一室"},{"name":"李四","dept":"二室"},
                    {"name":"王五","dept":"二室"}],"depts":[],"achieve":[],"meta":{}}
    restrict_org_wide(data,SCOPE_OWN,None)
    assert [r["name"] for r in data["people"]]==["张三","李四"]


def test_new_project_normalizes_multiple_owner_selection_and_derived_team():
    row=clean_new_project({"code":"NEW01","name":"项目","dept":"一室","owner":" 张三,李四、张三 "})
    assert row["owner"]=="张三、李四"
    assert row["team"]==["张三","李四"] and row["teamN"]==2


def test_new_project_requires_at_least_one_owner():
    with pytest.raises(ValueError,match="负责人"):
        clean_new_project({"code":"NEW01","name":"项目","dept":"一室","owner":"、；"})
