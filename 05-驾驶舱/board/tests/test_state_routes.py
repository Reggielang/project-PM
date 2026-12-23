# -*- coding: utf-8 -*-
"""写回接口：每个写操作都必须独立校验权限位。"""
from __future__ import annotations

from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from api import deps, routes_state
from api.main import app
from auth.permissions import (
    PERM_DIRECT,
    PERM_EXPORT_MONTHLY,
    PERM_EDIT_EXPORT,
    PERM_VIEW_ALL,
    PERM_VIEW_OWN,
    BoardGrant,
)
from auth.session import SESSION_COOKIE_NAME, Principal, encode_session
from db import engine
from tests.conftest import TEST_SECRET
from tests.test_api import FakeDirectory


@pytest.fixture
def client():
    return TestClient(app)


def _login(client, monkeypatch, permissions, role="PMO", board_role="项目管理员(PMO)"):
    """默认以 PMO 登录。要测按角色的列权限就把 board_role 换掉（见 PRIORITY_ADMIN_ROLES）。"""
    grant = BoardGrant(
        user_id="uid-1",
        display_name="管静",
        role=role,
        board_role=board_role,
        permissions=frozenset(permissions),
    )
    monkeypatch.setattr(deps, "PERMISSIONS", FakeDirectory({"uid-1": grant}))
    client.cookies.set(
        SESSION_COOKIE_NAME,
        encode_session(Principal("uid-1", "管静", ("uid-1",)), secret=TEST_SECRET, max_age=3600),
    )


class RecordingEngine:
    """替代真实数据库，记录被调用的写操作。"""

    def __init__(self):
        self.edits = None
        self.rows = []
        self.state = None
        self.log = None
        self.shared = {}
        self.datasets = {}
        self.expect_tokens = []
        self.files = []
        self.existing = {}
        self.merged = []
        # 已经被占掉的 (dataset, row_key)，用来测重号那条路。
        self.taken = set()

    def apply_row_edits(self, changes, actor, actor_name=""):
        self.edits = (changes, actor, actor_name)

    # /api/rows 走的是 create_dataset_row：它判重（主键是人填的那几张表会撞）、
    # 会把软删过的同名行复活，并留一条历史。append_dataset_row 是裸 INSERT，不再用了。
    DuplicateRowKey = engine.DuplicateRowKey

    def create_dataset_row(self, dataset, row_key, payload, actor, actor_name=""):
        if (dataset, row_key) in self.taken:
            raise engine.DuplicateRowKey(dataset, row_key)
        self.rows.append((dataset, row_key, payload, actor))
        return row_key

    def save_user_state(self, user_id, state):
        self.state = (user_id, state)

    def append_action_log(self, user_id, entries):
        self.log = (user_id, entries)
        return len(entries)

    def fetch_shared_state(self, key):
        stored = self.shared.get(key)      # save 存的是 (payload, updated_by)
        return stored[0] if stored else None

    def save_shared_state(self, key, payload, updated_by):
        self.shared[key] = (payload, updated_by)

    def replace_dataset(self, name, rows, updated_by=None, expect_token=None):
        # expect_token 是整表导入的并发保护：调用方读到这张表时的指纹。
        # 这个假 engine 不模拟冲突，只把它记下来，好让用例断言路由确实传了。
        self.expect_tokens.append((name, expect_token))
        self.datasets[name] = list(rows)
        return len(self.datasets[name])

    def dataset_tokens(self, datasets):
        return {name: "tok-" + name for name in datasets}

    def save_file(self, kind, filename, **kwargs):
        self.files.append(dict(kind=kind, filename=filename, **kwargs))
        return len(self.files)

    def fetch_dataset_rows_with_keys(self, datasets=None):
        if datasets is None:
            return self.existing
        return {name: self.existing.get(name, []) for name in datasets}

    def refresh_finance(self, actor):
        from data import spend
        rows = self.fetch_dataset_rows_with_keys(("projects", "monthly", "meta"))
        meta = dict(rows.get("meta", [])).get("meta", {})
        result = spend.recompute([r for _k, r in rows.get("projects", [])],
                                 [r for _k, r in rows.get("monthly", [])],
                                 baseline=meta.get("financeBaseline"))
        written = self.merge_payload_fields("projects", result["updates"], actor)
        self.merge_payload_fields("meta", {"meta": result["meta"]}, actor)
        return {"year": result["year"], "projects": written, "meta": result["meta"], **result["report"]}

    def merge_payload_fields(self, dataset, updates, actor):
        self.merged.append((dataset, updates, actor))
        return len(updates)

    def latest_snapshot_hash(self, dataset):
        for row in reversed(self.files):
            if row["kind"] == "snapshot" and row.get("dataset") == dataset:
                return row.get("content_hash")
        return None

    def list_files(self, limit=100, owner=None, *, it_access=False, engineering_access=False):
        return [
            dict(row, id=index + 1, created_at=None,
                 xlsx_bytes=len(row.get("content_xlsx") or b""))
            for index, row in enumerate(self.files)
            if ((row.get("dataset") == "it_projects" and it_access) or
                (row.get("dataset") == "engineering_worklist" and engineering_access) or
                (row.get("dataset") not in {"it_projects", "engineering_worklist"} and
                 (owner is None or row.get("created_by") == owner)))
        ]

    def fetch_file(self, file_id, owner=None, *, it_access=False, engineering_access=False):
        if not (1 <= file_id <= len(self.files)):
            return None
        row = self.files[file_id - 1]
        if row.get("dataset") == "engineering_worklist":
            return dict(row, id=file_id) if engineering_access else None
        if row.get("dataset") == "it_projects":
            return dict(row, id=file_id) if it_access else None
        if owner is not None and row.get("created_by") != owner:
            return None
        return dict(row, id=file_id)


@pytest.fixture
def fake_engine(monkeypatch):
    recorder = RecordingEngine()
    monkeypatch.setattr(routes_state, "engine", recorder)
    return recorder


@pytest.fixture(autouse=True)
def visible_rows(monkeypatch):
    """写接口现在要先算「这一行我改不改得了」，会去读可见集合。

    用例不连库，所以在这里打桩。默认放行 P1/P2 两个项目、goals 与 issues 各两行；
    要测越权就在用例里把这个 fixture 的返回改掉。
    """
    payload = {
        "data": {"projects": [{"code": "P1"}, {"code": "P2"}]},
        "rowKeys": {
            "projects": ["P1", "P2"],
            "goals": ["P1|获得批件"],
            # achieve 不按项目隔离，但它现在是可编辑表，rowKeys 得有它，
            # 否则写侧的 _check_row_visible 会把每一次改动都判成越权。
            "achieve": ["获得批件|制剂"],
            "issues": ["#3", "#7"],
            "risks": ["#0"],
        },
        "edits": {},
    }
    monkeypatch.setattr(routes_state, "build_board_payload",
                        lambda scope, dept, person, allowed_datasets=None: payload)
    return payload


def test_edits_need_the_report_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL])
    response = client.post("/api/edits", json={"changes": [{"dataset": "projects", "rowKey": "P1", "patch": {"name": "x"}}]})
    assert response.status_code == 403
    assert fake_engine.edits is None


def test_edits_are_written_per_row_with_the_session_actor(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "projects", "rowKey": "P1", "patch": {"name": "新名"}},
        {"dataset": "issues", "rowKey": "#3", "patch": None},
    ]})
    assert response.status_code == 200
    changes, actor, actor_name = fake_engine.edits
    assert actor == "uid-1" and actor_name == "管静"
    assert changes == [
        {"dataset": "projects", "rowKey": "P1", "patch": {"name": "新名"}, "version": None},
        {"dataset": "issues", "rowKey": "#3", "patch": None, "version": None},
    ]


