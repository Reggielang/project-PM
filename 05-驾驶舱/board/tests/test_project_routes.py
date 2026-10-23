# -*- coding: utf-8 -*-
"""项目主数据的新增与删除接口。

两件事在这里钉死：

* 权限位必须是「导入 / 导出底单」。挂到「填报任务 / 问题」上就等于放开——新建项目
  没有行可见性可校验，projects 的 code 又是主键、跳过了 code 归属校验，
  权限位是唯一一道防线。
* 删除的级联范围。多删一个代码，另一个在管项目的底单就跟着没了。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api import deps, routes_projects
from api.main import app
from auth.identity import DepartmentResolver
from auth.permissions import (
    ROLE_TO_BOARD_ROLE,
    PERM_EDIT_EXPORT,
    PERM_VIEW_ALL,
    PERM_VIEW_DEPT,
    PERM_VIEW_OWN,
    BoardGrant,
)
from auth.session import SESSION_COOKIE_NAME, Principal, encode_session
from db.engine import DuplicateRowKey
from tests.conftest import TEST_SECRET
from tests.test_api import FakeDirectory


# 库里真实的三种局面：普通项目、拆分项目、以及与子代码并存的项目。
PROJECTS = [
    {"code": "LU172", "name": "碘克沙醇", "dept": "化学研究一室", "owner": "杨琳"},
    {"code": "CR287/CA288", "name": "卡替拉韦/利匹韦林", "dept": "化学研究一室", "owner": "李二永"},
    {"code": "MT002-2/3", "name": "甲氨蝶呤注射笔", "dept": "化学研究一室", "owner": "杨玉容"},
    {"code": "MT002-3", "name": "甲氨蝶呤注射笔", "dept": "化学研究一室", "owner": "杨玉容"},
    {"code": "AB300", "name": "别的科室的项目", "dept": "化学研究二室", "owner": "韩超"},
]


class FakeEngine:
    """记录写操作，不连库。"""

    DuplicateRowKey = DuplicateRowKey

    def __init__(self):
        self.created = []
        self.deleted = []
        self.duplicate = False
        self.projects = [dict(row) for row in PROJECTS]

    def fetch_dataset_rows_with_keys(self, datasets=None):
        return {"projects": [(row["code"], dict(row)) for row in self.projects]}

    def create_dataset_row(self, dataset, row_key, payload, actor, actor_name=""):
        if self.duplicate:
            raise DuplicateRowKey(dataset, row_key)
        self.created.append((dataset, row_key, payload, actor, actor_name))
        return row_key

    def project_impact(self, code, codes):
        return {"code": code, "codes": sorted(codes), "exists": True,
                "delete": {"goals": 1, "nodes": 10}, "km": {"km_ref": 22},
                "keep": {"monthly": 4, "cost": 2}}

    def delete_project_cascade(self, code, codes, actor, actor_name=""):
        self.deleted.append((code, sorted(codes), actor, actor_name))
        return {"code": code, "codes": sorted(codes),
                "delete": {"goals": 1}, "km": {}, "keep": {}}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def engine(monkeypatch):
    fake = FakeEngine()
    monkeypatch.setattr(routes_projects, "engine", fake)
    # 支出重算另有用例覆盖，这里只确认它被调到。
    calls = []
    monkeypatch.setattr(routes_projects, "refresh_project_spend",
                        lambda actor: calls.append(actor) or {"projects": 0})
    fake.spend_calls = calls
    return fake


def _login(client, monkeypatch, permissions, *, dept=None, name="管静", role="PMO"):
    # board_role 必须走映射：宜搭里叫 PMO，看板里叫「项目管理员(PMO)」，
    # 而删项目的角色判定认的是后者。直接把宜搭名当 board_role 会让用例测不到真实行为。
    grant = BoardGrant(user_id="uid-1", display_name=name, role=role,
                       board_role=ROLE_TO_BOARD_ROLE.get(role, role),
                       permissions=frozenset(permissions))
    monkeypatch.setattr(deps, "PERMISSIONS", FakeDirectory({"uid-1": grant}))
    monkeypatch.setattr(deps, "DEPARTMENTS", DepartmentResolver(resolver=lambda ids: [
        {"user_id": next(iter(ids)), "department_name": dept, "lookup_status": "OK"}
    ]))
    client.cookies.set(
        SESSION_COOKIE_NAME,
        encode_session(Principal("uid-1", name, ("uid-1",)), secret=TEST_SECRET, max_age=3600),
    )


def _new(**over):
    body = {"code": "NEW01", "name": "新项目", "big": "制剂",
            "dept": "化学研究一室", "owner": "杨琳", "stage": "工艺路线"}
    body.update(over)
    return {"payload": body}


# ---------------------------------------------------------------------------
# 权限
# ---------------------------------------------------------------------------
def test_creating_a_project_needs_the_edit_permission(client, monkeypatch, engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL])        # 只能看，没有「编辑/导出」
    assert client.post("/api/projects", json=_new()).status_code == 403
    assert engine.created == []


def test_deleting_a_project_needs_the_edit_permission(client, monkeypatch, engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL])
    assert client.request("DELETE", "/api/projects", params={"code": "LU172"}).status_code == 403
    assert engine.deleted == []


@pytest.mark.parametrize("role,allowed", [
    ("Admin", True),
    ("PMO", True),
    ("科室主任", False),
    ("项目负责人", False),
])
def test_deleting_a_project_is_locked_to_admin_and_pmo(client, monkeypatch, engine, role, allowed):
    """删项目是级联软删，连带这个项目的进度、目标、节点、问题、风险一起没。

    它不跟「编辑/导出」走：那一位 41 个人都有，其中 28 个是项目负责人，
    谁手一滑就能把自己名下整条线删掉。锁到角色上，和系统日志同一个口径。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], role=role)
    response = client.request("DELETE", "/api/projects", params={"code": "LU172"})
    if allowed:
        assert response.status_code == 200, response.text
        assert engine.deleted, "该删的没删"
    else:
        assert response.status_code == 403, response.text
        assert "只有管理员和 PMO" in response.json()["detail"]
        assert engine.deleted == [], "被拒了就一行都不能动"


