# -*- coding: utf-8 -*-
"""HTTP 行为：未登录、无权限、已授权三条路径。"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from api import deps, routes_board
from api.main import app
from auth.identity import DepartmentResolver
from auth.permissions import (
    PERM_EXPORT_MONTHLY,
    PERM_EDIT_EXPORT,
    PERM_VIEW_ALL,
    PERM_VIEW_DEPT,
    PERM_VIEW_OWN,
    BoardGrant,
    PermissionSourceError,
)
from auth.session import SESSION_COOKIE_NAME, Principal, encode_session
from data.board_html import BRIDGE_SCRIPTS
from tests.conftest import TEST_SECRET


class FakeDirectory:
    """替代 PermissionDirectory，固定返回预置授权。"""

    def __init__(self, grants=None, error=None):
        self.grants = grants or {}
        self.error = error

    def all_grants(self):
        if self.error:
            raise self.error
        return self.grants

    def grant_for(self, user_id):
        if self.error:
            raise self.error
        return self.grants.get(user_id)


def _grant(role="PMO", board_role="项目管理员(PMO)", permissions=(PERM_VIEW_ALL, PERM_EDIT_EXPORT)):
    return BoardGrant(
        user_id="uid-1",
        display_name="管静",
        role=role,
        board_role=board_role,
        permissions=frozenset(permissions),
    )


@pytest.fixture
def client():
    return TestClient(app)


def _login_cookie():
    return encode_session(
        Principal("uid-1", "管静", ("uid-1", "union-1")),
        secret=TEST_SECRET,
        max_age=3600,
    )


def _use_directory(monkeypatch, directory):
    monkeypatch.setattr(deps, "PERMISSIONS", directory)


def _use_department(monkeypatch, department, status="OK"):
    monkeypatch.setattr(
        deps,
        "DEPARTMENTS",
        DepartmentResolver(resolver=lambda ids: [
            {"user_id": next(iter(ids)), "department_name": department, "lookup_status": status}
        ]),
    )


def test_health_and_ready_need_no_login(client, monkeypatch):
    import config
    from unittest.mock import MagicMock
    from api import main

    monkeypatch.setattr(config, "DINGTALK_SSO_APP_SECRET", "s")
    conn = MagicMock()
    cursor = conn.__enter__.return_value.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [
        {"n": len(main.ROLE_TO_BOARD_ROLE)},
        {"total": 1, "configured": 1},
    ]
    monkeypatch.setattr(main.engine, "get_conn", lambda: conn)
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}


@pytest.mark.parametrize("method,path,body", [
    ("GET", "/api/km/meta", None),
    ("GET", "/api/alerts", None),
    ("GET", "/api/km/templates/preview?module=filing&code=P1", None),
    ("GET", "/api/km-attachments?code=P1&module=filing", None),
    ("GET", "/api/km-extra/formula?code=P1", None),
    ("POST", "/api/import/xlsx", {"contentB64": "YQ=="}),
    ("GET", "/api/files", None),
    ("GET", "/api/files/1", None),
    ("PUT", "/api/datasets/monthly", {"rows": []}),
    ("POST", "/api/ai/analyze", {"prompt": "x", "page": "cost"}),
    ("GET", "/api/ai/analysis?page=cost", None),
    ("POST", "/api/ai/chat", {"question": "x", "page": "cost"}),
    ("POST", "/api/rows", {"dataset": "monthly", "payload": {}}),
    ("POST", "/api/edits", {"changes": [{"dataset": "monthly", "rowKey": "P1", "patch": {}}]}),
])
def test_hidden_page_blocks_direct_api(client, monkeypatch, method, path, body):
    grant = BoardGrant(user_id="uid-1", display_name="管静", role="Admin", board_role="Admin",
                       permissions=frozenset((PERM_VIEW_ALL, PERM_EDIT_EXPORT)),
                       allowed_pages=frozenset(("overview",)))
    _use_directory(monkeypatch, FakeDirectory({"uid-1": grant}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    response = client.request(method, path, json=body)
    assert response.status_code == 403, (path, response.status_code, response.text[:100])


def test_log_data_requires_the_log_page_even_for_admin(client, monkeypatch):
    grant = BoardGrant(user_id="uid-1", display_name="管静", role="Admin", board_role="Admin",
                       permissions=frozenset((PERM_VIEW_ALL,)),
                       allowed_pages=frozenset(("overview",)))
    _use_directory(monkeypatch, FakeDirectory({"uid-1": grant}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    html = client.get("/").text.replace(" ", "")
    assert '"viewLog":false' in html
    assert '"log":[]' in html


def test_dept_log_uses_people_for_scope_without_shipping_people(client, monkeypatch):
    grant = BoardGrant(user_id="uid-1", display_name="管静", role="PMO",
                       board_role="项目管理员(PMO)",
                       permissions=frozenset((PERM_VIEW_DEPT,)),
                       allowed_pages=frozenset(("log",)))
    _use_directory(monkeypatch, FakeDirectory({"uid-1": grant}))
    _use_department(monkeypatch, "化学研究一室")
    captured = {}

    def build(_scope, _dept, _person, allowed):
        assert "people" in allowed
        return {"data": {"people": [{"name": "本室同事", "dept": "化学研究一室"}],
                          "projects": [], "meta": {"asOf": "2026-08"}},
                "rowKeys": {"people": ["person-1"]}, "rowVersions": {"people": [1]},
                "datasetTokens": {"people": "token"}, "edits": {"people": {}}}

    monkeypatch.setattr(routes_board, "build_board_payload", build)
    monkeypatch.setattr(routes_board.engine, "fetch_user_state", lambda uid: {})
    monkeypatch.setattr(routes_board.engine, "fetch_shared_state", lambda key: [])

    def action_log(uid, **scope):
        captured.update(scope)
        return [{"act": "登录"}]

    monkeypatch.setattr(routes_board.engine, "fetch_action_log", action_log)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    html = client.get("/").text.replace(" ", "")
    assert captured == {"actor_names": ["本室同事"]}
    assert '"people":[]' in html
    assert '"rowKeys":{}' in html
    assert '"log":[{"act":"登录"}]' in html


def test_bootstrap_without_session_is_401(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory())
    assert client.get("/api/bootstrap").status_code == 401


def test_bootstrap_without_grant_is_403(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert client.get("/api/bootstrap").status_code == 403


def test_union_id_text_does_not_match_another_account_grant(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({"union-1": _grant()}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert client.get("/api/bootstrap").status_code == 403


def test_permission_source_failure_is_503_not_403(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory(error=PermissionSourceError("down")))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert client.get("/api/bootstrap").status_code == 503


def test_bootstrap_returns_role_and_permission_flags(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    payload = client.get("/api/bootstrap").json()
    assert payload["role"] == "项目管理员(PMO)"
    assert payload["configuredRole"] == "PMO"
    assert payload["scope"] == "all"
    assert payload["displayName"] == "管静"
    assert payload["flags"]["viewAll"] is True
    assert payload["flags"]["edit"] is True
    assert payload["flags"]["direct"] is False
    assert "configAi" not in payload["flags"], "AI 配置已改由后端 env 下发"
    assert len(payload["allPermissions"]) == 6, "填报与导入导出两位已合并成「编辑/导出」"
    assert len(payload["allPages"]) == 11
    assert "it" not in payload["allowedPages"]
    assert "log" in payload["allowedPages"]


def test_view_only_own_scope_carries_the_person_name(client, monkeypatch):
    _use_directory(
        monkeypatch,
        FakeDirectory({"uid-1": _grant("项目负责人", "项目负责人", (PERM_VIEW_OWN, PERM_EDIT_EXPORT))}),
    )
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    payload = client.get("/api/bootstrap").json()
    assert payload["scope"] == "own"
    assert payload["person"] == "管静"
    assert payload["dept"] is None
    assert payload["directoryStatus"] == "NOT_NEEDED"


def test_dept_scope_resolves_the_department_from_the_directory(client, monkeypatch):
    _use_directory(
        monkeypatch,
        FakeDirectory({"uid-1": _grant("科室主任", "科室主任", (PERM_VIEW_DEPT, PERM_EXPORT_MONTHLY))}),
    )
    _use_department(monkeypatch, "化学研究一室")
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    payload = client.get("/api/bootstrap").json()
    assert payload["scope"] == "dept"
    assert payload["dept"] == "化学研究一室"
    assert payload["directoryStatus"] == "OK"


def test_directory_failure_does_not_block_login(client, monkeypatch):
    _use_directory(
        monkeypatch,
        FakeDirectory({"uid-1": _grant("科室主任", "科室主任", (PERM_VIEW_DEPT,))}),
    )

    def explode(ids):
        raise RuntimeError("dingtalk down")

    monkeypatch.setattr(deps, "DEPARTMENTS", DepartmentResolver(resolver=explode))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    payload = client.get("/api/bootstrap").json()
    assert payload["dept"] is None
    assert payload["directoryStatus"] == "LOOKUP_FAILED"


def test_root_without_session_renders_the_login_shell(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory())
    response = client.get("/")
    assert response.status_code == 200
    assert 'data-page="board-auth"' in response.text
    assert "test-corp" in response.text


def test_root_without_grant_renders_denied(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    response = client.get("/")
    assert response.status_code == 403
    assert 'data-page="board-denied"' in response.text


def test_whoami_with_grant_renders_the_self_check_page(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    response = client.get("/whoami")
    assert response.status_code == 200
    assert 'data-page="board-whoami"' in response.text
    assert "项目管理员(PMO)" in response.text


def _use_board_payload(monkeypatch, payload=None, explode=False):
    """打桩看板数据与所有数据库读取，测试不触达 MySQL。"""
    def build(scope, dept, person, allowed_datasets=None):
        if explode:
            raise RuntimeError("mysql down")
        return payload or {
            "data": {"projects": [{"code": "ONLY-ONE", "name": "注入测试项目"}], "meta": {}},
            "rowKeys": {"projects": ["ONLY-ONE"], "goals": [], "issues": ["#0"], "risks": []},
            # 取非 1 的值：这样断言能证明版本号是原样透传的，而不是碰巧等于默认值。
            "rowVersions": {"projects": [4], "goals": [], "issues": [7], "risks": []},
            # 整表导入的指纹，一张底单一个；漏发就等于整表覆盖没有并发保护。
            "datasetTokens": {"projects": "tok-projects", "issues": "tok-issues"},
            "edits": {"projects": {}, "goals": {}, "issues": {"#0": {"prog": 50}}, "risks": {}},
        }

    monkeypatch.setattr(routes_board, "build_board_payload", build)
    monkeypatch.setattr(routes_board.engine, "fetch_user_state", lambda uid: {"page": "cost"})
    monkeypatch.setattr(routes_board.engine, "fetch_action_log",
                        lambda uid, **kw: [{"act": "登录"}])
    monkeypatch.setattr(routes_board.engine, "fetch_shared_state", lambda k: [] if k == "directives" else {})


def test_root_renders_the_board_with_injected_data(client, monkeypatch):
    """注入必须真正替换内置数据——替换失败会让所有人看到 V6 自带的全量底单。"""
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    response = client.get("/")
    assert response.status_code == 200
    assert "ONLY-ONE" in response.text
    # V6 内置数据里的第一个项目名，出现即说明注入没生效。
    assert "硫代硫酸钠注射液" not in response.text
    assert "window.__DATA__=" in response.text


def test_board_page_injects_the_bridge_before_the_board_script(client, monkeypatch):
    """桥接必须排在看板脚本之前，否则看板顶层的同步初始化读不到服务端状态。"""
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    html = client.get("/").text
    bridge_at = html.find("window.__BRIDGE__=")
    data_at = html.find("window.__DATA__=")
    at = [html.find('<script src="/static/%s">' % name) for name in BRIDGE_SCRIPTS]
    assert all(pos > -1 for pos in at), "五个桥接文件都得注入：%s" % list(zip(BRIDGE_SCRIPTS, at))
    assert bridge_at < min(at), "__BRIDGE__ 要先于脚本，脚本一加载就读它"
    assert max(at) < data_at, "桥接必须排在看板脚本之前，否则顶层的同步初始化读不到服务端状态"
    assert BRIDGE_SCRIPTS[0] == "bridge-core.js" and at == sorted(at), \
        "core 必须第一个：它建 window.__PMB__，其余四个都从上面取"
    assert '"role":"项目管理员(PMO)"' in html
    assert '"rowKeys"' in html and '"edits"' in html


def test_the_log_page_flag_follows_the_role(client, monkeypatch):
    """页签靠这个标志位显示。PMO 有、董事长没有。"""
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert '"viewLog":true' in client.get("/").text.replace(" ", "")

    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant("董事长", "董事长")}))
    assert '"viewLog":false' in client.get("/").text.replace(" ", "")


def test_the_log_itself_is_withheld_server_side_not_just_hidden(client, monkeypatch):
    """看不到这一页的人，连数据都不下发。

    只藏前端页签是假防护：日志里有全所每个人的登录时间和来源 IP，
    __BRIDGE__ 就在页面源码里，打开开发者工具直接就能读。
    """
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant("董事长", "董事长")}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    html = client.get("/").text
    assert '"log":[]' in html.replace(" ", ""), "董事长不该拿到任何一条日志：" + html[:200]

    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    assert '"log":[]' not in client.get("/").text.replace(" ", ""), "PMO 该拿得到"


def test_board_page_ships_row_versions_next_to_row_keys(client, monkeypatch):
    """行版本号漏发 = 并发保护整段失效。

    bridge.js 的 ROW_VERSIONS 取自 ``__BRIDGE__.rowVersions``；不下发就恒为空，
    提交编辑时 version 一律 null，服务端那段 409 判断永远走不到——两个人同开一行，
    后保存的人会用自己那份过期快照静默抹掉前一个人的改动。
    """
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    html = client.get("/").text
    assert '"rowVersions"' in html, "__BRIDGE__ 里必须带行版本号"
    assert '"projects":[4]' in html, "版本号要与 rowKeys 同序原样下发"


def _bridge_of(html):
    """把页面里的 window.__BRIDGE__ 解出来。

    不能直接在整页 HTML 里找 `"prio"`：同一份 __BRIDGE__ 里还带着 fieldRules，
    优先度的**校验规则**是所有人都要下发的（前端据此当场标错），它里面就有这个词。
    按子串断言会永远为真，用例绿着、列权限其实没生效。
    """
    at = html.index("window.__BRIDGE__=") + len("window.__BRIDGE__=")
    depth = 0
    for i in range(at, len(html)):
        if html[i] == "{":
            depth += 1
        elif html[i] == "}":
            depth -= 1
            if depth == 0:
                return json.loads(html[at:i + 1])
    raise AssertionError("页面里的 __BRIDGE__ 没有配平的大括号")


@pytest.mark.parametrize("board_role, listed", [
    ("项目管理员(PMO)", True), ("Admin", True),
    ("项目负责人", False), ("科室主任", False), ("所长", False), ("董事长", False),
])
def test_priority_columns_are_only_shipped_to_those_who_may_change_them(
        client, monkeypatch, board_role, listed):
    """网格照着下发的 editableFields 决定哪几列可改（bridge-grid 的 col.ro）。

    不该改的人拿不到这几列，格子自然是灰的——前端一行判断都不用写。
    写侧另有 _check_fields 把同一刀再落一遍：只靠不下发是假防护，接口敞着。
    """
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant(board_role, board_role)}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    columns = _bridge_of(client.get("/").text)["editableFields"]["projects"]
    assert ("prio" in columns) is listed, board_role + " 拿到的列不对：" + str(columns)
    # 普通列一个都不能被裁掉——裁白名单最容易裁多。
    assert "name" in columns, "别的列谁都照改：" + str(columns)


def test_the_create_form_columns_come_from_the_registry(client, monkeypatch):
    """新增表单出的格子，和服务端建行时收的字段，必须是同一份。

    两边各持一份的症状是「页面上填得进去、保存说不接受」：2026-09-24 实测，建一条
    年度目标时填了大类 / KPI分组 / 是否纳入年度KPI 一律 422，而表单把它们都摆着。
    """
    from data.datasets import DATASET_NAMES, creatable_fields_for

    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant("Admin", "Admin")}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    bridge = _bridge_of(client.get("/").text)
    assert set(bridge["createFields"]["goals"]) == set(
        creatable_fields_for("goals", with_locked=True))
    # 主键缺一半会建出一条挂不上任何统计的行（row_key 变成 "P1|"）。
    assert set(bridge["requiredFields"]["goals"]) == {"code", "goal"}

    # 每张底单都要算一份，不只是「有建行专用列的」那几张。achieve 没有建行专用列，
    # 漏配的后果是表单把「计划数」也摆出来，而它是现算列，填了直接 422。
    for name in DATASET_NAMES:
        if name in {"projects", "it_projects"}:
            continue        # 它走专用接口，只认自己那 6 项
        assert set(bridge["createFields"][name]) == set(
            creatable_fields_for(name, with_locked=True)), name
    assert "planN" not in bridge["createFields"]["achieve"]


def test_default_month_takes_the_latest_month_in_the_monthly_ledger():
    """页头的月份下拉撤掉了，截止月由这里定——取错就是全站看错口径。"""
    data = {
        "meta": {"asOf": "2026-06"},
        "monthly": [
            {"code": "A", "ym": "2026-07"},
            {"code": "B", "ym": "2026-08"},
            {"code": "C", "ym": "2026-07"},
        ],
    }
    assert routes_board._latest_month(data) == "2026-08"


def test_default_month_ignores_rows_without_a_month():
    """19:06 那次导入就是 ym 全空——不能让空值把截止月顶成空字符串。"""
    data = {
        "meta": {"asOf": "2026-06"},
        "monthly": [{"code": "A", "ym": ""}, {"code": "B", "ym": None}, {"code": "C", "ym": "2026-08"}],
    }
    assert routes_board._latest_month(data) == "2026-08"


def test_default_month_falls_back_to_meta_when_no_monthly_rows():
    """还没导过月度支出时退回内置数据的成本截止月，不能是空的。"""
    assert routes_board._latest_month({"meta": {"asOf": "2026-06"}, "monthly": []}) == "2026-06"
    assert routes_board._latest_month({}) == ""


def test_board_page_ships_the_default_month(client, monkeypatch):
    """桥接层跑在 window.__DATA__ 之前，读不到 D.monthly，只能靠服务端下发这个值。"""
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert '"defaultMonth"' in client.get("/").text


def test_every_bridge_script_is_served(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    for name in BRIDGE_SCRIPTS:
        response = client.get("/static/" + name)
        assert response.status_code == 200, name
    assert "window.__BRIDGE__" in client.get("/static/bridge-core.js").text
    assert client.get("/static/../config.py").status_code in (404, 400)
    assert client.get("/static/bridge.js").status_code == 404, "拆分后这个文件已经不存在了"


def test_the_test_harness_loads_exactly_what_the_page_loads():
    """桥接层拆成了 5 个文件，页面注入一份清单、bridge.test.js 自己拼一份。

    两份漂了不会有任何人报错——测试照样全绿，只是绿的那份代码不是线上跑的那份。
    """
    import re
    from pathlib import Path

    source = Path(__file__).with_name("bridge.test.js").read_text(encoding="utf-8")
    listed = re.search(r"const BRIDGE_FILES = \[(.*?)\];", source, re.S)
    assert listed, "bridge.test.js 里找不到 BRIDGE_FILES，装载方式变了"
    assert re.findall(r"'([\w.-]+\.js)'", listed.group(1)) == list(BRIDGE_SCRIPTS)


def test_board_page_reports_503_when_data_is_unavailable(client, monkeypatch):
    """底单读不到时宁可报错，也不能渲染一个空看板让人误判为没数据。"""
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    _use_board_payload(monkeypatch, explode=True)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert client.get("/").status_code == 503


def test_datasets_endpoint_applies_the_visible_scope(client, monkeypatch):
    captured = {}

    def fake_build(scope, dept, person, allowed_datasets=None):
        captured.update(scope=scope, dept=dept, person=person)
        assert "projects" in allowed_datasets
        return {"projects": [], "meta": {}}

    _use_directory(
        monkeypatch,
        FakeDirectory({"uid-1": _grant("项目负责人", "项目负责人", (PERM_VIEW_OWN,))}),
    )
    monkeypatch.setattr(routes_board, "build_merged_board_data", fake_build)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert client.get("/api/datasets").status_code == 200
    assert captured == {"scope": "own", "dept": None, "person": "管静"}


def test_datasets_endpoint_needs_a_grant(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    assert client.get("/api/datasets").status_code == 403


def test_logout_clears_the_cookie(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    response = client.post("/auth/logout")
    assert response.status_code == 200
    assert response.cookies.get(SESSION_COOKIE_NAME) in (None, "")


def test_permission_summary_groups_by_role(client, monkeypatch):
    _use_directory(
        monkeypatch,
        FakeDirectory({
            "uid-1": _grant(),
            "uid-2": BoardGrant("uid-2", "张三", "项目负责人", "项目负责人", frozenset({PERM_VIEW_OWN})),
        }),
    )
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    payload = client.get("/api/permissions/summary").json()
    assert payload["totalUsers"] == 2
    assert {row["role"] for row in payload["roles"]} == {"PMO", "项目负责人"}
    assert next(row for row in payload["roles"] if row["role"] == "PMO")["pageCounts"]["log"] == 1


def test_self_check_uses_current_role_scope_permissions_and_pages(client, monkeypatch):
    grant = BoardGrant("uid-1", "管静", "项目负责人", "项目负责人",
                       frozenset({PERM_VIEW_OWN, PERM_EDIT_EXPORT}), frozenset({"progress"}))
    _use_directory(monkeypatch, FakeDirectory({"uid-1": grant}))
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    result = client.get("/api/bootstrap").json()
    assert result["configuredRole"] == "项目负责人"
    assert result["scope"] == "own"
    assert result["permissions"] == sorted([PERM_VIEW_OWN, PERM_EDIT_EXPORT])
    assert result["allowedPages"] == ["progress"]
    assert "可见业务页面" in client.get("/whoami").text


def test_residual_overlay_is_still_merged_so_nothing_is_lost(monkeypatch):
    """一层模型的兜底：历史覆盖层还没排空时，读取仍要把它合并进来。

    写入现在直接改 board_dataset_rows 的 payload，并顺手删掉这一行的覆盖层，
    所以老数据会随着编辑自然排空。但 merge_edits_into_rows.py 还没跑、或者存在
    对不上底单行的孤儿时，读取这一层必须兜住——宁可多合并一次，也不能让谁的编辑消失。
    """
    from data import payload as payload_module

    rows = {
        "projects": [("CA026", {"code": "CA026", "name": "注射用卡非佐米", "dept": "化学研究一室"})],
        "goals": [("CA026|获得批件", {"code": "CA026", "goal": "获得批件", "fin": "2026-03-10"})],
        "meta": [("meta", {"asOf": "2026-06"})],
    }
    overlay = {"goals": {"CA026|获得批件": {"fin": "2026-07-07", "status": "已完成"}}}
    monkeypatch.setattr(payload_module.engine, "fetch_dataset_rows_with_versions",
                        lambda datasets=None: {n: [(k, r, 1) for k, r in v] for n, v in rows.items()})
    monkeypatch.setattr(payload_module.engine, "fetch_row_edits", lambda: overlay)

    result = payload_module.build_board_payload("all", None, None)
    assert result["data"]["goals"][0]["fin"] == "2026-07-07"
    assert result["data"]["goals"][0]["status"] == "已完成"
    assert result["data"]["goals"][0]["code"] == "CA026", "覆盖层只盖它带的字段"
    assert result["data"]["projects"][0]["name"] == "注射用卡非佐米", "没有覆盖层的行原样返回"


def test_payload_no_longer_ships_an_edit_layer_to_the_browser(monkeypatch):
    """edits 恒为空：合并已经在服务端做完，再下发一份就会被前端叠第二次。"""
    from data import payload as payload_module

    rows = {"projects": [("CA026", {"code": "CA026", "name": "原名"})], "meta": [("meta", {})]}
    monkeypatch.setattr(payload_module.engine, "fetch_dataset_rows_with_versions",
                        lambda datasets=None: {n: [(k, r, 1) for k, r in v] for n, v in rows.items()})
    monkeypatch.setattr(payload_module.engine, "fetch_row_edits",
                        lambda: {"projects": {"CA026": {"name": "改过的名字"}}})

    result = payload_module.build_board_payload("all", None, None)
    assert result["data"]["projects"][0]["name"] == "改过的名字"
    assert result["edits"] == {name: {} for name in payload_module.EDITABLE_DATASETS if name not in {"it_projects", "engineering_worklist"}}
    assert set(result["edits"]) == set(payload_module.EDITABLE_DATASETS) - {"it_projects", "engineering_worklist"}


def test_row_keys_for_people_and_depts_follow_the_visible_scope(monkeypatch):
    """rowKeys 决定谁能写哪一行——depts / people 必须跟 data 裁到同一个范围。

    这两张表上没有项目号，按可见项目裁剪够不着它们，收口靠 restrict_org_wide。
    但它只裁 data；rowKeys 走的是另一条路（filter_dataset_pairs 的结果）。
    从底单详情页把这两张表开成可编辑起，漏掉这一刀就是越权写：写侧的
    _check_row_visible 只认 rowKeys，科室主任能直接 POST 改别的科室的编制和名册。
    """
    from data import payload as payload_module

    rows = {
        "projects": [("P1", {"code": "P1", "dept": "化学研究一室", "owner": "杨琳"})],
        "depts": [
            ("化学研究一室", {"dept": "化学研究一室", "director": "李彬", "n": 49}),
            ("化学研究二室", {"dept": "化学研究二室", "director": "张锋", "n": 34}),
        ],
        "people": [
            ("#0", {"name": "杨琳", "dept": "化学研究一室"}),
            ("#1", {"name": "张锋", "dept": "化学研究二室"}),
        ],
        "meta": [("meta", {})],
    }
    monkeypatch.setattr(payload_module.engine, "fetch_dataset_rows_with_versions",
                        lambda datasets=None: {n: [(k, r, 1) for k, r in v] for n, v in rows.items()})
    monkeypatch.setattr(payload_module.engine, "fetch_row_edits", lambda: {})

    scoped = payload_module.build_board_payload("dept", "化学研究一室", None)
    assert scoped["rowKeys"]["depts"] == ["化学研究一室"]
    assert scoped["rowKeys"]["people"] == ["#0"]
    # rowVersions 与 rowKeys 同序同长，裁剪之后不能错位。
    assert len(scoped["rowVersions"]["people"]) == len(scoped["rowKeys"]["people"])
    assert [row["dept"] for row in scoped["data"]["depts"]] == ["化学研究一室"]

    everything = payload_module.build_board_payload("all", None, None)
    assert everything["rowKeys"]["depts"] == ["化学研究一室", "化学研究二室"]
    assert everything["rowKeys"]["people"] == ["#0", "#1"]


def test_datasets_endpoint_returns_current_values(client, monkeypatch):
    """走完整路由再验一次：接口下发的就是当前值。"""
    from data import payload as payload_module

    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    monkeypatch.setattr(payload_module.engine, "fetch_dataset_rows_with_versions", lambda datasets=None: {
        "issues": [("#0", {"code": "FC181", "prog": 0, "status": "进行中"}, 1)],
        "meta": [("meta", {}, 1)],
    })
    monkeypatch.setattr(payload_module.engine, "fetch_row_edits",
                        lambda: {"issues": {"#0": {"prog": 60, "status": "已闭环"}}})
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    body = client.get("/api/datasets").json()
    assert body["issues"][0]["prog"] == 60
    assert body["issues"][0]["status"] == "已闭环"
    assert body["issues"][0]["code"] == "FC181"


# ---- 操作日志的可见范围 ----

def _log_payload():
    return {
        "data": {
            "projects": [],
            "people": [
                {"name": "杨琳", "dept": "化学研究一室"},
                {"name": "李彬", "dept": "化学研究一室"},
                {"name": "张锋", "dept": "化学研究二室"},
            ],
            "meta": {},
        },
        "rowKeys": {"projects": [], "goals": [], "issues": [], "risks": []},
        "edits": {"projects": {}, "goals": {}, "issues": {}, "risks": {}},
    }


def test_log_scope_all_sees_everyone(monkeypatch):
    """误导入这类事故要靠日志倒查是谁动了哪张底单，只看自己等于查不了。"""
    from auth.identity import BoardIdentity

    identity = BoardIdentity("uid-1", "管静", "项目管理员(PMO)", "all", None, None, "ok")
    assert routes_board._log_scope(identity, _log_payload()) == {"everyone": True}


def test_log_scope_dept_head_sees_their_department():
    from auth.identity import BoardIdentity

    identity = BoardIdentity("uid-2", "李彬", "科室主任", "dept", "化学研究一室", None, "ok")
    scope = routes_board._log_scope(identity, _log_payload())
    assert scope == {"actor_names": ["杨琳", "李彬"]}, scope
    assert "张锋" not in scope["actor_names"], "别的科室的人不该出现"


def test_log_scope_owner_sees_only_themselves():
    from auth.identity import BoardIdentity

    identity = BoardIdentity("uid-3", "杨琳", "项目负责人", "own", None, "杨琳", "ok")
    assert routes_board._log_scope(identity, _log_payload()) == {}


def test_log_query_filters_by_actor_name(monkeypatch):
    """科室主任那一档按 actor_name 匹配——日志里存的就是姓名，不是 userId。
    再并上自己的 user_id：名册里查不到自己时，不至于连自己的记录都看不见。"""
    from db import engine as real_engine

    seen = {}

    class Cur:
        def execute(self, sql, params=None):
            seen["sql"] = sql
            seen["params"] = params

        def fetchall(self):
            return []

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Conn:
        def cursor(self):
            return Cur()

        def close(self):
            pass

    monkeypatch.setattr(real_engine, "get_conn", lambda: Conn())
    real_engine.fetch_action_log("uid-2", actor_names=["杨琳", "李彬"])
    assert "`actor_name` IN (%s,%s)" in seen["sql"]
    assert "`user_id` = %s" in seen["sql"]
    assert seen["params"][:3] == ("杨琳", "李彬", "uid-2")

    real_engine.fetch_action_log("uid-1", everyone=True)
    assert "1 = 1" in seen["sql"], "全所那一档不该带 user_id 过滤"
    assert seen["params"] == (800,)

    real_engine.fetch_action_log("uid-3")
    assert "`user_id` = %s" in seen["sql"]
    assert seen["params"] == ("uid-3", 800)


def test_action_log_round_trips_the_page_it_happened_on(monkeypatch):
    """日志要能回答「这条改动是在哪一页做的」——出事故倒查时看的就是这个。
    老记录没有这一列，读出来给空串，前端显示「—」，不硬猜。"""
    from db import engine as real_engine

    seen = {"sql": [], "params": []}
    logged = []

    class Cur:
        def execute(self, sql, params=None):
            seen["sql"].append(sql)
            seen["params"].append(params)
            logged.append(params)

        def executemany(self, sql, rows):
            seen["sql"].append(sql)
            logged.extend(rows)

        def fetchall(self):
            return [
                {"acted_at": "2026/9/18 15:50:30", "actor_name": "罗洪浪", "action": "导入底单",
                 "detail": "问题闭环底单（50 行）", "page": "数据中心", "ip": "10.1.2.3"},
                {"acted_at": "2026/9/18 09:00:00", "actor_name": "罗洪浪", "action": "编辑",
                 "detail": "老记录", "page": None, "ip": None},
            ]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Conn:
        def cursor(self):
            return Cur()

        def close(self):
            pass

        def commit(self):
            pass

    monkeypatch.setattr(real_engine, "get_conn", lambda: Conn())

    real_engine.append_action_log("uid-1", [
        {"t": "2026/9/18 15:50:30", "who": "罗洪浪", "pg": "数据中心", "act": "导入底单",
         "det": "问题闭环底单（50 行）"},
        {"t": "2026/9/18 15:51:00", "who": "罗洪浪", "act": "查看", "det": "没记页面"},
        {"t": "2026/9/20 08:00:00", "who": "罗洪浪", "act": "登录", "det": "浏览器钉钉扫码",
         "ip": "10.1.2.3"},
    ])
    assert "`page`" in seen["sql"][0], "INSERT 要带上 page 列"
    assert "`ip`" in seen["sql"][0], "INSERT 要带上 ip 列——登录留痕靠它"
    assert logged[0] == ("uid-1", "罗洪浪", "2026/9/18 15:50:30", "导入底单",
                         "问题闭环底单（50 行）", "数据中心", None)
    assert logged[1][-2] is None, "没记页面的写 NULL，不写空串"
    assert logged[2][-1] == "10.1.2.3", "登录那条要带上来源 IP"

    rows = real_engine.fetch_action_log("uid-1")
    assert "`page`" in seen["sql"][-1], "SELECT 要带上 page 列"
    assert "`ip`" in seen["sql"][-1], "SELECT 要带上 ip 列"
    # 假游标按 `ORDER BY id DESC` 给（新在前），函数再翻回旧在前。
    assert [r["pg"] for r in rows] == ["", "数据中心"], "顺序仍是旧在前，老记录给空串"
    assert [r["ip"] for r in rows] == ["", "10.1.2.3"], "老记录没有 IP，给空串不硬猜"


def test_the_derived_field_rule_is_shipped_so_the_front_end_has_no_second_copy(
        client, monkeypatch):
    """哪几张表的哪几个字段跟着项目主数据走，只有 data/projects.py 一份。

    前端自己抄一份清单的话，后端加了字段前端还是旧的那几个——而页面上看不出来，
    只表现为「同一个项目在两个页面上叫两个名字」（2026-09-22 的 AV319 就是这样）。
    """
    from data.projects import DERIVED_FROM_PROJECT

    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant()}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    shipped = _bridge_of(client.get("/").text)["derivedFromProject"]
    assert shipped == {name: list(fields) for name, fields in DERIVED_FROM_PROJECT.items()}
    assert "nodes" not in shipped, "节点负责人不是项目负责人"


def test_board_ships_the_progress_numeric_rule(client, monkeypatch):
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant("Admin", "Admin")}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    bridge = _bridge_of(client.get("/").text)
    assert bridge["fieldRules"].get("prog") == {"kind": "num", "min": 0, "max": 100}, (
        "问题进度缺少数值规则，网格会将 100 作为字符串提交", bridge["fieldRules"])


@pytest.mark.parametrize("key,kind", [
    ("n", "int"), ("amt", "num"), ("tech", "list"), ("ym", "month"),
    ("planLast", "date"), ("nodes.st", "date"), ("issues.status", "enum"),
])
def test_board_ships_typed_grid_rules(client, monkeypatch, key, kind):
    _use_directory(monkeypatch, FakeDirectory({"uid-1": _grant("Admin", "Admin")}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    rules = _bridge_of(client.get("/").text)["fieldRules"]
    assert rules.get(key, {}).get("kind") == kind, (key, rules.get(key))


def test_field_rules_keep_generic_rules_and_scope_overrides(client, monkeypatch):
    grant = BoardGrant(user_id="uid-1", display_name="管静", role="Admin", board_role="Admin",
                       permissions=frozenset((PERM_VIEW_ALL, PERM_EDIT_EXPORT)),
                       allowed_pages=frozenset(("km",)))
    _use_directory(monkeypatch, FakeDirectory({"uid-1": grant}))
    _use_board_payload(monkeypatch)
    client.cookies.set(SESSION_COOKIE_NAME, _login_cookie())
    bridge = _bridge_of(client.get("/").text)
    rules = bridge["fieldRules"]
    assert rules.get("prog", {}).get("kind") == "num", "通用规则不以底单名为键"
    assert rules.get("projects.stage", {}).get("kind") == "enum"
    assert "issues.status" not in rules
    assert "nodes.seq" not in rules
    assert set(bridge["editableFields"]) == {"projects"}