def test_edits_reject_unknown_or_non_editable_datasets(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert client.post("/api/edits", json={"changes": [{"dataset": "nope", "rowKey": "a", "patch": {}}]}).status_code == 422
    # 守「非可编辑表一律 422」这条线的表换过两次：people 从底单详情页那一版起可编辑，
    # achieve 从「年度目标类型开维护入口」那一版起可编辑。现在用成本底单——它的数
    # 由月度投入加和写回，没有手改入口。
    assert client.post("/api/edits", json={"changes": [{"dataset": "cost", "rowKey": "a", "patch": {}}]}).status_code == 422
    assert fake_engine.edits is None


# 字段名过了白名单，值还得是那个字段该有的样子。2026-09-21 实测：没有这一层时
# 可以把本月投入写成 "abc"、完成进度写成 9999、实际完成日写成「随便填」、
# 科室人数写成一个字典——14 种非法值一条都没被拦下，全部落库。
@pytest.mark.parametrize("patch,hint", [
    ({"totB": "很多钱"}, "要填数字"),
    ({"totB": True}, "要填数字"),           # bool 是 int 的子类，不挡会当成 1 存进去
    ({"pw": 99999}, "不能大于"),
    ({"dur": -5}, "不能小于"),
    ({"start": "随便填"}, "YYYY-MM-DD"),
    ({"start": "2026-13-45"}, "真实存在"),
    ({"name": "x" * 600}, "不能超过"),
    ({"tech": "张三"}, "要填一组人名"),      # 人名列表必须是数组
    ({"tech": [1, 2]}, "人名要是文本"),
])
def test_edits_reject_values_that_do_not_fit_the_field(client, monkeypatch, fake_engine, patch, hint):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={
        "changes": [{"dataset": "projects", "rowKey": "P1", "patch": patch}]})
    assert response.status_code == 422, response.text
    assert hint in response.json()["detail"], response.text
    assert fake_engine.edits is None, "一条都不能落库"


@pytest.mark.parametrize("dataset,row_key,patch,ok", [
    # 同名字段在不同底单里值域不一样，不能只按字段名判。
    ("goals", "P1|获得批件", {"status": "滞后完成"}, True),
    ("goals", "P1|获得批件", {"status": "已闭环"}, False),      # 那是问题闭环的状态
    ("issues", "#3", {"status": "进行中"}, True),
    ("issues", "#3", {"status": "已完成"}, False),          # 那是年度目标的状态
    ("issues", "#3", {"status": "持续跟进"}, False),        # 清洗掉的旧值，锁上之后不再收
    ("risks", "#0", {"level": "高"}, True),
    ("risks", "#0", {"level": "超高"}, False),
    ("issues", "#3", {"prio": "中"}, True),
    ("issues", "#3", {"prio": "特急"}, False),
])
def test_enum_values_are_checked_per_dataset(client, monkeypatch, fake_engine, dataset, row_key, patch, ok):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={
        "changes": [{"dataset": dataset, "rowKey": row_key, "patch": patch}]})
    if ok:
        assert response.status_code == 200, response.text
    else:
        assert response.status_code == 422, response.text
        assert "不在可选范围内" in response.json()["detail"]
        assert fake_engine.edits is None


@pytest.mark.parametrize("value,ok", [
    ("发补阶段", True),
    ("发补阶段、已获批", True),               # 多选组合，逐项校
    ("已备案、待获批、申报资料撰写及稳定性考察", True),
    ("发补阶段、随便一个阶段", False),         # 组合里混进一个值域外的
    ("随便一个阶段", False),
])
def test_multi_select_enums_are_checked_per_part(client, monkeypatch, fake_engine, value, ok):
    """项目阶段存的是顿号分隔的多选，整串比对会把合法组合全判成非法。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={
        "changes": [{"dataset": "projects", "rowKey": "P1", "patch": {"stage": value}}]})
    assert (response.status_code == 200) is ok, response.text


def test_enum_values_cover_what_the_form_dropdowns_offer():
    """值域不能比页面上点得到的窄。

    只按「库里已经出现过的值」定值域，会漏掉下拉里有、但还没人用过的选项。
    2026-09-21 实测漏了 9 个问题类别——其中「批示事项」是批示转问题**程序自动写**的，
    锁窄了那个功能会直接 422 挂掉，而且现场看不出跟枚举有关。

    这两份清单在 meta 里（issueCats / subtypes），页面的下拉直接读它。改了那边就要
    改 ENUM_RULES，这个用例是那道闸。
    """
    from data.datasets import ENUM_RULES

    # 与库里 meta 一致（2026-09-21 读取）。meta 加了新选项，这里要跟着加。
    issue_cats = {"项目相关", "AI相关", "知识萃取", "立项评估", "质量管理", "设备管理",
                  "人员招聘", "人效测算", "欧洲GMP检查", "采购", "设备及车间建设",
                  "注册", "专利", "IT", "土建", "工程", "批示事项"}
    subtypes = {"固体制剂", "普通制剂", "复杂制剂", "改良新药", "辅料", "原料药"}

    missing_cats = issue_cats - set(ENUM_RULES["issues.cat"]["values"])
    assert not missing_cats, f"下拉里有、值域里没有：{sorted(missing_cats)}"
    missing_subs = subtypes - set(ENUM_RULES["projects.sub"]["values"])
    assert not missing_subs, f"下拉里有、值域里没有：{sorted(missing_subs)}"
    assert "批示事项" in ENUM_RULES["issues.cat"]["values"], \
        "批示转问题是程序写的，漏了它那个功能直接挂"


def test_enum_values_cover_every_value_currently_in_the_database():
    """值域必须罩住全部存量取值，否则那几行的这一列会被锁死、再也存不回去。

    库里的实际取值见 scripts/normalize_enums.py 的扫描结果（2026-09-21：1159 个格子里
    只有 issues.status 的「持续跟进」1 处在值域外，已清洗）。这里守的是「以后有人
    收窄值域时必须先想清楚存量怎么办」。
    """
    from data.datasets import ENUM_RULES

    # 抽查几个关键值域，值来自当天的全库扫描。
    assert "固体制剂" in ENUM_RULES["projects.sub"]["values"], "2 行在用，收窄会锁死它们"
    assert "欧美客户" in ENUM_RULES["projects.src"]["values"], "4 行在用"
    assert "客户" in ENUM_RULES["projects.src"]["values"], "MDSY-1240 在用"
    assert "持续跟进" not in ENUM_RULES["issues.status"]["values"], "已洗成「进行中」"
    assert ENUM_RULES["projects.stage"].get("multi"), "项目阶段是多选，不标 multi 会误判"
    assert ENUM_RULES["projects.mkt"].get("multi"), "申报市场是多选"
    assert ENUM_RULES["projects.src"].get("multi"), "项目来源是多选"


def test_edits_accept_blank_values_so_a_cell_can_be_cleared(client, monkeypatch, fake_engine):
    """清空一个格子是正常操作：撤销完成日、删掉备注。空值不能被格式校验挡住。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "goals", "rowKey": "P1|获得批件", "patch": {"fin": None, "planLast": ""}}]})
    assert response.status_code == 200, response.text
    assert fake_engine.edits is not None


def test_edits_can_return_the_recomputed_payload(client, monkeypatch, fake_engine, visible_rows):
    """网格页保存后要把全站刷一遍：改一笔月度投入会连带项目年度支出、成本页 KPI。

    只更新改过的那一格，别的页面就停在改动之前——用户看到的是「存了但别处没变」。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    body = {"changes": [{"dataset": "projects", "rowKey": "P1", "patch": {"name": "新名"}}]}

    plain = client.post("/api/edits", json=body)
    assert plain.status_code == 200
    assert "payload" not in plain.json(), "不要的时候就别算，那是一整份数据"

    withp = client.post("/api/edits", json={**body, "withPayload": True})
    assert withp.status_code == 200
    assert withp.json()["payload"]["rowKeys"] == visible_rows["rowKeys"]


def test_edits_reject_bad_month_format(client, monkeypatch, fake_engine):
    """月份写歪一个字符，这条记录就挂不到任何月份上，月报窗口里看不见它。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    bad = client.post("/api/edits", json={"changes": [
        {"dataset": "issues", "rowKey": "#3", "patch": {"targetYm": "2026年9月"}}]})
    assert bad.status_code == 422 and "YYYY-MM" in bad.json()["detail"]
    ok = client.post("/api/edits", json={"changes": [
        {"dataset": "issues", "rowKey": "#3", "patch": {"targetYm": "2026-09"}}]})
    assert ok.status_code == 200, ok.text