def test_creating_a_project_is_not_locked_to_admin(client, monkeypatch, engine):
    """建项目只要「编辑/导出」——建错了改掉就行，和级联删不是一个量级。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], role="项目负责人")
    assert client.post("/api/projects", json=_new()).status_code == 200
    assert engine.created


def test_project_endpoints_require_login(client, monkeypatch, engine):
    monkeypatch.setattr(deps, "PERMISSIONS", FakeDirectory({}))
    client.cookies.clear()
    assert client.post("/api/projects", json=_new()).status_code == 401
    assert client.get("/api/projects/impact", params={"code": "LU172"}).status_code == 401
    assert client.request("DELETE", "/api/projects",
                          params={"code": "LU172"}).status_code == 401


# ---------------------------------------------------------------------------
# 新增
# ---------------------------------------------------------------------------
def test_a_project_is_created_with_the_session_actor(client, monkeypatch, engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/projects", json=_new())
    assert response.status_code == 200, response.json()
    dataset, row_key, payload, actor, actor_name = engine.created[0]
    assert (dataset, row_key, actor, actor_name) == ("projects", "NEW01", "uid-1", "管静")
    assert payload["team"] == ["杨琳"] and payload["yrBelong"] == "其他预算(机动项目预算)"


def test_a_duplicate_code_is_reported_as_such_not_as_try_again_later(client, monkeypatch, engine):
    """撞唯一键原本会被兜成 503「新增失败，请稍后重试」——重试多少次都一样。"""
    engine.duplicate = True
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/projects", json=_new())
    assert response.status_code == 409
    assert "已存在" in response.json()["detail"]


def test_bad_input_is_a_422_with_the_reason(client, monkeypatch, engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert client.post("/api/projects", json=_new(owner="")).status_code == 422
    assert client.post("/api/projects", json=_new(code="项目一")).status_code == 422
    assert engine.created == []


def test_a_department_head_cannot_create_a_project_for_another_department(
        client, monkeypatch, engine):
    """科室主任限本科室：否则可以建一条 dept 写别的科室的项目——建完他自己反而看不见。"""
    _login(client, monkeypatch, [PERM_VIEW_DEPT, PERM_EDIT_EXPORT],
           dept="化学研究一室", role="科室主任")
    response = client.post("/api/projects", json=_new(dept="化学研究二室"))
    assert response.status_code == 422
    assert "化学研究一室" in response.json()["detail"]
    assert engine.created == []


def test_a_department_head_can_create_within_their_own_department(client, monkeypatch, engine):
    _login(client, monkeypatch, [PERM_VIEW_DEPT, PERM_EDIT_EXPORT],
           dept="化学研究一室", role="科室主任")
    assert client.post("/api/projects", json=_new(dept="化学研究一室")).status_code == 200
    assert engine.created[0][1] == "NEW01"


def test_creating_a_project_recomputes_spend(client, monkeypatch, engine):
    """新代码可能正好接上月度底单里原本挂不上的孤儿行，全所口径要跟着挪。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    client.post("/api/projects", json=_new())
    assert engine.spend_calls == ["uid-1"]


