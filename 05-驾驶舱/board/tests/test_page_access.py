# -*- coding: utf-8 -*-
"""九个页面的固定顺序、角色交集与底单依赖。"""
import pytest

from auth.page_access import (PAGE_DATASETS, PAGE_ORDER, datasets_for_pages,
                              meta_for_pages, visible_pages)
from data.datasets import DATASET_NAMES
from data import payload as payload_module


@pytest.mark.parametrize("page", PAGE_ORDER)
def test_单页授权只返回本页(page):
    role = "Admin" if page == "log" else "项目负责人"
    assert visible_pages({page}, role, "own") == (page,)


def test_日志仍需角色且无项目范围不放行():
    assert visible_pages({"log"}, "项目负责人", "own") == ()
    assert visible_pages(PAGE_ORDER, "Admin", "none") == ()
    assert visible_pages({"risk", "overview"}, "Admin", "all") == ("overview", "risk")


def test_页面底单依赖覆盖全部已登记底单():
    assert set(PAGE_DATASETS) == set(PAGE_ORDER)
    assert datasets_for_pages(PAGE_ORDER) == frozenset(DATASET_NAMES)
    assert "cost" not in datasets_for_pages(("overview",))
    assert "projects" in datasets_for_pages(("overview",))
    assert datasets_for_pages(("log",)) == frozenset()


def test_首屏底单连同行键版本和令牌按页面裁剪(monkeypatch):
    rows = {
        "projects": [("P1", {"code": "P1", "name": "共享项目"}, 4)],
        "cost": [("C1", {"code": "P1", "budget": 7}, 2)],
        "issues": [("I1", {"code": "P1", "title": "问题"}, 6)],
        "meta": [("meta", {"asOf": "2026-08"}, 1)],
    }
    monkeypatch.setattr(payload_module.engine, "fetch_dataset_rows_with_versions",
                        lambda names: {name: rows.get(name, []) for name in names})
    monkeypatch.setattr(payload_module.engine, "fetch_row_edits", lambda: {})
    monkeypatch.setattr(payload_module.engine, "dataset_tokens",
                        lambda names: {name: "token-" + name for name in names})
    allowed = datasets_for_pages(("issues",))
    result = payload_module.build_board_payload("all", None, None, allowed)
    assert result["data"]["projects"][0]["code"] == "P1"
    assert result["data"]["issues"][0]["title"] == "问题"
    assert result["data"]["cost"] == []
    assert result["rowKeys"]["issues"] == ["I1"]
    assert result["rowVersions"]["issues"] == [6]
    assert "cost" not in result["rowKeys"]
    assert "cost" not in result["rowVersions"]
    assert "cost" not in result["datasetTokens"]
    assert "cost" not in result["edits"]


def test_隐藏成本页后汇总金额被清空而共享元数据仍可用():
    meta = {"asOf": "2026-08", "yearBudget": 100, "spendAll": 42,
            "msName": {"1": "立项"}, "subtypes": {"制剂": ["口服"], "原料药": []}}
    progress = meta_for_pages(meta, ("progress",))
    assert progress["yearBudget"] == 0
    assert progress["spendAll"] == 0
    assert progress["msName"] == {"1": "立项"}
    assert progress["subtypes"]["制剂"] == ["口服"]
    assert meta_for_pages(meta, ("log",))["subtypes"]["制剂"] == []
    assert meta_for_pages(meta, ("cost",))["yearBudget"] == 100
