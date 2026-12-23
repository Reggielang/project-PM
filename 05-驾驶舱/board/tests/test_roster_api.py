# -*- coding: utf-8 -*-
"""内部花名册接口只读数据库快照，刷新失败不破坏旧数据。"""
import datetime as dt
import io
import json

import pytest
from fastapi.testclient import TestClient

import config
from api.main import app
from dingtalk import roster, roster_http
from dingtalk.directory import DingTalkDirectoryError


class FakeRosterDb:
    def __init__(self):
        self.rows = []
        self.fail_insert = False
        self.paths = None
        self.fail_paths = False

    def connect(self):
        return FakeConn(self)


class FakeConn:
    def __init__(self, db):
        self.db = db
        self.pending = None
        self.paths = db.paths
        self.result = None

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        pass

    def execute(self, sql, params=None):
        if "GET_LOCK" in sql:
            self.result = {"acquired": 1}
        elif "RELEASE_LOCK" in sql:
            self.result = None
        elif sql.startswith("INSERT INTO `board_shared_state`"):
            assert params[0] == roster.SNAPSHOT_KEY
            if self.db.fail_paths:
                raise RuntimeError("部门快照写入失败")
            self.paths = json.loads(params[1])
        elif sql.startswith("DELETE"):
            self.pending = []
        elif sql.startswith("SELECT MAX"):
            self.result = {"snapshot_at": self.db.rows[0]["snapshot_at"] if self.db.rows else None}
        elif sql.startswith("SELECT `user_id`"):
            self.result = list(self.db.rows)
        else:
            raise AssertionError(sql)

    def executemany(self, sql, records):
        assert sql.startswith("INSERT INTO `board_roster_members`")
        if self.db.fail_insert:
            raise RuntimeError("写入中断")
        self.pending = [{
            "user_id": uid, "display_name": name, "department_id": dept_id,
            "department_name": dept_name, "inside_institute": inside,
            "snapshot_at": snapshot_at,
        } for uid, name, dept_id, dept_name, inside, snapshot_at in records]

    def fetchone(self):
        return self.result

    def fetchall(self):
        return self.result

    def commit(self):
        self.db.rows = self.pending
        self.db.paths = self.paths

    def rollback(self):
        self.pending = None

    def close(self):
        pass


def _stored_roster(monkeypatch):
    db = FakeRosterDb()
    monkeypatch.setattr(roster.engine, "get_conn", db.connect)
    saved = roster.Roster(
        {"张三": {"ids": ["u1"], "depts": ["研究所"], "inside": True}},
        1.0, [("u1", "张三", 1, "研究所", True)],
    )
    roster.save_snapshot(saved)
    return db


def test_内部接口拒绝无凭证请求且只读已有快照(monkeypatch):
    _stored_roster(monkeypatch)
    monkeypatch.setattr(roster, "build", lambda client=None: pytest.fail("读取接口不应请求钉钉"))
    client = TestClient(app)
    assert client.get("/internal/roster").status_code == 403
    assert client.get("/internal/roster", headers={"X-API-Key": "wrong"}).status_code == 403

    response = client.get("/internal/roster", headers={"X-API-Key": config.PM_API_KEY})
    assert response.status_code == 200
    assert response.json()["builtAt"] == 1.0  # 旧快照也不由周推送现场刷新
    assert response.json()["people"]["张三"]["ids"] == ["u1"]


def test_快照缺失时接口报错且不现拉(monkeypatch):
    monkeypatch.setattr(roster.engine, "get_conn", FakeRosterDb().connect)
    monkeypatch.setattr(roster, "build", lambda client=None: pytest.fail("不应请求钉钉"))
    response = TestClient(app).get("/internal/roster", headers={"X-API-Key": config.PM_API_KEY})
    assert response.status_code == 503


def test_内部接口只依赖现有PM密钥(monkeypatch):
    _stored_roster(monkeypatch)
    monkeypatch.setattr(config, "BOARD_SESSION_SECRET", "")
    client = TestClient(app)
    assert client.get("/internal/roster", headers={"X-API-Key": config.PM_API_KEY}).status_code == 200
    assert client.get("/internal/roster",
                      headers={"X-Board-Internal-Token": "old-token"}).status_code == 403
    monkeypatch.setattr(config, "PM_API_KEY", "")
    assert client.get("/internal/roster", headers={"X-API-Key": "any"}).status_code == 503