def test_new_row_gets_a_generated_key(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/rows", json={"dataset": "issues", "payload": {"desc": "新问题"}})
    assert response.status_code == 200
    row_key = response.json()["rowKey"]
    assert row_key.startswith("new-")
    assert fake_engine.rows == [("issues", row_key, {"desc": "新问题"}, "uid-1")]


def test_new_project_row_uses_its_natural_key(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/rows", json={"dataset": "projects", "payload": {"code": "NEW01"}})
    assert response.json()["rowKey"] == "NEW01"


def test_user_state_needs_no_extra_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL])
    assert client.put("/api/user-state", json={"state": {"page": "cost"}}).status_code == 200
    assert fake_engine.state == ("uid-1", {"page": "cost"})


def test_log_actor_comes_from_the_session_not_the_client(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL])
    client.post("/api/log", json={"entries": [{"act": "编辑", "who": "冒充的人"}]})
    user_id, entries = fake_engine.log
    assert user_id == "uid-1"
    assert entries == [{"act": "编辑", "who": "冒充的人"}]  # 原样留存，但归属以 user_id 为准


def test_directives_need_the_direct_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL])
    assert client.put("/api/shared/directives", json={"payload": []}).status_code == 403
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_DIRECT])
    assert client.put("/api/shared/directives", json={"payload": [{"txt": "批示"}]}).status_code == 200
    assert fake_engine.shared["directives"][0] == [{"txt": "批示"}]


def test_ai_config_is_no_longer_writable_from_the_board(client, monkeypatch, fake_engine):
    """AI 配置改由后端 env 下发，前端不再有写入入口。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert client.put("/api/shared/ai", json={"payload": {"url": "x"}}).status_code == 404


def test_dataset_import_needs_the_edit_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL])       # 只能看，没有「编辑/导出」
    assert client.put("/api/datasets/projects", json={"rows": []}).status_code == 403
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.put("/api/datasets/projects", json={"rows": [{"code": "P1"}, {"code": "P2"}]})
    assert response.status_code == 200
    assert [key for key, _row in fake_engine.datasets["projects"]] == ["P1", "P2"]


def test_dataset_import_dedupes_repeated_keys(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    client.put("/api/datasets/projects", json={"rows": [{"code": "P1"}, {"code": "P1"}]})
    assert [key for key, _row in fake_engine.datasets["projects"]] == ["P1", "P1#1"]


# ---- 整表导入的并发保护（engine 那一层在 test_dataset_concurrency.py） ----

def test_import_passes_the_caller_token_down_to_the_engine(client, monkeypatch, fake_engine):
    """指纹得原样传到 engine，比对和写入在那儿是一个原子动作。

    路由层自己比对没有意义：「比完」和「写入」之间照样能插进来另一次导入。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    client.put("/api/datasets/projects", json={"rows": [{"code": "P1"}], "baseToken": "tok-abc"})
    assert fake_engine.expect_tokens == [("projects", "tok-abc")]


def test_import_returns_the_new_token_so_a_second_import_does_not_self_conflict(
    client, monkeypatch, fake_engine
):
    """不回传新指纹的话，同一个页面连导两次，第二次会撞上自己刚造成的变化。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.put("/api/datasets/projects", json={"rows": [{"code": "P1"}]})
    assert response.json()["token"] == "tok-projects"


def test_import_without_a_token_still_goes_through(client, monkeypatch, fake_engine):
    """老页面没有指纹可带。挡掉它只会让人一脸茫然，交给 engine 按无条件覆盖处理。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.put("/api/datasets/projects", json={"rows": [{"code": "P1"}]})
    assert response.status_code == 200
    assert fake_engine.expect_tokens == [("projects", None)]


def test_import_conflict_is_409_and_says_what_to_do(client, monkeypatch, fake_engine):
    """冲突不是故障：503「请稍后重试」会让人反复重试，反复把别人的改动覆盖掉。"""
    from db.engine import DatasetChanged

    def boom(name, rows, updated_by=None, expect_token=None):
        raise DatasetChanged(name, "uid-9", "2026-09-18 15:49:12")

    monkeypatch.setattr(fake_engine, "replace_dataset", boom, raising=False)
    # 路由里写的是 `except engine.DatasetChanged`，而 engine 这会儿是这个假对象，
    # 取不到这个名字的话 except 子句本身就抛 AttributeError（和 RowVersionConflict 同坑）。
    monkeypatch.setattr(fake_engine, "DatasetChanged", DatasetChanged, raising=False)
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.put("/api/datasets/projects", json={"rows": [{"code": "P1"}], "baseToken": "old"})

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert "2026-09-18 15:49:12" in detail, "要说清是什么时候被改的"
    assert "刷新" in detail, "要告诉人下一步干什么"
    assert "uid-9" not in detail, "actor 那列是钉钉 userId，不该摆给用户看"


def test_write_endpoints_require_login(client, monkeypatch, fake_engine):
    monkeypatch.setattr(deps, "PERMISSIONS", FakeDirectory({}))
    client.cookies.clear()
    for method, path, body in [
        ("post", "/api/edits", {"changes": []}),
        ("post", "/api/rows", {"dataset": "issues", "payload": {}}),
        ("put", "/api/user-state", {"state": {}}),
        ("post", "/api/log", {"entries": []}),
        ("put", "/api/shared/directives", {"payload": []}),
        ("put", "/api/datasets/projects", {"rows": []}),
    ]:
        assert getattr(client, method)(path, json=body).status_code == 401, path


def test_a_person_without_any_view_permission_cannot_write_either(client, monkeypatch, fake_engine):
    """没有任何查看权限的人连驾驶舱都进不去，写接口自然也应拒绝。"""
    _login(client, monkeypatch, [PERM_EDIT_EXPORT])
    assert client.post("/api/edits", json={"changes": []}).status_code == 403
    assert client.put("/api/datasets/projects", json={"rows": []}).status_code == 403


# ---- 导入导出留档 ----

def test_export_archive_needs_the_import_export_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL])
    body = {"category": "dataset", "filename": "底单全量_x.csv", "content": "a,b"}
    assert client.post("/api/files", json=body).status_code == 403
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert client.post("/api/files", json=body).status_code == 200
    assert fake_engine.files[0]["kind"] == "export"


def test_report_archive_uses_the_monthly_report_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    body = {"category": "report", "filename": "月度工作报告_2026-08.doc", "content": "<html></html>"}
    assert client.post("/api/files", json=body).status_code == 403
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EXPORT_MONTHLY])
    assert client.post("/api/files", json=body).status_code == 200


def test_csv_archive_also_stores_an_xlsx_copy(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    client.post("/api/files", json={
        "category": "dataset", "dataset": "projects",
        "filename": "底单全量_项目主数据底单_2026-08.csv", "content": "code,name\nP1,甲",
    })
    saved = fake_engine.files[0]
    assert saved["content_text"].startswith("code,name")
    assert saved["content_xlsx"][:2] == b"PK", "xlsx 是 zip 容器，应以 PK 开头"


def test_non_csv_export_keeps_the_text_only(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EXPORT_MONTHLY])
    client.post("/api/files", json={
        "category": "report", "filename": "月度工作报告_2026-08.doc", "content": "<html>x</html>",
    })
    assert fake_engine.files[0]["content_xlsx"] is None


