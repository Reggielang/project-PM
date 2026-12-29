# -*- coding: utf-8 -*-
"""九个页面的固定顺序、角色交集与底单依赖。"""
import pytest
from types import SimpleNamespace

from auth.page_access import (PAGE_DATASETS, PAGE_ORDER, datasets_for_pages,
                              meta_for_pages, visible_pages)
from auth.permissions import BoardGrant
from data.datasets import DATASET_NAMES
from data import payload as payload_module
from api.routes_ai import _cache_key


@pytest.mark.parametrize("page", PAGE_ORDER)
def test_单页授权只返回本页(page):
    role = "Admin" if page == "log" else "项目负责人"
    assert visible_pages({page}, role, "own", "IT部" if page == "it" else "工程部" if page == "engineering" else role) == (page,)


def test_日志仍需角色且无项目范围不放行():
    assert visible_pages({"log"}, "项目负责人", "own") == ()
    assert visible_pages(PAGE_ORDER, "Admin", "none") == ()
    assert visible_pages({"risk", "overview"}, "Admin", "all") == ("overview", "risk")


def test_IT部跨项目问题只在问题页获准时生效():
    base = dict(user_id="it", display_name="IT甲", role="IT部", board_role="项目负责人",
                permissions=frozenset({"查看本人项目"}))
    assert BoardGrant(**base, allowed_pages=frozenset({"issues"})).issue_all_projects
    assert not BoardGrant(**base, allowed_pages=frozenset({"overview"})).issue_all_projects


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


def test_问题类别与本人项目交集连同行键和元数据一起裁剪(monkeypatch):
    rows = {
        "projects": [("P1", {"code": "P1", "owner": "小李"}, 1),
                     ("P2", {"code": "P2", "owner": "其他人"}, 1)],
        "issues": [("I1", {"code": "P1", "cat": "IT"}, 2),
                   ("I2", {"code": "P1", "cat": "质量管理"}, 3),
                   ("I3", {"code": "P2", "cat": "AI相关"}, 4),
                   ("I4", {"code": "", "cat": "AI相关"}, 5),
                   ("I5", {"code": "P1", "cat": "AI相关"}, 6)],
        "meta": [("meta", {"issueCats": ["IT", "AI相关", "质量管理"]}, 1)],
    }
    monkeypatch.setattr(payload_module.engine, "fetch_dataset_rows_with_versions",
                        lambda names: {name: rows.get(name, []) for name in names})
    monkeypatch.setattr(payload_module.engine, "fetch_row_edits", lambda: {})
    monkeypatch.setattr(payload_module.engine, "dataset_tokens", lambda names: {})
    result = payload_module.build_board_payload(
        "own", None, "小李", datasets_for_pages(("issues",)), frozenset({"IT", "AI相关"}))
    assert [row["cat"] for row in result["data"]["issues"]] == ["IT", "AI相关"]
    assert result["rowKeys"]["issues"] == ["I1", "I5"]
    assert result["rowVersions"]["issues"] == [2, 6]
    assert result["data"]["meta"]["issueCats"] == ["IT", "AI相关"]

    all_issues = payload_module.build_board_payload(
        "own", None, "小李", datasets_for_pages(("issues",)),
        frozenset({"IT", "AI相关"}), issue_all_projects=True)
    assert all_issues["rowKeys"]["issues"] == ["I1", "I3", "I4", "I5"]
    assert all_issues["rowVersions"]["issues"] == [2, 4, 5, 6]
    assert all_issues["data"]["projects"] == [{"code": "P1"}, {"code": "P2"}]
    assert all_issues["rowKeys"]["projects"] == []
    assert all_issues["data"]["meta"]["issueCats"] == ["IT", "AI相关"]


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


def test_问题分析缓存按类别权限隔离且旧键失效():
    identity = SimpleNamespace(scope="own", department=None, person="小李")
    restricted = _cache_key("issues", "2026-08", "", identity, frozenset({"IT", "AI相关"}))
    other = _cache_key("issues", "2026-08", "", identity, frozenset({"IT"}))
    unrestricted = _cache_key("issues", "2026-08", "", identity)
    assert len({restricted, other, unrestricted}) == 3
    assert _cache_key(None, None, "同一提问", identity, frozenset({"IT"})) != \
           _cache_key(None, None, "同一提问", identity)
    assert _cache_key("issues", "2026-08", "", identity, frozenset({"IT"}), True) != other