def test_刷新接口要求内部凭证并写入结构化表(monkeypatch):
    db = FakeRosterDb()
    monkeypatch.setattr(roster.engine, "get_conn", db.connect)
    calls = []

    def fake_build():
        calls.append(True)
        return roster.Roster(
            {"李四": {"ids": ["u2"], "depts": ["研究所"], "inside": True}},
            2.0, [("u2", "李四", 2, "研究所", True)],
        )

    monkeypatch.setattr(roster, "build", fake_build)
    client = TestClient(app)
    assert client.post("/internal/roster/refresh").status_code == 403
    assert calls == []

    response = client.post("/internal/roster/refresh",
                           headers={"X-API-Key": config.PM_API_KEY})
    assert response.status_code == 200
    assert response.json() == {"builtAt": 2.0, "names": 1, "memberships": 1}
    assert len(calls) == 1
    assert db.rows[0]["display_name"] == "李四"


def test_刷新接口拉取失败保留数据库旧快照(monkeypatch):
    _stored_roster(monkeypatch)

    def fail_build():
        raise DingTalkDirectoryError("第二个部门失败")

    monkeypatch.setattr(roster, "build", fail_build)
    response = TestClient(app).post("/internal/roster/refresh",
                                    headers={"X-API-Key": config.PM_API_KEY})
    assert response.status_code == 503
    assert roster.load_snapshot(ttl=-1).resolve("张三")[1] == "u1"


def test_周推送客户端只请求接口一次(monkeypatch):
    requests = []

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            self.close()

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        return Response(json.dumps({"builtAt": 2.0, "people": {
            "张三": {"ids": ["u1"], "depts": ["研究所"], "inside": True},
        }}).encode("utf-8"))

    monkeypatch.setattr(roster_http, "urlopen", fake_urlopen)
    resolved = roster_http.fetch()
    assert resolved.resolve("张三")[1] == "u1"
    assert len(requests) == 1
    assert requests[0][0].get_header("X-api-key") == config.PM_API_KEY


def test_刷新途中部门接口失败保留旧快照(monkeypatch):
    _stored_roster(monkeypatch)

    class PartialClient:
        configured = True

        def get_json(self, _path):
            return {"auth_org_scopes": {"authed_dept": [1]}}

        def post_json(self, path, data):
            dept = data["dept_id"]
            if path.endswith("department/get"):
                return {"result": {"name": str(dept), "parent_id": 0}}
            if path.endswith("department/listsub"):
                return {"result": [{"dept_id": 2}] if dept == 1 else []}
            if dept == 1:
                return {"result": {"list": [{"name": "新人", "userid": "new"}], "has_more": False}}
            raise DingTalkDirectoryError("第二个部门失败")

    monkeypatch.setattr(roster, "PUSH_INSTITUTE_DEPT_ID", "1")
    with pytest.raises(DingTalkDirectoryError, match="第二个部门"):
        fresh = roster.build(PartialClient())
        roster.save_snapshot(fresh)
    assert roster.load_snapshot(ttl=-1).resolve("张三")[1] == "u1"


def test_数据库写入失败旧快照仍可读(monkeypatch):
    db = _stored_roster(monkeypatch)
    db.fail_insert = True
    with pytest.raises(RuntimeError, match="写入中断"):
        roster.save_snapshot(roster.Roster({}, 2.0, [("new", "新人", 2, "新部门", False)]))
    assert roster.load_snapshot(ttl=-1).resolve("张三")[1] == "u1"
    assert roster.load_snapshot(ttl=-1).resolve("新人")[0] == roster.UNKNOWN