def test_import_archives_the_original_csv(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.put("/api/datasets/projects", json={
        "rows": [{"code": "P1"}],
        "sourceText": "项目代码\nP1",
        "filename": "我的底单.csv",
    })
    assert response.status_code == 200
    assert response.json()["fileId"] is not None
    archived = fake_engine.files[0]
    assert archived["kind"] == "import"
    assert archived["filename"] == "我的底单.csv"
    assert archived["row_count"] == 1


def test_import_without_source_text_still_succeeds(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.put("/api/datasets/projects", json={"rows": [{"code": "P1"}]})
    assert response.status_code == 200
    assert response.json()["fileId"] is None
    assert fake_engine.files == []


def test_file_list_is_scoped_to_the_owner_without_view_all(client, monkeypatch, fake_engine):
    """留档可能是一份全量底单，非全量可见的人只能看到自己的。"""
    fake_engine.files.append({
        "kind": "export", "filename": "别人的导出.csv", "created_by": "someone-else",
        "content_text": "a", "content_xlsx": None, "dataset": None, "row_count": None,
        "created_by_name": "别人",
    })
    _login(client, monkeypatch, [PERM_VIEW_OWN, PERM_EDIT_EXPORT])
    assert client.get("/api/files").json()["files"] == []
    assert client.get("/api/files/1").status_code == 404
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert len(client.get("/api/files").json()["files"]) == 1
    assert client.get("/api/files/1").status_code == 200


def test_download_returns_xlsx_by_default_and_csv_on_request(client, monkeypatch, fake_engine):
    fake_engine.files.append({
        "kind": "export", "filename": "底单全量_x.csv", "created_by": "uid-1",
        "content_text": "a,b", "content_xlsx": b"PKfake", "dataset": None, "row_count": None,
        "created_by_name": "管静",
    })
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    xlsx = client.get("/api/files/1")
    assert xlsx.content == b"PKfake"
    assert "spreadsheetml" in xlsx.headers["content-type"]
    csv = client.get("/api/files/1?fmt=csv")
    assert csv.content.decode("utf-8-sig") == "a,b"


def test_import_snapshots_the_previous_rows_first(client, monkeypatch, fake_engine):
    """整表导入不可逆，覆盖前必须留一份快照，否则误导入无法回退。"""
    fake_engine.existing = {"projects": [("P1", {"code": "P1"}), ("P2", {"code": "P2"})]}
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    client.put("/api/datasets/projects", json={"rows": [{"code": "NEW"}]})
    snapshots = [f for f in fake_engine.files if f["kind"] == "snapshot"]
    assert len(snapshots) == 1
    assert snapshots[0]["row_count"] == 2
    assert "P1" in snapshots[0]["content_text"] and "P2" in snapshots[0]["content_text"]


def test_import_is_cancelled_when_the_snapshot_cannot_be_saved(client, monkeypatch, fake_engine):
    fake_engine.existing = {"projects": [("P1", {"code": "P1"})]}

    def explode(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(fake_engine, "save_file", explode)
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.put("/api/datasets/projects", json={"rows": [{"code": "NEW"}]})
    assert response.status_code == 503
    assert "projects" not in fake_engine.datasets, "快照失败时不应已经覆盖数据"


def test_repeated_import_of_the_same_data_stores_one_snapshot(client, monkeypatch, fake_engine):
    """反复导入同一份底单是常态，内容没变就不该反复存快照。"""
    fake_engine.existing = {"projects": [("P1", {"code": "P1"})]}
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    client.put("/api/datasets/projects", json={"rows": [{"code": "A"}]})
    client.put("/api/datasets/projects", json={"rows": [{"code": "B"}]})
    snapshots = [f for f in fake_engine.files if f["kind"] == "snapshot"]
    assert len(snapshots) == 1, "覆盖前数据没变，第二次不应再存快照"
    assert snapshots[0]["content_hash"]


def test_snapshot_is_stored_again_once_the_data_changes(client, monkeypatch, fake_engine):
    fake_engine.existing = {"projects": [("P1", {"code": "P1"})]}
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    client.put("/api/datasets/projects", json={"rows": [{"code": "A"}]})
    fake_engine.existing = {"projects": [("P9", {"code": "P9"})]}
    client.put("/api/datasets/projects", json={"rows": [{"code": "B"}]})
    snapshots = [f for f in fake_engine.files if f["kind"] == "snapshot"]
    assert len(snapshots) == 2
    assert snapshots[0]["content_hash"] != snapshots[1]["content_hash"]


# ---- 写入的可见范围与字段白名单 ----

def test_cannot_edit_a_row_outside_your_scope(client, monkeypatch, fake_engine, visible_rows):
    """读有隔离、写没有，等于隔离没做。

    实测过：以「科室主任·化学研究一室」身份 POST 改写化学研究二室的项目，
    服务端回 200 {"saved":1} 并真的落库。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "projects", "rowKey": "别人科室的项目", "patch": {"name": "被越权改写"}},
    ]})
    assert response.status_code == 403
    assert "可见范围" in response.json()["detail"]
    assert fake_engine.edits is None, "一条都不该落库"


def test_a_batch_is_rejected_as_a_whole_if_any_row_is_out_of_scope(client, monkeypatch, fake_engine):
    """校验要在写之前全部做完，不能改了一半才发现越权。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "projects", "rowKey": "P1", "patch": {"name": "合法的"}},
        {"dataset": "projects", "rowKey": "越权的", "patch": {"name": "非法的"}},
    ]})
    assert response.status_code == 403
    assert fake_engine.edits is None, "合法那条也不能先写进去"


def test_unknown_fields_are_rejected(client, monkeypatch, fake_engine):
    """没有白名单就是开放任意写：实测能塞进不存在的字段名、把 totB 写成字符串。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "projects", "rowKey": "P1", "patch": {"完全不存在的字段": "任意值"}},
    ]})
    assert response.status_code == 422
    assert "不接受这些字段" in response.json()["detail"]
    assert fake_engine.edits is None


def test_the_natural_key_cannot_be_edited(client, monkeypatch, fake_engine):
    """code 是 row_key 的来源。改了它，覆盖层就和底单行对不上，
    这条编辑下次加载凭空消失——比报错更难查。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    for dataset, row_key, patch in (
        ("projects", "P1", {"code": "改成别的"}),
        ("goals", "P1|获得批件", {"code": "改成别的"}),
    ):
        response = client.post("/api/edits", json={
            "changes": [{"dataset": dataset, "rowKey": row_key, "patch": patch}]})
        assert response.status_code == 422, dataset
    assert fake_engine.edits is None


def test_the_forms_own_fields_still_go_through(client, monkeypatch, fake_engine):
    """白名单收窄了就会把正常保存打挂，所以按各个表单真的会写的字段过一遍。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={"changes": [
        # saveProject()：PROJ_FIELDS 加上它自己重算的 team / teamN / yrBelong。
        # 它也会算 totR，但那是现算指标、不在白名单里，桥接层提交前会剥掉。
        {"dataset": "projects", "rowKey": "P1", "patch": {
            "name": "蔗糖铁注射液", "big": "制剂", "sub": "复杂制剂", "dept": "化学研究一室",
            "owner": "张瑜1", "stage": "发补阶段", "mkt": "中国", "spec": "", "batch": "",
            "shop": "", "start": "", "dur": None, "totB": 1832.96, "totS": 2389.78,
            "yrB": 77.5, "yrS": 147.72, "pw": 3, "cat": "血液", "src": "欧洲客户",
            "tech": ["刘云龙"], "qa": ["刘丹"], "pharm": [],
            "team": ["张瑜1", "刘云龙", "刘丹"], "teamN": 3,
            "yrBelong": "项目年度预算"}},
        # saveGoal()
        {"dataset": "goals", "rowKey": "P1|获得批件", "patch": {
            "planLast": "2026-03-31", "fin": "2026-03-15", "status": "已完成", "ontime": "按期"}},
        # saveIssue() / saveFb()
        {"dataset": "issues", "rowKey": "#3", "patch": {
            "prog": 60, "status": "已闭环", "targetYm": "2026-09", "prio": "高", "detail": "已处理"}},
        # saveRisk()：RISK_FIELDS 八项
        {"dataset": "risks", "rowKey": "#0", "patch": {
            "type": "进度滞后", "code": "P1", "owner": "张瑜1", "level": "高",
            "prob": 77, "impact": 60, "status": "处置中", "desc": "说明"}},
    ]})
    assert response.status_code == 200, response.json()
    assert response.json()["saved"] == 4


def test_the_budget_rate_cannot_be_written(client, monkeypatch, fake_engine):
    """立项预算使用率写不进去。

    它由 totS / totB 在每个读取点现算，库里那一列是死列。留在白名单里的代价很具体：
    有人在网格里手填一个 60%，写得进库、读不出来——页面照样显示现算的 1141%，
    而他以为自己改好了。写不进去才会立刻发现这格不归自己管。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "projects", "rowKey": "P1", "patch": {"totR": 60}},
    ]})
    assert response.status_code == 422, response.text
    assert "totR" in response.text


