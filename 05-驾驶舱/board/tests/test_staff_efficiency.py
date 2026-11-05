# -*- coding: utf-8 -*-
"""人效比底稿、现算汇总与权限关联。"""

import pytest

from data import staff_efficiency as staff
from data.datasets import DATASETS_BY_NAME, EDITABLE_FIELDS, patch_errors, row_key_for


@pytest.fixture
def source():
    return staff.read_workbook(staff.DEFAULT_SOURCE)


def test_real_source_has_only_four_departments_and_66_projects(source):
    assert [r["dept"] for r in source["depts"]] == ["一室", "二室", "三室", "四室", "__all__"]
    assert [sum(r["dept"] == d for r in source["projects"]) for d in staff.DEPARTMENTS] == [25, 18, 12, 11]
    assert len(source["projects"]) == 66
    assert source["source"]["sheet"] == "人效比"
    assert len(source["source"]["sha256"]) == 64


def test_identity_and_exact_seven_fields(source):
    assert EDITABLE_FIELDS[staff.PROJECTS] == frozenset({"stageFactor", "difficultyFactor", "workloadFactor",
        "formulationPeople", "qualityPeople", "projectTotal", "remark"})
    assert EDITABLE_FIELDS[staff.DEPTS] == frozenset({"capacityNote"})
    ds = DATASETS_BY_NAME[staff.PROJECTS]
    keys = [row_key_for(ds, r, i) for i, r in enumerate(source["projects"])]
    assert len(keys) == len(set(keys)) == 66
    assert row_key_for(ds, source["projects"][0], 999) == keys[0]


def test_source_formula_and_fractional_people_are_preserved(source):
    rows = {r["sourceCode"]: r for r in source["projects"]}
    assert rows["GO086-1-F-2"]["projectTotal"] is None
    assert rows["ET301-1-F-2"]["formulationPeople"] is None
    assert rows["ET301-1-F-2"]["qualityPeople"] == 0
    assert rows["ET301-1-F-2"]["projectTotal"] == 0
    assert rows["GI343"]["projectTotal"] == 0.3
    assert "请确认" in rows["GI343"]["remark"]
    assert rows["OL293-A"]["formulationPeople"] == 2.5
    assert rows["LA114-A"]["formulationPeople"] == 0.2
    assert patch_errors(staff.PROJECTS, {"formulationPeople": None, "qualityPeople": 0.3}) == {}


@pytest.mark.parametrize("field,value", [("stageFactor", 1.1), ("stageFactor", -0.1),
    ("workloadFactor", float("nan")), ("difficultyFactor", float("inf")),
    ("projectTotal", -1), ("qualityPeople", True), ("formulationPeople", "1")])
def test_invalid_numbers_rejected(field, value):
    assert field in patch_errors(staff.PROJECTS, {field: value})


def test_stage_workload_limits_and_confirmed_exceptions():
    assert patch_errors(staff.PROJECTS, {"workloadFactor": 0.6}, previous={"stageCategory": "申报"})
    assert patch_errors(staff.PROJECTS, {"workloadFactor": 1.1}, previous={"stageCategory": "发补"})
    for value in [0, 0.5, 1.7, 2]:
        assert not patch_errors(staff.PROJECTS, {"workloadFactor": value}, previous={"stageCategory": "在研"})


def test_source_summary_matches_excel(source):
    rows = staff.summarize(source["depts"], source["projects"], "all")
    assert [r["weightedProjects"] for r in rows] == [22.8, 17.1, 8.6, 9.3, 57.8]
    assert [r["ratio"] for r in rows] == [2.15, 1.93, 3.26, 3.23, 2.42]
    assert [r["totalN"] for r in rows] == [25, 18, 12, 11, 66]
    assert rows[-1]["actualHeadcount"] == 140
    assert rows[-1]["headcount"] == 144
    assert rows[0]["researchN"] == 13  # IF145工作量0仍计入。


def test_saved_workload_changes_summary_but_reference_factors_do_not(source):
    original = staff.summarize(source["depts"], source["projects"], "all")
    row = source["projects"][0]
    row.update(stageFactor=0.5, difficultyFactor=99, formulationPeople=8, projectTotal=4)
    assert staff.summarize(source["depts"], source["projects"], "all") == original
    row["workloadFactor"] = 1.2
    changed = staff.summarize(source["depts"], source["projects"], "all")
    assert (changed[0]["weightedProjects"], changed[0]["ratio"]) == (23, 2.13)
    assert (changed[-1]["weightedProjects"], changed[-1]["ratio"]) == (58, 2.41)


def test_rounding_total_uses_rounded_department_values_and_not_average():
    depts = [{"dept": d, "headcount": 1, "actualHeadcount": 1} for d in ["一室", "二室"]]
    projects = [{"dept": d, "stageCategory": "在研", "workloadFactor": 0.15} for d in ["一室", "二室"]]
    rows = staff.summarize(depts, projects, "all")
    assert [r["weightedProjects"] for r in rows] == [0.2, 0.2, 0.4]
    assert rows[-1]["ratio"] == 5


def test_zero_and_missing_workload_are_different(source):
    projects = [dict(source["projects"][0], workloadFactor=0)]
    depts = [source["depts"][0]]
    rows = staff.summarize(depts, projects, "own")
    assert rows[0]["weightedProjects"] == 0 and rows[0]["ratio"] is None
    projects[0]["workloadFactor"] = None
    rows = staff.summarize(depts, projects, "own")
    assert rows[0]["weightedProjects"] is None and rows[-1]["weightedProjects"] is None
    assert rows[0]["missingWorkload"] == 1 and rows[0]["totalN"] == 1
    assert rows[-1]["capacityNote"] == ""


def test_code_links_use_exact_codes_existing_splits_and_all_parts():
    master = {"CR287/CA288", "BU275", "BU275-A", "PA023", "PA023-1"}
    assert staff.resolve_codes("CA288", master) == {"CR287/CA288"}
    assert staff.resolve_codes("CR287", master) == {"CR287/CA288"}
    assert staff.resolve_codes("BU275（3.12中美欧）", master) == {"BU275"}
    assert staff.resolve_codes("PA023/PA023-1（美国）", master) == {"PA023", "PA023-1"}
    assert not staff.resolve_codes("BU27", master)
    assert not staff.resolve_codes("PA023/UNKNOWN", master)
    assert staff.resolve_codes("PA023/PA023-1（美国）", master | {"PA023/PA023-1"}) == {"PA023/PA023-1"}


def test_lock_file_rejected():
    with pytest.raises(ValueError, match="锁文件"):
        staff.read_workbook(staff.DEFAULT_SOURCE.with_name("~$" + staff.DEFAULT_SOURCE.name))