def test_部门路径使用真实上下级且与成员一起回滚(monkeypatch):
    db = _stored_roster(monkeypatch)
    monkeypatch.setattr(roster, "PUSH_INSTITUTE_DEPT_ID", 1)

    class Client:
        configured = True

        def get_json(self, path):
            return {"auth_org_scopes": {"authed_dept": [1]}}

        def post_json(self, path, data):
            dept = data["dept_id"]
            if path.endswith("department/get"):
                return {"result": {"name": ["汇宇制药", "生产体系", "制剂生产中心"][dept-1], "parent_id": dept-1}}
            if path.endswith("department/listsub"):
                return {"result": [{"dept_id": dept+1}] if dept < 3 else []}
            return {"result": {"list": [{"name": "新人", "userid": "new"}] if dept == 3 else []}}

    fresh = roster.build(Client())
    roster.save_snapshot(fresh)
    assert db.paths == [["汇宇制药"], ["汇宇制药", "生产体系"], ["汇宇制药", "生产体系", "制剂生产中心"]]
    db.fail_paths = True
    with pytest.raises(RuntimeError, match="部门快照写入失败"):
        roster.save_snapshot(roster.Roster({}, fresh.built_at + 1, [("x", "其他人", 1, "其他部门", False)], [["其他部门"]]))
    assert db.paths[-1][-1] == "制剂生产中心"
    assert roster.load_snapshot(ttl=-1).resolve("新人")[1] == "new"
    with pytest.raises(roster.RosterError):
        roster._department_paths({1: {"name": "循环节点", "parent": 1}})


def test_旧刷新不能覆盖较新的数据库快照(monkeypatch):
    _stored_roster(monkeypatch)
    with pytest.raises(roster.RosterError, match="更新的花名册"):
        roster.save_snapshot(roster.Roster({}, 0.0, [("old", "旧人", 2, "旧部门", False)]))
    assert roster.load_snapshot(ttl=-1).resolve("张三")[1] == "u1"


def test_结构化行可还原跨部门与重名索引(monkeypatch):
    db = FakeRosterDb()
    monkeypatch.setattr(roster.engine, "get_conn", db.connect)
    roster.save_snapshot(roster.Roster({}, 2.0, [
        ("u1", "张三", 1, "研究所", True),
        ("u1", "张三", 2, "生产部", False),
        ("u2", "张三", 3, "注册部", False),
        ("u3", "李四", 2, "生产部", False),
    ]))
    saved = roster.load_snapshot(ttl=-1)
    assert saved.resolve("张三")[0] == roster.AMBIGUOUS
    assert saved.inside("张三") is True
    assert saved.resolve("李四") == (roster.RESOLVED, "u3", "生产部")
    assert saved.inside("李四") is False
    assert db.rows[0]["snapshot_at"] == dt.datetime(1970, 1, 1, 0, 0, 2)


def test_portal_roster_requires_admin_and_serializes(monkeypatch):
    from api import routes_center, routes_roster
    from fastapi import HTTPException
    client = TestClient(app)
    path = '/api/center/roster/refresh'
    def deny(request):
        raise HTTPException(403)
    monkeypatch.setattr(routes_center, 'portal_admin', deny)
    assert client.post(path).status_code == 403
    assert client.get('/api/center/roster').status_code == 403
    monkeypatch.setattr(routes_center, 'portal_admin', lambda request: 'admin')
    saved = []
    monkeypatch.setattr(roster, 'build', lambda: 'fresh')
    monkeypatch.setattr(roster, 'save_snapshot', saved.append)
    with routes_roster._refreshing:
        assert client.post(path).status_code == 409
    assert not saved
    assert client.post(path).status_code == 202
    assert saved == ['fresh']
    assert not routes_roster._failed and not routes_roster._refreshing.locked()


def test_manual_roster_failure_unlocks(monkeypatch):
    from api import routes_roster
    monkeypatch.setattr(routes_roster, '_failed', False)
    def fail():
        raise DingTalkDirectoryError('failed')
    monkeypatch.setattr(roster, 'build', fail)
    assert routes_roster._refreshing.acquire(blocking=False)
    routes_roster._manual_refresh()
    assert routes_roster._failed and not routes_roster._refreshing.locked()


def test_directory_retry_only_network(monkeypatch):
    attempts = []
    monkeypatch.setattr(roster.time, 'sleep', lambda seconds: None)
    def request():
        attempts.append(1)
        if len(attempts) < 3:
            raise DingTalkDirectoryError('network') from TimeoutError()
        return 'done'
    assert roster._read_directory(request) == 'done'
    assert len(attempts) == 3
    def denied():
        attempts.append(1)
        raise DingTalkDirectoryError('denied')
    with pytest.raises(DingTalkDirectoryError):
        roster._read_directory(denied)
    assert len(attempts) == 4