def test_the_budget_rate_taints_the_whole_batch(client, monkeypatch, fake_engine):
    """混在一批合法改动里也不放行——半批写入比整批拒绝更难查。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "projects", "rowKey": "P1", "patch": {"name": "蔗糖铁注射液"}},
        {"dataset": "projects", "rowKey": "P1", "patch": {"totR": 60}},
    ]})
    assert response.status_code == 422, response.text
    assert not fake_engine.edits, "被拒了就一行都不能写"


def test_an_issue_cannot_be_pinned_to_an_invisible_project(client, monkeypatch, fake_engine):
    """issues / risks 的 code 是引用字段，表单里能改——但不能指向看不见的项目。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert client.post("/api/edits", json={"changes": [
        {"dataset": "issues", "rowKey": "#3", "patch": {"code": "别人科室的项目"}}]}).status_code == 403
    # 留空是全所级事项，与 V6 的 fCode() 语义一致，要放行
    assert client.post("/api/edits", json={"changes": [
        {"dataset": "issues", "rowKey": "#3", "patch": {"code": ""}}]}).status_code == 200


def test_问题责任部门按钉钉路径校验且不影响其他字段(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    def edit(patch):
        return client.post("/api/edits", json={"changes": [
            {"dataset": "issues", "rowKey": "#3", "version": 4, "patch": patch}]})

    assert edit({"respDept": "某人"}).status_code == 503
    assert edit({"prog": 30}).status_code == 200
    assert fake_engine.edits[0][0]["patch"] == {"prog": 30}
    fake_engine.edits = None
    fake_engine.shared["dingtalk_department_paths"] = ([["公司", "国内注册部"], ["公司", "一厂", "质量部"],
                                                       ["公司", "二厂", "质量部"]], "roster")
    for bad in ("历史人名", "生产基地总经理", "质量部", "公司-一厂-质量部、错误部门"):
        assert edit({"respDept": bad}).status_code == 422
        assert client.post("/api/rows", json={"dataset": "issues", "payload": {"respDept": bad}}).status_code == 422
    assert fake_engine.edits is None and not fake_engine.rows
    assert edit({"respDept": "国内注册、公司-一厂-质量部、公司-国内注册部"}).status_code == 200
    assert fake_engine.edits[0][0]["patch"] == {"respDept": "公司-国内注册部、公司-一厂-质量部"}


def test_new_rows_are_checked_too(client, monkeypatch, fake_engine):
    fake_engine.shared["dingtalk_department_paths"] = ([["公司", "化学研究一室"]], "roster")
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert client.post("/api/rows", json={"dataset": "issues", "payload": {
        "code": "别人科室的项目", "desc": "越权新增"}}).status_code == 403
    assert client.post("/api/rows", json={"dataset": "issues", "payload": {
        "code": "P1", "cat": "项目相关", "prio": "高", "desc": "正常新增",
        "respDept": "化学研究一室", "resp": "张瑜1", "raiseYm": "2026-06",
        "targetYm": "2026-09", "prog": 0, "status": "进行中", "detail": ""}}).status_code == 200
    assert fake_engine.rows[-1][2]["respDept"] == "公司-化学研究一室"


@pytest.mark.parametrize("dataset, payload", [
    ("nodes", {"seq": 1, "node": "PV"}),
    ("goals", {"goal": "获得批件"}),
    ("monthly", {"ym": "2026-09", "amt": 10}),
])
def test_composite_key_datasets_still_check_which_project_you_hang_it_on(
        client, monkeypatch, fake_engine, dataset, payload):
    """code 是复合主键的一半，但它指的仍然是一个**已经存在的项目**，该卡。

    原来 `_check_code_visible` 判的是「code 在不在 key_fields 里」，把这三张表一并
    放行了：科室主任可以给别的科室的项目挂关键节点、年度目标、月度投入——读侧的
    隔离在写侧漏了个口子。判定改成「code 是不是唯一的主键字段」之后只剩 projects 豁免。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert client.post("/api/rows", json={
        "dataset": dataset, "payload": dict(payload, code="别人科室的项目")}).status_code == 403
    assert client.post("/api/rows", json={
        "dataset": dataset, "payload": dict(payload, code="P1")}).status_code == 200


def test_duplicate_key_says_so_instead_of_asking_you_to_retry(client, monkeypatch, fake_engine):
    """关键节点和年度目标的主键是**人填的**，重号是常事。

    原来这条路走 append_dataset_row（裸 INSERT），撞唯一键被兜成 503「请稍后重试」——
    重试多少次都一样，而人看不出是序号重了。这条路只有问题走的时候不成立：
    它的主键是 new-<uuid>，永远不会撞。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    fake_engine.taken.add(("nodes", "P1|3"))
    response = client.post("/api/rows", json={
        "dataset": "nodes", "payload": {"code": "P1", "seq": 3, "node": "PV"}})
    assert response.status_code == 409, response.text
    assert "已经存在" in response.json()["detail"], response.text


def test_creating_a_project_is_not_blocked_by_its_own_invisibility(client, monkeypatch, fake_engine):
    """projects 必须留着豁免：新项目的 code 就是它自己的身份，还不在任何人的可见集合里。

    拿可见集合去卡它，等于谁也建不了新项目。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert client.post("/api/rows", json={
        "dataset": "projects", "payload": {"code": "全新的项目"}}).status_code == 200


def test_scope_failure_blocks_the_write_instead_of_letting_it_through(client, monkeypatch, fake_engine):
    """算不出可见范围时必须拒绝。放行等于「数据库抖一下，隔离就没了」。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])

    def explode(scope, dept, person):
        raise RuntimeError("mysql down")

    monkeypatch.setattr(routes_state, "build_board_payload", explode)
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "projects", "rowKey": "P1", "patch": {"name": "x"}}]})
    assert response.status_code == 503
    assert fake_engine.edits is None


