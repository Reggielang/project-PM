# -*- coding: utf-8 -*-
"""关键指标接口（V8）。

重点在两条线：
* **可见范围隔离** —— 新数据集必须和 V6 底单走同一条防线，这条断了就是数据泄漏；
* **拆分项目** —— CR287 / CA288 在项目主数据里是合并的一行，可见性要按父代码算。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api import deps, routes_km
from api.main import app
from auth.permissions import (
    PERM_EDIT_EXPORT,
    PERM_VIEW_ALL,
    PERM_VIEW_DEPT,
    PERM_VIEW_OWN,
    BoardGrant,
)
from auth.identity import DepartmentResolver
from auth.session import SESSION_COOKIE_NAME, Principal, encode_session
from tests.conftest import TEST_SECRET
from tests.test_api import FakeDirectory


PROJECTS = [
    ("AB300", {"code": "AB300", "name": "阿巴帕肽注射液", "dept": "化学研究一室",
               "owner": "杨琳", "team": ["杨琳"]}),
    ("CR287/CA288", {"code": "CR287/CA288", "name": "卡替拉韦/利匹韦林",
                     "dept": "化学研究一室", "owner": "李二永", "team": ["李二永"]}),
    ("SE322", {"code": "SE322", "name": "司美诺肽注射剂（欧美）", "dept": "化学研究三室",
               "owner": "管静", "team": ["管静"]}),
]


class FakeEngine:
    """替代真实库：项目主数据固定，台账在内存里。"""

    def __init__(self, km_rows=None):
        self.km = km_rows or {}
        self.saved = []
        self.deleted = []

    def fetch_dataset_rows_with_keys(self, datasets=None):
        return {"projects": list(PROJECTS)}

    def fetch_km_rows(self, datasets, codes=None):
        out = {}
        for name in datasets:
            pairs = self.km.get(name, [])
            if codes is not None:
                allowed = set(codes)
                pairs = [p for p in pairs if str(p[1].get("code")) in allowed]
            if pairs:
                out[name] = list(pairs)
        return out

    def fetch_km_row(self, dataset, row_key):
        for key, row in self.km.get(dataset, []):
            if key == row_key:
                return dict(row)
        return None

    def save_km_row(self, dataset, row_key, payload, actor, actor_name=""):
        self.saved.append((dataset, row_key, payload, actor, actor_name))
        return None

    def delete_km_row(self, dataset, row_key, actor, actor_name=""):
        self.deleted.append((dataset, row_key, actor, actor_name))
        return True

    def km_row_counts(self, datasets, codes=None):
        grouped = self.fetch_km_rows(datasets, codes)
        return {name: len(pairs) for name, pairs in grouped.items()}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def engine(monkeypatch):
    fake = FakeEngine()
    monkeypatch.setattr(routes_km, "engine", fake)
    monkeypatch.setattr(routes_km.km_specialty, "fetch_stability_alerts", lambda codes: [])
    return fake


def _login(client, monkeypatch, permissions, *, name="管静", role="项目负责人", dept=None):
    grant = BoardGrant(
        user_id="uid-1", display_name=name, role=role, board_role=role,
        permissions=frozenset(permissions),
    )
    monkeypatch.setattr(deps, "PERMISSIONS", FakeDirectory({"uid-1": grant}))
    monkeypatch.setattr(deps, "DEPARTMENTS", DepartmentResolver(resolver=lambda ids: [
        {"user_id": next(iter(ids)), "department_name": dept, "lookup_status": "OK"}
    ]))
    client.cookies.set(
        SESSION_COOKIE_NAME,
        encode_session(Principal("uid-1", name, ("uid-1",)), secret=TEST_SECRET, max_age=3600),
    )
    return grant


# ---------------------------------------------------------------------------
# 注册：关键指标绝不能混进 V6 的 12 张底单
# ---------------------------------------------------------------------------
def test_km_datasets_are_not_registered_as_board_datasets():
    """混进去 payload 就会把台账整块注入首屏，按需拉取（决策 1）就白做了。"""
    from data import km
    from data.datasets import DATASET_NAMES
    assert not (km.KM_DATASETS & set(DATASET_NAMES))


def test_board_payload_only_reads_the_twelve_ledgers(monkeypatch):
    from data import payload
    from data.datasets import DATASET_NAMES, META_DATASET

    seen = {}

    def spy(datasets=None):
        seen["datasets"] = datasets
        return {"projects": [(k, r, 1) for k, r in PROJECTS]}

    # 05 的首屏读取带行版本号（并发控制用），所以探针挂在 with_versions 这个上；
    # 断言的意图不变：关键指标的台账不能跟着首屏被全量读出来。
    monkeypatch.setattr(payload.engine, "fetch_dataset_rows_with_versions", spy)
    monkeypatch.setattr(payload.engine, "fetch_row_edits", lambda: {})
    payload.build_board_payload("all", None, None)
    assert set(seen["datasets"]) == set(DATASET_NAMES) | {META_DATASET}


# ---------------------------------------------------------------------------
# meta：项目清单与拆分
# ---------------------------------------------------------------------------
def test_meta_needs_a_grant(client, monkeypatch, engine):
    _login(client, monkeypatch, ())
    assert client.get("/api/km/meta").status_code == 403


def test_meta_splits_the_merged_project_into_two(client, monkeypatch, engine):
    """CR287/CA288 在关键指标里按两个项目呈现（成本底单本就分开记）。"""
    _login(client, monkeypatch, (PERM_VIEW_ALL,))
    codes = [p["code"] for p in client.get("/api/km/meta").json()["projects"]]
    assert "CR287" in codes and "CA288" in codes
    assert "CR287/CA288" not in codes


def test_split_children_point_back_at_the_master_row(client, monkeypatch, engine):
    _login(client, monkeypatch, (PERM_VIEW_ALL,))
    by_code = {p["code"]: p for p in client.get("/api/km/meta").json()["projects"]}
    assert by_code["CA288"]["parent"] == "CR287/CA288"
    assert by_code["AB300"]["parent"] == ""


def test_every_project_shows_its_master_data_name(client, monkeypatch, engine):
    """2026-09-17 决定：AB300 也照常显示名称，与其它项目保持一致。"""
    _login(client, monkeypatch, (PERM_VIEW_ALL,))
    by_code = {p["code"]: p for p in client.get("/api/km/meta").json()["projects"]}
    assert by_code["AB300"]["name"] == "阿巴帕肽注射液"
    assert by_code["SE322"]["name"] == "司美诺肽注射剂（欧美）"


def test_meta_lists_all_fourteen_modules_all_open_for_filling(client, monkeypatch, engine):
    _login(client, monkeypatch, (PERM_VIEW_ALL,))
    modules = client.get("/api/km/meta").json()["modules"]
    assert len(modules) == 14
    assert all(m["enabled"] for m in modules)
    # 2026-09-17 按 8765 真实 schema 重写后，14 个都是确认过的字段，不再有建议稿
    assert not [m for m in modules if m["draft"]]


def test_every_module_declares_fields(client, monkeypatch, engine):
    """每个模块都要有字段；锚点可以为空，但填了就必须指向真实列。"""
    _login(client, monkeypatch, (PERM_VIEW_ALL,))
    for m in client.get("/api/km/meta").json()["modules"]:
        assert m["fields"], m["key"]
        if m["anchorField"]:
            assert any(f["key"] == m["anchorField"] for f in m["fields"]), m["key"]


def test_a_module_without_a_date_anchor_still_accepts_filling(client, monkeypatch, engine):
    """稳定性在旧系统里没有计划日列，不产生到期预警，但照样能填。"""
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    response = client.post("/api/km/stb", json={"code": "AB300", "values": {
        "type": "加速", "spec": "1g", "temp": "40℃", "rh": "75%",
    }})
    assert response.status_code == 200
    assert engine.saved[-1][0] == "km_stability"


def test_the_equipment_chain_matches_the_source_system(client, monkeypatch, engine):
    """12 步链与卡点直接取自 8765 的 STEPS_EQUIP，不是我方拟稿。"""
    _login(client, monkeypatch, (PERM_VIEW_ALL,))
    eq = [m for m in client.get("/api/km/meta").json()["modules"] if m["key"] == "eq"][0]
    assert len(eq["chain"]) == 12
    assert eq["chain"][0] == "需求评估" and eq["chain"][-1] == "4Q验证"
    assert eq["chain"][eq["chainGate"]] == "付款"


# ---------------------------------------------------------------------------
# 可见范围
# ---------------------------------------------------------------------------
def test_own_scope_only_sees_own_projects(client, monkeypatch, engine):
    _login(client, monkeypatch, (PERM_VIEW_OWN,))
    codes = [p["code"] for p in client.get("/api/km/meta").json()["projects"]]
    assert codes == ["SE322"]


def test_dept_scope_can_read_a_split_child_code(client, monkeypatch, engine):
    """关键回归：可见代码集合来自项目主数据，里面没有 CA288。

    不把拆分子代码一并放行的话，CR287 / CA288 的台账会被整批判为不可见。
    """
    engine.km["km_ref"] = [("km-1", {"code": "CA288", "batch_no": "第1批", "exp_date": "2027-06-30"})]
    _login(client, monkeypatch, (PERM_VIEW_DEPT,), name="李二永", role="科室主任",
           dept="化学研究一室")
    response = client.get("/api/km/ref", params={"code": "CA288"})
    assert response.status_code == 200
    assert [r["batch_no"] for r in response.json()["rows"]] == ["第1批"]


def test_own_scope_cannot_read_another_departments_split_child(client, monkeypatch, engine):
    engine.km["km_ref"] = [("km-1", {"code": "CA288", "batch_no": "第1批", "exp_date": "2027-06-30"})]
    _login(client, monkeypatch, (PERM_VIEW_OWN,))          # 管静 → 只有 SE322
    assert client.get("/api/km/ref", params={"code": "CA288"}).status_code == 404


def test_reading_an_invisible_project_is_indistinguishable_from_a_missing_one(
        client, monkeypatch, engine):
    """两者都回 404，否则可以拿它探测全所项目清单。"""
    _login(client, monkeypatch, (PERM_VIEW_OWN,))
    hidden = client.get("/api/km/ref", params={"code": "AB300"})
    missing = client.get("/api/km/ref", params={"code": "NOT-A-PROJECT"})
    assert hidden.status_code == missing.status_code == 404
    assert hidden.json()["detail"] == missing.json()["detail"]


def test_rows_require_a_project_code(client, monkeypatch, engine):
    """不带 code 就不给数据——这是按需拉取的关键，否则又变成整表下发。"""
    _login(client, monkeypatch, (PERM_VIEW_ALL,))
    assert client.get("/api/km/ref").status_code == 422


def test_unknown_module_is_404(client, monkeypatch, engine):
    _login(client, monkeypatch, (PERM_VIEW_ALL,))
    assert client.get("/api/km/nope", params={"code": "AB300"}).status_code == 404


# ---------------------------------------------------------------------------
# 写：权限位与字段校验
# ---------------------------------------------------------------------------
def _new_ref(**kw):
    values = {"batch_no": "第1批", "exp_date": "2027-06-30", "import_permit": "已办理"}
    values.update(kw)
    return {"code": "AB300", "values": values}


def test_create_needs_the_report_permission(client, monkeypatch, engine):
    _login(client, monkeypatch, (PERM_VIEW_ALL,))       # 能看不能填
    assert client.post("/api/km/ref", json=_new_ref()).status_code == 403


def test_create_writes_the_row(client, monkeypatch, engine):
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    response = client.post("/api/km/ref", json=_new_ref())
    assert response.status_code == 200
    dataset, row_key, payload, actor, actor_name = engine.saved[0]
    assert dataset == "km_ref"
    assert row_key.startswith("km-")
    assert payload["code"] == "AB300" and payload["batch_no"] == "第1批"
    assert actor == "uid-1" and actor_name == "管静"


def test_create_rejects_a_project_outside_the_scope(client, monkeypatch, engine):
    _login(client, monkeypatch, (PERM_VIEW_OWN, PERM_EDIT_EXPORT))   # 管静 → 只有 SE322
    assert client.post("/api/km/ref", json=_new_ref()).status_code == 404
    assert engine.saved == []


def test_unknown_fields_are_rejected(client, monkeypatch, engine):
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    response = client.post("/api/km/ref", json=_new_ref(sneaky="x"))
    assert response.status_code == 422
    assert "sneaky" in response.json()["detail"]


def test_required_fields_are_enforced(client, monkeypatch, engine):
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    response = client.post("/api/km/ref", json={"code": "AB300", "values": {"spec": "10mg"}})
    assert response.status_code == 422
    assert "批号" in response.json()["detail"] and "有效期至" in response.json()["detail"]


def test_bad_date_format_is_rejected(client, monkeypatch, engine):
    """锚点字段格式不统一，预警就会静默失效，所以在写入口就挡住。"""
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    response = client.post("/api/km/ref", json=_new_ref(exp_date="2027/06/30"))
    assert response.status_code == 422
    assert "YYYY-MM-DD" in response.json()["detail"]


def test_the_bottleneck_deadline_is_a_date_not_a_month(client, monkeypatch, engine):
    """真实 schema 的目标解决日是 date 列，不是月份。"""
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    body = {"code": "AB300", "values": {"title": "方法转移逾期", "owner": "颜易凤",
                                        "status": "未解决", "deadline": "2026-12"}}
    assert client.post("/api/km/bn", json=body).status_code == 422
    body["values"]["deadline"] = "2026-12-31"
    assert client.post("/api/km/bn", json=body).status_code == 200


def test_enum_values_are_checked(client, monkeypatch, engine):
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    response = client.post("/api/km/ref", json=_new_ref(import_permit="在办"))
    assert response.status_code == 422
    # 真实选项是四个（已办理/办理中/未办理/不需要），不是我原先拟的两个
    assert "办理中" in response.json()["detail"]
    assert "不需要" in response.json()["detail"]


def test_chain_stores_a_completion_date_per_step(client, monkeypatch, engine):
    """每一步各存自己的完成日期，定长十格，空串表示未完成。"""
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    sent = [""] * 10
    sent[0] = "2026-03-01"
    sent[1] = "2026-03-20"
    client.post("/api/km/ref", json=_new_ref(steps=sent))
    assert engine.saved[-1][2]["steps"] == sent


def test_chain_step_dates_are_validated(client, monkeypatch, engine):
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    bad = [""] * 10
    bad[2] = "2026/03/01"
    response = client.post("/api/km/ref", json=_new_ref(steps=bad))
    assert response.status_code == 422
    assert "第 3 步「签订合同」" in response.json()["detail"]


def test_an_old_integer_chain_is_upgraded_in_place(client, monkeypatch, engine):
    """改版前存的是"完成到第 N 步"的计数，读到时就地升级成十格数组。"""
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    client.post("/api/km/ref", json=_new_ref(steps=4))
    assert engine.saved[-1][2]["steps"] == [""] * 10


def test_the_gate_step_date_fills_the_import_permit_field(client, monkeypatch, engine):
    """第 5 步「进口批件下发」的完成日期就是进口批件下发时间，不用填两遍。"""
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    sent = [""] * 10
    sent[4] = "2026-07-01"
    client.post("/api/km/ref", json=_new_ref(steps=sent))
    assert engine.saved[-1][2]["permit_eta"] == "2026-07-01"


def test_clearing_the_gate_step_clears_the_permit_field(client, monkeypatch, engine):
    engine.km["km_ref"] = [("km-1", {"code": "AB300", "batch_no": "第1批", "exp_date": "2027-06-30",
                                     "permit_eta": "2026-07-01", "steps": [""] * 10})]
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    client.patch("/api/km/ref/km-1", json={"code": "AB300", "values": {"steps": [""] * 10}})
    assert engine.saved[-1][2]["permit_eta"] == ""


def test_no_module_declares_an_attachment_column():
    """8765 的附件不在台账列里，走 attach_*.json 单独存。

    所以按真实字段重写后附件列消失了——附件能力仍要做，但属于独立的
    上传接口，不是某个专项的一个字段。
    """
    from data import km
    assert not [f for m in km.MODULES for f in m.fields if f.kind == "attach"]


def test_required_fields_are_enforced_on_every_module(client, monkeypatch, engine):
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    response = client.post("/api/km/fda", json={"code": "AB300", "values": {}})
    assert response.status_code == 422
    assert "迎检风险点" in response.json()["detail"]
    assert engine.saved == []


# ---------------------------------------------------------------------------
# 改 / 删
# ---------------------------------------------------------------------------
def test_update_merges_onto_the_stored_row(client, monkeypatch, engine):
    engine.km["km_ref"] = [("km-1", {"code": "AB300", "batch_no": "第1批",
                                     "exp_date": "2027-06-30", "mfr": "原研"})]
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    sent = [""] * 10
    sent[0] = "2026-03-01"
    response = client.patch("/api/km/ref/km-1",
                            json={"code": "AB300", "values": {"steps": sent}})
    assert response.status_code == 200
    saved = engine.saved[-1][2]
    assert saved["steps"] == sent
    assert saved["mfr"] == "原研"          # 没送的字段保持原值，不被清空


def test_update_cannot_move_a_row_to_an_invisible_project(client, monkeypatch, engine):
    engine.km["km_ref"] = [("km-1", {"code": "SE322", "batch_no": "第1批", "exp_date": "2027-06-30"})]
    _login(client, monkeypatch, (PERM_VIEW_OWN, PERM_EDIT_EXPORT))   # 管静 → 只有 SE322
    response = client.patch("/api/km/ref/km-1",
                            json={"code": "AB300", "values": {"batch_no": "第1批"}})
    assert response.status_code == 404
    assert engine.saved == []


def test_delete_needs_the_report_permission(client, monkeypatch, engine):
    engine.km["km_ref"] = [("km-1", {"code": "AB300", "batch_no": "第1批", "exp_date": "2027-06-30"})]
    _login(client, monkeypatch, (PERM_VIEW_ALL,))
    assert client.delete("/api/km/ref/km-1").status_code == 403
    assert engine.deleted == []


def test_delete_removes_a_visible_row(client, monkeypatch, engine):
    engine.km["km_ref"] = [("km-1", {"code": "AB300", "batch_no": "第1批", "exp_date": "2027-06-30"})]
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    assert client.delete("/api/km/ref/km-1").status_code == 200
    assert engine.deleted[0][:2] == ("km_ref", "km-1")


def test_delete_refuses_a_row_outside_the_scope(client, monkeypatch, engine):
    engine.km["km_ref"] = [("km-1", {"code": "AB300", "batch_no": "第1批", "exp_date": "2027-06-30"})]
    _login(client, monkeypatch, (PERM_VIEW_OWN, PERM_EDIT_EXPORT))
    assert client.delete("/api/km/ref/km-1").status_code == 404
    assert engine.deleted == []


# ---------------------------------------------------------------------------
# 预警接口
# ---------------------------------------------------------------------------
def test_alerts_are_limited_to_the_visible_scope(client, monkeypatch, engine):
    engine.km["km_ref"] = [
        ("km-1", {"code": "AB300", "batch_no": "第1批", "exp_date": "2020-01-01"}),
        ("km-2", {"code": "SE322", "batch_no": "第1批", "exp_date": "2020-01-01"}),
    ]
    _login(client, monkeypatch, (PERM_VIEW_OWN,))          # 管静 → 只有 SE322
    payload = client.get("/api/alerts").json()
    assert [a["code"] for a in payload["alerts"]] == ["SE322"]


def test_alerts_carry_badge_counts(client, monkeypatch, engine):
    engine.km["km_ref"] = [("km-1", {"code": "AB300", "batch_no": "第1批", "exp_date": "2020-01-01"})]
    _login(client, monkeypatch, (PERM_VIEW_ALL,))
    payload = client.get("/api/alerts").json()
    assert payload["counts"]["badge"] == 1
    assert payload["alerts"][0]["moduleTitle"] == "参比制剂"


def test_alerts_need_a_grant(client, monkeypatch, engine):
    _login(client, monkeypatch, ())
    assert client.get("/api/alerts").status_code == 403


@pytest.mark.parametrize("person", ["张三", "李四"])
@pytest.mark.parametrize("code", ["CO1", "CA288"])
def test_each_co_owner_can_edit_only_visible_km_rows(client, monkeypatch, engine, person, code):
    project_code="CO1" if code=="CO1" else "CR287/CA288"
    monkeypatch.setattr(engine,"fetch_dataset_rows_with_keys",lambda datasets=None:{"projects":[
        (project_code,{"code":project_code,"owner":"张三、李四","team":[]})]})
    engine.km["km_ref"]=[("shared-row",{"code":code,"batch_no":"原批号","exp_date":"2027-06-30"})]
    _login(client,monkeypatch,(PERM_VIEW_OWN,PERM_EDIT_EXPORT),name=person)
    assert client.get("/api/km/ref",params={"code":code}).status_code==200
    response=client.patch("/api/km/ref/shared-row",json={"code":code,"values":{"batch_no":"更新批号"}})
    assert response.status_code==200,response.text
    assert engine.saved[-1][2]["batch_no"]=="更新批号"
    assert engine.saved[-1][-1]==person
    _login(client,monkeypatch,(PERM_VIEW_OWN,PERM_EDIT_EXPORT),name="李")
    assert client.get("/api/km/ref",params={"code":code}).status_code==404
    assert client.patch("/api/km/ref/shared-row",json={"code":code,"values":{"batch_no":"越权"}}).status_code==404
    assert len(engine.saved)==1


def test_saved_completion_clears_only_matching_alert_and_get_is_read_only(client, monkeypatch, engine):
    engine.km["km_fda"] = [
        ("done-next", {"code": "AB300", "title": "待关闭", "due": "2020-01-01", "status": "进行中"}),
        ("still-open", {"code": "AB300", "title": "仍有风险", "due": "2020-01-01", "status": "进行中"}),
    ]
    _login(client, monkeypatch, (PERM_VIEW_ALL, PERM_EDIT_EXPORT))
    before = client.get("/api/alerts").json()
    assert before["counts"]["badge"] == 2
    assert engine.saved == [] and engine.deleted == []

    def save(dataset, row_key, payload, actor, actor_name=""):
        engine.saved.append((dataset, row_key, payload, actor, actor_name))
        engine.km[dataset] = [(key, dict(payload) if key == row_key else row)
                              for key, row in engine.km[dataset]]
    monkeypatch.setattr(engine, "save_km_row", save)
    result = client.patch("/api/km/fda/done-next",
                          json={"code": "AB300", "values": {"status": "已完成"}})
    assert result.status_code == 200, result.text
    after = client.get("/api/alerts").json()
    assert after["counts"]["badge"] == 1
    assert [a["rowKey"] for a in after["alerts"]] == ["still-open"]
    assert len(engine.saved) == 1 and engine.deleted == []


def test_merged_alerts_keep_scope_and_do_not_merge_stability_quality_risks(client, monkeypatch, engine):
    engine.km["km_equipment"] = [
        (key, {"code": code, "name": "同名设备", "need_date": "2020-01-01",
               "promise_date": "2020-01-01", "steps": ["2020-01-01"] * 6 + [""] * 6})
        for key, code in [("visible", "SE322"), ("hidden", "AB300")]
    ]
    quality = [
        {"level": "bad", "module": "stb", "code": "SE322", "rowKey": "长期",
         "title": metric, "detail": "超限"}
        for metric in ["含量", "杂质"]
    ]
    monkeypatch.setattr(routes_km.km_specialty, "fetch_stability_alerts", lambda codes: quality)
    _login(client, monkeypatch, (PERM_VIEW_OWN,))
    payload = client.get("/api/alerts").json()
    assert payload["counts"]["badge"] == 3
    assert all(a["code"] == "SE322" for a in payload["alerts"])
    assert len(payload["alerts"][0]["reasons"]) == 3
    assert [a["title"] for a in payload["alerts"][1:]] == ["含量", "杂质"]
    assert engine.saved == [] and engine.deleted == []