# ---------------------------------------------------------------------------
# 删除预演与删除
# ---------------------------------------------------------------------------
def test_impact_lists_what_goes_and_what_stays(client, monkeypatch, engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    body = client.get("/api/projects/impact", params={"code": "LU172"}).json()
    assert body["delete"] == {"goals": 1, "nodes": 10}
    assert body["keep"] == {"monthly": 4, "cost": 2}, "财务底单只报数，不跟着删"
    assert body["name"] == "碘克沙醇"


def test_impact_does_not_touch_anything(client, monkeypatch, engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    client.get("/api/projects/impact", params={"code": "LU172"})
    assert engine.deleted == [] and engine.spend_calls == []


def test_a_split_project_deletes_its_sub_codes(client, monkeypatch, engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    client.request("DELETE", "/api/projects", params={"code": "CR287/CA288"})
    _code, codes, _actor, _name = engine.deleted[0]
    assert codes == ["CA288", "CR287", "CR287/CA288"]


def test_deleting_mt002_pair_does_not_claim_the_standalone_project(client, monkeypatch, engine):
    """MT002-2/3 与 MT002-3 并存。认领子代码会把后者的底单一起删掉。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    client.request("DELETE", "/api/projects", params={"code": "MT002-2/3"})
    _code, codes, _actor, _name = engine.deleted[0]
    assert "MT002-3" not in codes
    assert codes == ["MT002-2/3"]


def test_you_cannot_delete_a_project_you_cannot_see(client, monkeypatch, engine):
    """不存在与看不见回同一个 404，否则这个接口成了探测全所项目清单的工具。"""
    # 角色取 PMO（删项目要它），可见范围仍是本科室——两者是独立的两个维度。
    _login(client, monkeypatch, [PERM_VIEW_DEPT, PERM_EDIT_EXPORT],
           dept="化学研究一室", role="PMO")
    assert client.request("DELETE", "/api/projects",
                          params={"code": "AB300"}).status_code == 404
    assert client.request("DELETE", "/api/projects",
                          params={"code": "根本没有这个项目"}).status_code == 404
    assert engine.deleted == []


def test_impact_is_scope_checked_too(client, monkeypatch, engine):
    _login(client, monkeypatch, [PERM_VIEW_DEPT, PERM_EDIT_EXPORT],
           dept="化学研究一室", role="科室主任")
    assert client.get("/api/projects/impact",
                      params={"code": "AB300"}).status_code == 404


def test_a_missing_code_is_rejected(client, monkeypatch, engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert client.request("DELETE", "/api/projects", params={"code": " "}).status_code == 422
    assert client.get("/api/projects/impact").status_code == 422


def test_deleting_recomputes_spend(client, monkeypatch, engine):
    """项目的月度行变成孤儿，spendProj / nonProj 要跟着挪。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    client.request("DELETE", "/api/projects", params={"code": "LU172"})
    assert engine.spend_calls == ["uid-1"]


def test_the_visible_scope_is_computed_from_all_projects_not_just_visible_ones(
        client, monkeypatch, engine):
    """算「这个子代码是不是另一个在管项目」必须看到全部项目。

    只看自己可见的那些，别人科室的同名子代码就会被当成不存在而被认领。
    """
    engine.projects = [
        {"code": "CR287/CA288", "name": "拆分项目", "dept": "化学研究一室", "owner": "李二永"},
        {"code": "CA288", "name": "另一个科室在管", "dept": "化学研究二室", "owner": "韩超"},
    ]
    _login(client, monkeypatch, [PERM_VIEW_DEPT, PERM_EDIT_EXPORT],
           dept="化学研究一室", role="PMO")
    client.request("DELETE", "/api/projects", params={"code": "CR287/CA288"})
    _code, codes, _actor, _name = engine.deleted[0]
    assert "CA288" not in codes, "CA288 是别人科室的在管项目，看不见也不能删"


@pytest.mark.parametrize("name", ["张三", "李四"])
def test_each_co_owner_can_access_project_impact(client, monkeypatch, engine, name):
    engine.projects=[{"code":"CO1","owner":"张三、李四","team":[],"dept":"化学研究一室"}]
    _login(client,monkeypatch,[PERM_EDIT_EXPORT,PERM_VIEW_OWN],name=name,role="项目负责人")
    assert client.get("/api/projects/impact",params={"code":"CO1"}).status_code==200


def test_non_owner_cannot_access_co_owned_project(client, monkeypatch, engine):
    engine.projects=[{"code":"CO1","owner":"张三、李四","team":[],"dept":"化学研究一室"}]
    _login(client,monkeypatch,[PERM_EDIT_EXPORT,PERM_VIEW_OWN],name="李",role="项目负责人")
    assert client.get("/api/projects/impact",params={"code":"CO1"}).status_code==404


def test_own_scope_can_create_with_self_as_second_co_owner(client, monkeypatch, engine):
    _login(client,monkeypatch,[PERM_EDIT_EXPORT,PERM_VIEW_OWN],name="李四",role="项目负责人")
    response=client.post("/api/projects",json=_new(owner="张三、李四"))
    assert response.status_code==200,response.text
    assert engine.created[0][2]["team"]==["张三","李四"]