def test_directives_cannot_be_wiped_by_one_put(client, monkeypatch, fake_engine):
    """批示存的是整个数组，一次 PUT 覆盖全部——发个空数组就能清空全所的批示历史。

    看板里批示只有「下达」和「回填反馈」两个动作，没有删除入口，
    所以这条业务规则钉在服务端：只许变长，已有条目不许动。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_DIRECT])
    first = {"txt": "四季度冲刺获批", "date": "2026-09-01", "fb": "", "st": "待落实"}
    assert client.put("/api/shared/directives", json={"payload": [first]}).status_code == 200

    assert client.put("/api/shared/directives", json={"payload": []}).status_code == 409
    assert client.put("/api/shared/directives", json={
        "payload": [{"txt": "换成别的内容", "date": "2026-09-01"}]}).status_code == 409
    assert fake_engine.shared[routes_state.SHARED_DIRECTIVES][0] == [first], "库里那条不能被动"


def test_directives_can_still_be_added_and_answered(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_DIRECT])
    first = {"txt": "四季度冲刺获批", "date": "2026-09-01", "fb": "", "st": "待落实"}
    client.put("/api/shared/directives", json={"payload": [first]})

    # 回填反馈：改的是 fb / st，txt 与 date 不动
    answered = dict(first, fb="已排计划", st="已落实")
    assert client.put("/api/shared/directives", json={"payload": [answered]}).status_code == 200
    # 追加一条新批示
    second = {"txt": "复杂制剂招聘", "date": "2026-09-17", "fb": "", "st": "待落实"}
    assert client.put("/api/shared/directives", json={
        "payload": [answered, second]}).status_code == 200
    assert fake_engine.shared[routes_state.SHARED_DIRECTIVES][0] == [answered, second]


def test_monthly_import_writes_the_recomputed_spend_into_projects(client, monkeypatch, fake_engine):
    """导入完就把加和结果落库。

    以前这一步在浏览器里（applyMonthly），只改内存不落库：直接查底单表、走接口、
    AI 看到的都还是上一轮的数，和页面对不上。
    """
    fake_engine.existing = {
        "projects": [("LU172", {"code": "LU172", "pre": 240.28, "yrS": 783.14, "totS": 1023.41})],
        "monthly": [("LU172|2026-08", {"code": "LU172", "ym": "2026-08", "amt": 812.11})],
    }
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.put("/api/datasets/monthly", json={
        "rows": [{"code": "LU172", "ym": "2026-08", "amt": 812.11}],
    })
    assert response.status_code == 200
    assert response.json()["spend"]["projects"] == 1
    dataset, updates, _actor = fake_engine.merged[0]
    assert dataset == "projects"
    # 立项预算使用率不在写回范围里——它由 totS / totB 现算，写回反而会留下过期值。
    assert updates["LU172"] == {"yrS": 812.11, "totS": 1052.39}


def test_importing_another_ledger_does_not_touch_project_spend(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.put("/api/datasets/goals", json={"rows": [{"code": "P1", "goal": "甲"}]})
    assert response.status_code == 200
    assert response.json()["spend"] is None
    assert fake_engine.merged == []


def test_full_import_clears_the_edit_overlay_for_that_dataset(client, monkeypatch, fake_engine):
    """整表导入是「这张表从现在起以这份为准」的声明。

    留着旧覆盖层，被编辑过的行会在合并时把导入的新值盖回去——页面上看是「导入没生效」，
    而且只对改过的那几行不生效，最难查。
    """
    calls = []

    def replace_dataset(name, rows, updated_by=None, expect_token=None):
        calls.append(name)
        return len(list(rows))

    monkeypatch.setattr(fake_engine, "replace_dataset", replace_dataset, raising=False)
    monkeypatch.setattr(fake_engine, "fetch_dataset_rows_with_keys", lambda datasets=None: {}, raising=False)
    monkeypatch.setattr(fake_engine, "latest_snapshot_hash", lambda name: None, raising=False)
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])

    response = client.put("/api/datasets/projects", json={"rows": [{"code": "P1", "name": "新名"}]})
    assert response.status_code == 200
    assert calls == ["projects"]

    # 覆盖层的清理发生在 engine.replace_dataset 的同一个事务里，这里核实那条 SQL 还在。
    import inspect

    from db import engine as real_engine

    source = inspect.getsource(real_engine.replace_dataset)
    assert "DELETE FROM `board_row_edits` WHERE `dataset` = %s" in source, \
        "整表导入必须连覆盖层一起清，否则旧编辑会盖回导入的新值"
    assert source.index("DELETE FROM `board_row_edits`") < source.index("INSERT INTO `board_dataset_rows`"), \
        "清理要和写入在同一个事务里，且发生在写入之前"


# ---- 删除一行 ----

def test_delete_needs_the_report_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL])
    assert client.delete("/api/rows/issues/%233").status_code == 403


def test_only_hand_created_datasets_can_be_deleted(client, monkeypatch, fake_engine):
    """项目与年度目标来自整表导入，要去掉就重导底单，不该开一个删行入口。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.delete("/api/rows/projects/P1")
    assert response.status_code == 422
    assert "重新导入底单" in response.json()["detail"]


def test_delete_is_scope_checked(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert client.delete("/api/rows/issues/别人科室的问题").status_code == 403


def test_delete_marks_the_row_and_keeps_it(client, monkeypatch, fake_engine):
    """软删除：行留着，留痕和历史导出还指向它，真删了那些引用就断了。"""
    called = {}

    def soft_delete_row(dataset, row_key, actor, actor_name="", version=None):
        called.update(dataset=dataset, row_key=row_key, actor=actor, version=version)

    monkeypatch.setattr(fake_engine, "soft_delete_row", soft_delete_row, raising=False)
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.delete("/api/rows/issues/%233?version=5")
    assert response.status_code == 200
    assert response.json() == {"deleted": "#3"}
    assert called == {"dataset": "issues", "row_key": "#3", "actor": "uid-1", "version": 5}


def test_delete_reports_a_version_conflict(client, monkeypatch, fake_engine):
    from db.engine import RowVersionConflict

    def soft_delete_row(dataset, row_key, actor, actor_name="", version=None):
        raise RowVersionConflict(dataset, row_key)

    monkeypatch.setattr(fake_engine, "soft_delete_row", soft_delete_row, raising=False)
    monkeypatch.setattr(fake_engine, "RowVersionConflict", RowVersionConflict, raising=False)
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert client.delete("/api/rows/issues/%233").status_code == 409


def test_importing_projects_recomputes_the_team_and_headcount(client, monkeypatch, fake_engine):
    """项目主数据底单里没有「团队」这一列，导入只更新工艺 / 质量 / 药理三列。

    不在这里补，team 与 teamN 会一直停在上一轮的值：实测 76 个项目里 3 个对不上，
    HY-1024-F 的负责人根本不在团队里、teamN 是 null。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.put("/api/datasets/projects", json={"rows": [
        {"code": "P1", "owner": "杨琳", "tech": ["刘云龙"], "qa": ["刘丹"], "pharm": [],
         "team": ["上一轮留下的"], "teamN": 1},
    ]})
    assert response.status_code == 200
    _key, row = fake_engine.datasets["projects"][0]
    assert row["team"] == ["杨琳", "刘云龙", "刘丹"]
    assert row["teamN"] == 3


def test_importing_another_ledger_is_not_touched_by_the_team_rule(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    client.put("/api/datasets/people", json={"rows": [{"no": "5379", "name": "杨琳"}]})
    _key, row = fake_engine.datasets["people"][0]
    assert "team" not in row and "teamN" not in row


# ---- 项目优先度：本系统第一组「按角色的列权限」 ----
#
# 优先度是立项管理部按季度发布的正式排序。开给所有有「编辑/导出」的人（库里 41 位，
# 其中 28 位是项目负责人），等于谁都能把自己的项目改成第一名；而且下次发布跑一遍
# 导入脚本，手改的会被静默盖掉——「改了看着生效、过几天自己变回去」最难查。

PRIO_PATCH = {"prio": 1, "prioCat": "在研"}


@pytest.mark.parametrize("board_role", ["Admin", "项目管理员(PMO)"])
def test_admins_and_pmo_can_write_the_priority_columns(client, monkeypatch, fake_engine, board_role):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role=board_role)
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "projects", "rowKey": "P1", "patch": PRIO_PATCH}]})
    assert response.status_code == 200, response.text


@pytest.mark.parametrize("board_role", ["项目负责人", "科室主任", "所长", "董事长"])
def test_everyone_else_is_refused_with_a_reason_they_can_act_on(
        client, monkeypatch, fake_engine, board_role):
    """报的必须是「这几列不归你改」，不能是「底单 projects 不接受 prio」——

    后者会让人以为是字段名写错了，而它明明是这张底单的列。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role=board_role)
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "projects", "rowKey": "P1", "patch": PRIO_PATCH}]})
    assert response.status_code == 403, response.text
    assert "立项管理部" in response.json()["detail"], response.text
    assert fake_engine.edits is None, "一条都不该写进去"


def test_the_column_lock_does_not_spill_onto_ordinary_columns(client, monkeypatch, fake_engine):
    """锁的是优先度那两列，别的列谁都照改。裁白名单最容易裁多。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role="项目负责人")
    assert client.post("/api/edits", json={"changes": [
        {"dataset": "projects", "rowKey": "P1", "patch": {"name": "改个名字"}}]}).status_code == 200


def test_new_rows_go_through_the_same_lock(client, monkeypatch, fake_engine):
    """建行那条路 _check_fields(creating=True) 会把主键并进白名单，别把锁也一起并掉。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role="项目负责人")
    response = client.post("/api/rows", json={
        "dataset": "projects", "payload": {"code": "NEW9", "prio": 1}})
    assert response.status_code == 403, response.text
    assert fake_engine.rows == []


