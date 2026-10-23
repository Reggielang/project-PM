# -*- coding: utf-8 -*-
import pytest

from data import spend


def test_empty_monthly_keeps_baseline_and_opening_balance():
    projects = [{"code": "A", "pre": 50, "yrB": 300}, {"code": "ZERO", "pre": 5}]
    baseline = {"asOf": "2026-09", "amounts": {"A": 100, "ZERO": 0, "机动": -2.54}}
    out = spend.recompute(projects, [], baseline=baseline)
    assert out["updates"]["A"] == {"yrS": 100, "totS": 150}
    assert out["updates"]["ZERO"] == {"yrS": 0, "totS": 5}
    assert out["meta"] == {"spendProj": 100, "nonProj": -2.54, "spendAll": 97.46, "asOf": "2026-09"}
    after = [{**p, **out["updates"].get(p["code"], {})} for p in projects]
    assert spend.recompute(after, [], baseline=baseline)["updates"] == {}


def test_monthly_changes_accumulate_once_and_do_not_change_budget():
    p = {"code": "A", "pre": 50, "yrB": 300}
    b = {"asOf": "2026-09", "amounts": {"A": 100}}
    rows = [{"code": "A", "ym": "2026-10", "amt": 20}]
    out = spend.recompute([p], rows, baseline=b)
    assert out["updates"]["A"] == {"yrS": 120, "totS": 170}
    assert "yrB" not in out["updates"]["A"]
    p.update(out["updates"]["A"])
    assert spend.recompute([p], rows, baseline=b)["updates"] == {}
    rows[0]["amt"] = 25
    assert spend.recompute([p], rows, baseline=b)["updates"]["A"]["yrS"] == 125


def test_next_year_excludes_prior_year_baseline_from_annual_but_keeps_cumulative():
    b = {"asOf": "2026-09", "amounts": {"A": 100}}
    rows = [{"code": "A", "ym": "2026-10", "amt": 20}, {"code": "A", "ym": "2027-01", "amt": 5}]
    out = spend.recompute([{"code": "A", "pre": 50}], rows, baseline=b)
    assert out["updates"]["A"] == {"yrS": 5, "totS": 175}
    assert out["meta"]["spendAll"] == 5
    assert out["meta"]["asOf"] == "2027-01"


def test_baseline_orphan_moves_when_project_is_created_or_removed():
    b = {"asOf": "2026-09", "amounts": {"CR287": 40, "CA288": 70, "NEW": 10}}
    first = spend.recompute([{"code": "CR287/CA288"}], [], baseline=b)
    second = spend.recompute([{"code": "CR287/CA288"}, {"code": "NEW"}], [], baseline=b)
    third = spend.recompute([], [], baseline=b)
    assert [r["meta"]["spendAll"] for r in [first, second, third]] == [120, 120, 120]
    assert [r["meta"]["nonProj"] for r in [first, second, third]] == [10, 0, 120]


@pytest.mark.parametrize("ym", ["2026-09", "2026-09-01", "2026-08", "2025-12"])
def test_already_covered_months_are_rejected(ym):
    with pytest.raises(ValueError, match="2026-09"):
        spend.recompute([{"code": "A"}], [{"code": "A", "ym": ym, "amt": 20}],
                        baseline={"asOf": "2026-09", "amounts": {"A": 100}})