def test_新增页面须显式授权并与管理范围取交集():
    from auth.page_access import DIRECTIVE_PAGES
    assert DIRECTIVE_PAGES == {"overview","progress","cost","staff","issues","risk","data"}
    def actor(role, pages, view):
        return BoardGrant("u","甲",role,role,frozenset({view}),frozenset(pages))
    pages = {"staff","budget","capacity"}
    assert actor("科室副主任",pages,"查看全部项目").effective_pages == ()
    assert set(actor("科室副主任",pages,"查看本科室项目").effective_pages) == pages
    assert not actor("科室副主任",pages,"查看本科室项目").can_edit_priority
    assert "capacity" in actor("项目负责人",pages,"查看本人项目").effective_pages
    assert "capacity" not in actor("所长",{"capacity"},"查看全部项目").effective_pages
    assert "budget" not in actor("IT部",pages,"查看全部项目").effective_pages
    assert "budget" not in actor("Admin",{"data","staff"},"查看全部项目").effective_pages


@pytest.mark.parametrize("role, views, pages, allowed", [
    ("Admin", ["查看全部项目", "查看本科室项目", "查看本人项目"], ["staff", "capacity"], True),
    ("科室主任", ["查看本科室项目", "查看本人项目"], ["staff", "capacity"], True),
    ("所长", ["查看本人项目"], ["staff", "capacity"], False),
    ("Admin", [], ["staff", "capacity"], False),
    ("Admin", ["查看全部项目"], ["capacity"], False),
    ("项目负责人", ["查看全部项目"], ["staff", "capacity"], False),
    ("项目负责人", ["查看本人项目"], ["staff", "capacity"], True),
    ("项目管理", ["查看全部项目"], ["capacity"], True),
])
def test_capacity_policy_matches_effective_scope(role, views, pages, allowed):
    from db.access import GrantInputError, _validate_policy
    grant = BoardGrant("u", "甲", role, role, frozenset(views), frozenset(pages))
    assert ("capacity" in grant.effective_pages) == allowed
    if allowed:
        _validate_policy(role, views, pages, None)
    else:
        with pytest.raises(GrantInputError):
            _validate_policy(role, views, pages, None)


def test_management_and_read_only_roles_use_separate_grants():
    from auth.permissions import grant_from_row
    from data.rd import rights
    from db.access import GrantInputError, _validate_policy

    common = {"overview", "progress", "issues", "risk"}
    base = dict(user_id="u", board_person_name="甲", permissions=["查看全部项目"], allowed_pages=list(PAGE_ORDER))
    related = grant_from_row(dict(base, role="PMO"))
    assert related.board_role == "关联业务负责人"
    assert set(related.effective_pages) == common
    assert not related.can_admin_projects and not related.can_view_log and not related.can_edit
    with pytest.raises(GrantInputError):
        _validate_policy("PMO", ["查看全部项目", "编辑/导出"], ["overview"], None)
    manager = grant_from_row(dict(base, role="项目管理", permissions=["查看全部项目", "编辑/导出"]))
    assert set(manager.effective_pages) == common | {"budget", "capacity", "data"}
    assert manager.can_edit and not manager.can_admin_projects and not manager.can_edit_priority
    assert not any(rights(manager, None, "budget").values())
    for role in ("董事长", "所长"):
        grant = grant_from_row(dict(base, role=role))
        assert grant.can_edit is False
        assert {"engineering_worklist", "it_projects"} & grant.allowed_datasets == (
            {"engineering_worklist", "it_projects"} if role == "董事长" else set())


def test_owner_annual_pages_exclude_only_participated_projects(monkeypatch):
    from api import routes_rd as routes
    from data import staff_efficiency as staff
    from fastapi import Response

    grant = BoardGrant("a", "甲", "项目负责人", "项目负责人", frozenset({"查看本人项目"}),
                       frozenset({"staff", "budget", "capacity"}))
    monkeypatch.setattr(routes, "require_grant", lambda _: (None, grant))
    monkeypatch.setattr(routes, "board_identity", lambda *_: SimpleNamespace(scope="own", department=None, person="甲"))
    data = dict(projects=[dict(code="A", owner="甲"), dict(code="B", owner="乙", team=["甲"])],
                goals=[dict(code="A"), dict(code="B")], people=[dict(name="甲"),dict(name="乙")])
    data.update({staff.DEPTS: [], staff.PROJECTS: []})
    monkeypatch.setattr(routes, "build_board_payload", lambda *a, **kw: dict(
        data=data, annual={"year":2027}, rowKeys={staff.PROJECTS: []}))
    base = [dict(key=k, dept="一室", codes=[k], sourceCode=k) for k in ("A", "B")]
    records = {"rd_budget": {"A": {}, "B": {}}, "rd_staff_base": {
        "一室": {"office": {"dept":"一室","headcount":10},"base":base}}}
    monkeypatch.setattr(routes.rd, "records", lambda dataset, _: records.get(dataset, {}))
    budget = routes.read_annual(None, Response(), "budget", 2027)
    prediction = routes.read_annual(None, Response(), "capacity", 2027)
    assert set(budget["applications"]) == {"A"}
    assert prediction["goals"] == [{"code":"A"}]
    assert prediction["people"] == [{"name":"甲"}]
    assert [row["codes"] for row in prediction["base"]] == [["A"]]
    assert prediction["offices"] == [{"dept":"一室"}]