# ---- 整表导入这条路不过 _check_fields，得单独挡 ----

def _import_projects(client, rows):
    return client.put("/api/datasets/projects", json={"rows": rows})


def test_bulk_import_cannot_smuggle_a_priority_change_past_the_lock(
        client, monkeypatch, fake_engine):
    """PUT /api/datasets 是整行原样写入，只看「编辑/导出」那一位。

    界面上没有 projects 的整表导入按钮，但接口敞着——不堵这里，列权限等于没做。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role="项目负责人")
    fake_engine.existing = {"projects": [("P1", {"code": "P1", "prio": 7, "name": "原样"})]}
    response = _import_projects(client, [{"code": "P1", "prio": 1, "name": "原样"}])
    assert response.status_code == 403, response.text
    assert "P1 的 prio" in response.json()["detail"], response.text
    assert "projects" not in fake_engine.datasets


def test_bulk_import_with_the_priority_untouched_still_works(client, monkeypatch, fake_engine):
    """「导出 → 改别的列 → 回导」不能被这道闸挡死：导出的优先度原样带回来就该放行。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role="项目负责人")
    fake_engine.existing = {"projects": [("P1", {"code": "P1", "prio": 7, "name": "旧名"})]}
    response = _import_projects(client, [{"code": "P1", "prio": 7, "name": "新名"}])
    assert response.status_code == 200, response.text


def test_a_file_missing_the_priority_column_is_treated_as_erasing_it(
        client, monkeypatch, fake_engine):
    """整表导入是先删后插：文件里缺这一列，全表的优先度会被一起抹掉，而且不报错。

    所以「没带这一列」跟「改了这一列」同等对待，提示里还要点出这种可能。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role="项目负责人")
    fake_engine.existing = {"projects": [("P1", {"code": "P1", "prio": 7})]}
    response = _import_projects(client, [{"code": "P1"}])
    assert response.status_code == 403, response.text
    assert "缺了这几列" in response.json()["detail"], response.text


def test_blank_and_null_are_the_same_value_after_a_csv_round_trip(client, monkeypatch, fake_engine):
    """没有优先度的项目（76 个里有 16 个），导出是空格子、回来是 ''，库里是 None。

    不把这两者当同一个值的话，这些行每次回导都会被判成「改了优先度」。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role="项目负责人")
    fake_engine.existing = {"projects": [("P1", {"code": "P1", "prio": None})]}
    assert _import_projects(client, [{"code": "P1", "prio": ""}]).status_code == 200


def test_admins_can_bulk_import_priorities(client, monkeypatch, fake_engine):
    """发布新一版优先顺序表就是这么落库的，管理员这条路必须通。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role="Admin")
    fake_engine.existing = {"projects": [("P1", {"code": "P1", "prio": 7})]}
    assert _import_projects(client, [{"code": "P1", "prio": 1}]).status_code == 200


# ---- 整表导入：先删后插，只看得见一部分的人不能用 ----

def test_bulk_import_is_refused_to_anyone_who_cannot_see_the_whole_table(
        client, monkeypatch, fake_engine):
    """整表导入是「先删后插」，而浏览器推上来的只有**当前人可见的那些行**。

    科室主任导一次月度支出，别的科室的行就被删光了——不报错、不留痕，
    只有等那边的人发现自己的填报没了。2026-09-22 复查发现，之前一道范围校验都没有。
    """
    _login(client, monkeypatch, [PERM_VIEW_OWN, PERM_EDIT_EXPORT], board_role="项目负责人")
    response = client.put("/api/datasets/issues", json={"rows": [{"desc": "只有我看得见的那条"}]})
    assert response.status_code == 403, response.text
    assert "只看得到其中一部分行" in response.json()["detail"], response.text
    assert "issues" not in fake_engine.datasets, "一行都不该写"


def test_bulk_import_still_works_for_someone_who_sees_everything(client, monkeypatch, fake_engine):
    """PMO 导月度支出、导月例会决议，是这条路存在的理由，不能一并堵死。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    assert client.put("/api/datasets/issues",
                      json={"rows": [{"desc": "月例会决议一条"}]}).status_code == 200


def test_tables_that_are_not_scoped_by_project_are_unaffected(client, monkeypatch, fake_engine):
    """科室编制、人员名册不按项目过滤，谁看到的都是全量，整表导入不会删掉看不见的行。"""
    _login(client, monkeypatch, [PERM_VIEW_OWN, PERM_EDIT_EXPORT], board_role="项目负责人")
    assert client.put("/api/datasets/people",
                      json={"rows": [{"no": "001", "name": "张三"}]}).status_code == 200


# ---- .xlsx 导入：浏览器解不了 zip，服务端转成 CSV 再走原来那条管线 ----

def _xlsx(rows):
    from openpyxl import Workbook
    import base64
    import io as _io

    book = Workbook()
    sheet = book.active
    sheet.title = "问题闭环"
    for row in rows:
        sheet.append(row)
    buffer = _io.BytesIO()
    book.save(buffer)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def test_xlsx_comes_back_as_csv_for_the_existing_import_pipeline(client, monkeypatch, fake_engine):
    """转完回前端、而不是直接落库：表头匹配、底单类型判错的拦截、老格式拦截、

    按主键合并、留档，全在那条路上。另写一份等于把那些教训再踩一遍。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/import/xlsx", json={
        "filename": "月例会.xlsx",
        "contentB64": _xlsx([["问题描述", "完成进度%"], ["带,逗号的描述", 80]]),
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["sheet"] == "问题闭环"
    assert body["csv"].startswith("问题描述,完成进度%\n")
    assert '"带,逗号的描述"' in body["csv"], "带逗号的值要按 CSV 规矩加引号"
    assert ",80\n" in body["csv"], "Excel 里填的 80 读出来不能变成 80.0"


def test_a_file_that_is_not_a_spreadsheet_says_so_and_points_at_dlp(
        client, monkeypatch, fake_engine):
    """本机装了加密软件时，读到的是密文。报「表头不匹配」会把人往「选错底单类型」上引，

    真正的原因一个字都不提——CSV 版 2026-09-18 踩过一次。
    """
    import base64

    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/import/xlsx", json={
        "filename": "被加密的.xlsx",
        "contentB64": base64.b64encode(b"\x00\x01 not a zip").decode("ascii"),
    })
    assert response.status_code == 422, response.text
    assert "DLP" in response.json()["detail"], response.json()["detail"]


def test_parsing_a_spreadsheet_needs_the_edit_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL])
    assert client.post("/api/import/xlsx", json={
        "filename": "x.xlsx", "contentB64": _xlsx([["a"]])}).status_code == 403


def test_rows_are_padded_to_the_widest_row_not_trimmed_per_row(client, monkeypatch, fake_engine):
    """末列空着的那一行，按行各自裁到最后一个非空格子就会比表头少一列。

    导入端是按下标取值的（doImport 的 hdr.indexOf），少一列不是少一个值——
    是那一行从缺口往后全部错位，而且不报错。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    body = client.post("/api/import/xlsx", json={"contentB64": _xlsx([
        ["问题描述", "状态", "进度详情"],
        ["末列空着的一行", "进行中", ""],
        ["末列有值的一行", "进行中", "有反馈"],
    ])}).json()
    widths = {len(line.split(",")) for line in body["csv"].strip().split("\n")}
    assert widths == {3}, body["csv"]


