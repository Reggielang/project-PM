# -*- coding: utf-8 -*-
"""写回接口：每个写操作都必须独立校验权限位。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api import deps, routes_state
from api.main import app
from auth.permissions import (
    PERM_CONFIG_AI,
    PERM_DIRECT,
    PERM_EXPORT_MONTHLY,
    PERM_IMPORT_EXPORT,
    PERM_REPORT,
    PERM_VIEW_ALL,
    PERM_VIEW_OWN,
    BoardGrant,
)
from auth.session import SESSION_COOKIE_NAME, Principal, encode_session
from tests.conftest import TEST_SECRET
from tests.test_api import FakeDirectory


@pytest.fixture
def client():
    return TestClient(app)


def _login(client, monkeypatch, permissions):
    grant = BoardGrant(
        user_id="uid-1",
        display_name="管静",
        role="PMO",
        board_role="项目管理员(PMO)",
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
        self.files = []
        self.existing = {}

    def apply_row_edits(self, changes, actor, actor_name=""):
        self.edits = (changes, actor, actor_name)

    def append_dataset_row(self, dataset, row_key, payload, actor):
        self.rows.append((dataset, row_key, payload, actor))

    def save_user_state(self, user_id, state):
        self.state = (user_id, state)

    def append_action_log(self, user_id, entries):
        self.log = (user_id, entries)
        return len(entries)

    def save_shared_state(self, key, payload, updated_by):
        self.shared[key] = (payload, updated_by)

    def replace_dataset(self, name, rows, updated_by=None):
        self.datasets[name] = list(rows)
        return len(self.datasets[name])

    def save_file(self, kind, filename, **kwargs):
        self.files.append(dict(kind=kind, filename=filename, **kwargs))
        return len(self.files)

    def fetch_dataset_rows_with_keys(self):
        return self.existing

    def latest_snapshot_hash(self, dataset):
        for row in reversed(self.files):
            if row["kind"] == "snapshot" and row.get("dataset") == dataset:
                return row.get("content_hash")
        return None

    def list_files(self, limit=100, owner=None):
        return [
            dict(row, id=index + 1, created_at=None,
                 xlsx_bytes=len(row.get("content_xlsx") or b""))
            for index, row in enumerate(self.files)
            if owner is None or row.get("created_by") == owner
        ]

    def fetch_file(self, file_id, owner=None):
        if not (1 <= file_id <= len(self.files)):
            return None
        row = self.files[file_id - 1]
        if owner is not None and row.get("created_by") != owner:
            return None
        return dict(row, id=file_id)


@pytest.fixture
def fake_engine(monkeypatch):
    recorder = RecordingEngine()
    monkeypatch.setattr(routes_state, "engine", recorder)
    return recorder


def test_edits_need_the_report_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL])
    response = client.post("/api/edits", json={"changes": [{"dataset": "projects", "rowKey": "P1", "patch": {"name": "x"}}]})
    assert response.status_code == 403
    assert fake_engine.edits is None


def test_edits_are_written_per_row_with_the_session_actor(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_REPORT])
    response = client.post("/api/edits", json={"changes": [
        {"dataset": "projects", "rowKey": "P1", "patch": {"name": "新名"}},
        {"dataset": "issues", "rowKey": "#3", "patch": None},
    ]})
    assert response.status_code == 200
    changes, actor, actor_name = fake_engine.edits
    assert actor == "uid-1" and actor_name == "管静"
    assert changes == [
        {"dataset": "projects", "rowKey": "P1", "patch": {"name": "新名"}},
        {"dataset": "issues", "rowKey": "#3", "patch": None},
    ]


def test_edits_reject_unknown_or_non_editable_datasets(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_REPORT])
    assert client.post("/api/edits", json={"changes": [{"dataset": "nope", "rowKey": "a", "patch": {}}]}).status_code == 422
    assert client.post("/api/edits", json={"changes": [{"dataset": "people", "rowKey": "a", "patch": {}}]}).status_code == 422
    assert fake_engine.edits is None


def test_new_row_gets_a_generated_key(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_REPORT])
    response = client.post("/api/rows", json={"dataset": "issues", "payload": {"desc": "新问题"}})
    assert response.status_code == 200
    row_key = response.json()["rowKey"]
    assert row_key.startswith("new-")
    assert fake_engine.rows == [("issues", row_key, {"desc": "新问题"}, "uid-1")]


def test_new_project_row_uses_its_natural_key(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_REPORT])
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


def test_ai_config_needs_its_own_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_REPORT])
    assert client.put("/api/shared/ai", json={"payload": {"url": "x"}}).status_code == 403
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_CONFIG_AI])
    assert client.put("/api/shared/ai", json={"payload": {"url": "x"}}).status_code == 200


def test_dataset_import_needs_the_import_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_REPORT])
    assert client.put("/api/datasets/projects", json={"rows": []}).status_code == 403
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
    response = client.put("/api/datasets/projects", json={"rows": [{"code": "P1"}, {"code": "P2"}]})
    assert response.status_code == 200
    assert [key for key, _row in fake_engine.datasets["projects"]] == ["P1", "P2"]


def test_dataset_import_dedupes_repeated_keys(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
    client.put("/api/datasets/projects", json={"rows": [{"code": "P1"}, {"code": "P1"}]})
    assert [key for key, _row in fake_engine.datasets["projects"]] == ["P1", "P1#1"]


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
    _login(client, monkeypatch, [PERM_REPORT, PERM_IMPORT_EXPORT])
    assert client.post("/api/edits", json={"changes": []}).status_code == 403
    assert client.put("/api/datasets/projects", json={"rows": []}).status_code == 403


# ---- 导入导出留档 ----

def test_export_archive_needs_the_import_export_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL])
    body = {"category": "dataset", "filename": "底单全量_x.csv", "content": "a,b"}
    assert client.post("/api/files", json=body).status_code == 403
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
    assert client.post("/api/files", json=body).status_code == 200
    assert fake_engine.files[0]["kind"] == "export"


def test_report_archive_uses_the_monthly_report_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
    body = {"category": "report", "filename": "月度工作报告_2026-08.doc", "content": "<html></html>"}
    assert client.post("/api/files", json=body).status_code == 403
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_EXPORT_MONTHLY])
    assert client.post("/api/files", json=body).status_code == 200


def test_csv_archive_also_stores_an_xlsx_copy(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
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
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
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
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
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
    _login(client, monkeypatch, [PERM_VIEW_OWN, PERM_IMPORT_EXPORT])
    assert client.get("/api/files").json()["files"] == []
    assert client.get("/api/files/1").status_code == 404
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
    assert len(client.get("/api/files").json()["files"]) == 1
    assert client.get("/api/files/1").status_code == 200


def test_download_returns_xlsx_by_default_and_csv_on_request(client, monkeypatch, fake_engine):
    fake_engine.files.append({
        "kind": "export", "filename": "底单全量_x.csv", "created_by": "uid-1",
        "content_text": "a,b", "content_xlsx": b"PKfake", "dataset": None, "row_count": None,
        "created_by_name": "管静",
    })
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
    xlsx = client.get("/api/files/1")
    assert xlsx.content == b"PKfake"
    assert "spreadsheetml" in xlsx.headers["content-type"]
    csv = client.get("/api/files/1?fmt=csv")
    assert csv.content.decode("utf-8-sig") == "a,b"


def test_import_snapshots_the_previous_rows_first(client, monkeypatch, fake_engine):
    """整表导入不可逆，覆盖前必须留一份快照，否则误导入无法回退。"""
    fake_engine.existing = {"projects": [("P1", {"code": "P1"}), ("P2", {"code": "P2"})]}
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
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
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
    response = client.put("/api/datasets/projects", json={"rows": [{"code": "NEW"}]})
    assert response.status_code == 503
    assert "projects" not in fake_engine.datasets, "快照失败时不应已经覆盖数据"


def test_repeated_import_of_the_same_data_stores_one_snapshot(client, monkeypatch, fake_engine):
    """反复导入同一份底单是常态，内容没变就不该反复存快照。"""
    fake_engine.existing = {"projects": [("P1", {"code": "P1"})]}
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
    client.put("/api/datasets/projects", json={"rows": [{"code": "A"}]})
    client.put("/api/datasets/projects", json={"rows": [{"code": "B"}]})
    snapshots = [f for f in fake_engine.files if f["kind"] == "snapshot"]
    assert len(snapshots) == 1, "覆盖前数据没变，第二次不应再存快照"
    assert snapshots[0]["content_hash"]


def test_snapshot_is_stored_again_once_the_data_changes(client, monkeypatch, fake_engine):
    fake_engine.existing = {"projects": [("P1", {"code": "P1"})]}
    _login(client, monkeypatch, [PERM_VIEW_ALL, PERM_IMPORT_EXPORT])
    client.put("/api/datasets/projects", json={"rows": [{"code": "A"}]})
    fake_engine.existing = {"projects": [("P9", {"code": "P9"})]}
    client.put("/api/datasets/projects", json={"rows": [{"code": "B"}]})
    snapshots = [f for f in fake_engine.files if f["kind"] == "snapshot"]
    assert len(snapshots) == 2
    assert snapshots[0]["content_hash"] != snapshots[1]["content_hash"]