def test_hundreds_of_trailing_blank_rows_do_not_become_data(client, monkeypatch, fake_engine):
    """Excel 里拖过格式的表，表尾常挂着几百个空行。全当数据的话，

    导入端会报「第 340 行缺项目代码」之类，人对着文件怎么也找不到那一行。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    body = client.post("/api/import/xlsx", json={"contentB64": _xlsx(
        [["问题描述"], ["真有一条"]] + [[] for _ in range(200)])}).json()
    assert body["csv"].strip().split("\n") == ["问题描述", "真有一条"]


# ---- 年度目标类型（achieve）：全所口径的参照表，只有管理员能维护 ----
#
# 这张表原来整表不可写、也不在导入映射里，加一个目标类型只能直接改库。开放之后
# 要守住三条：计划数写不进去（它是现算的）、非管理角色一个字都改不了、主键列
# 建成之后锁死。

def test_admins_can_maintain_the_goal_types(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role="Admin")
    response = client.post("/api/rows", json={"dataset": "achieve", "payload": {
        "goal": "启动中试(制剂)", "big": "制剂", "group": "启动中试"}})
    assert response.status_code == 200, response.text
    assert response.json()["rowKey"] == "启动中试(制剂)|制剂", response.text
    assert fake_engine.rows[0][:2] == ("achieve", "启动中试(制剂)|制剂")


def test_the_plan_count_cannot_be_written(client, monkeypatch, fake_engine):
    """计划数由服务端按当前目标行现算。手填的值写得进去、读不出来——最难查的那种。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role="Admin")
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "achieve", "rowKey": "获得批件|制剂", "patch": {"planN": 99}}]})
    assert response.status_code == 422, response.text
    assert "planN" in response.json()["detail"], response.text
    assert fake_engine.edits is None


def test_the_goal_type_key_is_locked_once_the_row_exists(client, monkeypatch, fake_engine):
    """改目标名等于换一行。放它过去，挂在旧名下的年度目标会集体退出达成明细。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role="Admin")
    for patch in ({"goal": "换个名字"}, {"big": "原料药"}):
        response = client.post("/api/edits", json={"changes": [
            {"dataset": "achieve", "rowKey": "获得批件|制剂", "patch": patch}]})
        assert response.status_code == 422, response.text
    assert fake_engine.edits is None


def test_the_kpi_group_is_the_one_column_that_stays_editable(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role="Admin")
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "achieve", "rowKey": "获得批件|制剂", "patch": {"group": "申报与发补"}}]})
    assert response.status_code == 200, response.text


@pytest.mark.parametrize("board_role", ["项目负责人", "科室主任", "所长"])
def test_everyone_else_cannot_touch_the_goal_types(client, monkeypatch, fake_engine, board_role):
    """报的得是「这张表不归你改」，不能是「底单 achieve 不接受 group」。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role=board_role)
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "achieve", "rowKey": "获得批件|制剂", "patch": {"group": "申报与发补"}}]})
    assert response.status_code == 403, response.text
    assert "全所口径" in response.json()["detail"], response.text
    response = client.post("/api/rows", json={"dataset": "achieve", "payload": {
        "goal": "启动中试(制剂)", "big": "制剂", "group": "启动中试"}})
    assert response.status_code == 403, response.text
    assert fake_engine.rows == []


def test_a_goal_type_can_be_removed(client, monkeypatch, fake_engine):
    """误建一行会在所有科室的达成明细里多出一行，删不掉就只能靠改名遮盖。"""
    called = {}

    def soft_delete_row(dataset, row_key, actor, actor_name="", version=None):
        called.update(dataset=dataset, row_key=row_key)

    monkeypatch.setattr(fake_engine, "soft_delete_row", soft_delete_row, raising=False)
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT], board_role="Admin")
    response = client.delete("/api/rows/achieve/" + quote("获得批件|制剂", safe=""))
    assert response.status_code == 200, response.text
    assert called == {"dataset": "achieve", "row_key": "获得批件|制剂"}


# ---- 建行专用列：新增表单摆出来的格子，服务端得真的收 ----
#
# 2026-09-24 实测的洞：_check_fields(creating=True) 原来只额外放行自然主键列，
# 而新增表单把整张表的列都摆出来。建一条年度目标时填了大类 / KPI分组 /
# 是否纳入年度KPI 一律 422——建出来的行挂不上达成明细，也进不了 KPI 口径。

def test_a_new_goal_can_carry_its_classification_and_kpi_flag(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/rows", json={"dataset": "goals", "payload": {
        "code": "P1", "goal": "获得批件", "name": "卡非佐米", "big": "制剂",
        "sub": "复杂制剂", "dept": "化学研究一室", "owner": "张瑜",
        "group": "获得批件", "inKpi": "是", "planFirst": "2026-06-30"}})
    assert response.status_code == 200, response.text
    assert response.json()["rowKey"] == "P1|获得批件", response.text


@pytest.mark.parametrize("patch", [
    {"big": "原料药"}, {"group": "申报与发补"}, {"inKpi": "否"}, {"dept": "化学研究二室"},
])
def test_create_only_columns_are_locked_once_the_row_exists(
        client, monkeypatch, fake_engine, patch):
    """建行时能填不等于建完还能改。大类是达成明细的配对键的一半，改了这条目标

    就换了一张统计表；科室决定谁看得见它。两者都不该在行编辑里动。
    """
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "goals", "rowKey": "P1|获得批件", "patch": patch}]})
    assert response.status_code == 422, response.text
    assert fake_engine.edits is None


def test_a_field_outside_the_three_groups_is_still_refused_when_creating(
        client, monkeypatch, fake_engine):
    """放行的是「可写 ∪ 主键 ∪ 建行专用」这三类，不是「建行时什么都收」。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/rows", json={"dataset": "goals", "payload": {
        "code": "P1", "goal": "获得批件", "nonsense": "随便填"}})
    assert response.status_code == 422, response.text
    assert "nonsense" in response.json()["detail"], response.text
    assert fake_engine.rows == []


# ---- 问题闭环的「纳入绩效考核」 ----

def test_the_performance_flag_is_writable_like_any_other_issue_column(
        client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "issues", "rowKey": "#3", "patch": {"inPerf": "是"}}]})
    assert response.status_code == 200, response.text


def test_the_performance_flag_only_takes_yes_or_no(client, monkeypatch, fake_engine):
    """值域不锁的话，这一列很快会混进「待定」「N/A」这类写法，筛选就再也筛不干净。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "issues", "rowKey": "#3", "patch": {"inPerf": "待定"}}]})
    assert response.status_code == 422, response.text
    assert "inPerf" in response.json()["detail"], response.text
    assert fake_engine.edits is None


def test_clearing_the_performance_flag_is_allowed(client, monkeypatch, fake_engine):
    """空表示「还没定」，和「否」不是一回事——得能改回空。"""
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EDIT_EXPORT])
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "issues", "rowKey": "#3", "patch": {"inPerf": ""}}]})
    assert response.status_code == 200, response.text


@pytest.mark.parametrize("status", ["已完成", "滞后完成"])
def test_goal_create_and_import_reject_completion_without_date(client, monkeypatch, fake_engine, status):
    _login(client, monkeypatch, [PERM_EDIT_EXPORT, PERM_VIEW_ALL])
    row = {"code": "P1", "goal": "获得批件", "status": status, "fin": ""}
    created = client.post("/api/rows", json={"dataset": "goals", "payload": row})
    imported = client.put("/api/datasets/goals", json={"rows": [row]})
    assert created.status_code == imported.status_code == 422
    assert "实际完成日期" in created.json()["detail"]
    assert "实际完成日期" in imported.json()["detail"]
    assert not fake_engine.rows and not fake_engine.datasets and not fake_engine.files


def test_goal_update_validation_is_reported_as_input_error(client, monkeypatch, fake_engine):
    from data.datasets import GoalCompletionError
    _login(client, monkeypatch, [PERM_EDIT_EXPORT, PERM_VIEW_ALL])
    def reject(*args, **kwargs):
        raise GoalCompletionError("选择已完成或滞后完成时，必须填写有效的实际完成日期。")
    monkeypatch.setattr(fake_engine, "apply_row_edits", reject)
    response = client.post("/api/edits", json={"changes": [{"dataset": "goals", "rowKey": "P1|获得批件",
                                                         "version": 1, "patch": {"status": "已完成"}}]})
    assert response.status_code == 422 and "实际完成日期" in response.json()["detail"]
