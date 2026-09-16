# -*- coding: utf-8 -*-
"""AI 分析接口：服务端代调模型 + 结论缓存。

这些用例一律打桩模型调用；真实 .env 里配了内网模型地址，
漏打桩的话用例会真的打过去——表现为耗时从毫秒级变成秒级。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import config
from ai import client as ai_client
from api import deps, routes_ai
from api.main import app
from auth.identity import DepartmentResolver
from auth.permissions import PERM_VIEW_ALL, PERM_VIEW_DEPT, BoardGrant
from auth.session import SESSION_COOKIE_NAME, Principal, encode_session
from tests.conftest import TEST_SECRET
from tests.test_api import FakeDirectory


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def offline_ai(monkeypatch):
    """默认把模型配置清空，用例要测通路时自己再设。"""
    monkeypatch.setattr(config, "AI_URL", "")
    monkeypatch.setattr(config, "AI_MODEL", "")


class RecordingEngine:
    def __init__(self):
        self.saved = {}
        self.reads = 0

    def fetch_shared_state(self, key):
        self.reads += 1
        return self.saved.get(key)

    def save_shared_state(self, key, payload, updated_by):
        self.saved[key] = payload


@pytest.fixture
def fake_engine(monkeypatch):
    recorder = RecordingEngine()
    monkeypatch.setattr(routes_ai, "engine", recorder)
    return recorder


def _login(client, monkeypatch, permissions=(PERM_VIEW_ALL,)):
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


def _use_model(monkeypatch, reply="分析结论", calls=None):
    monkeypatch.setattr(config, "AI_URL", "http://ai.internal:8112")
    monkeypatch.setattr(config, "AI_MODEL", "deepseek-v4.1-flash")

    def fake_chat(prompt):
        if calls is not None:
            calls.append(prompt)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(ai_client, "chat", fake_chat)


def test_analyze_requires_login(client, monkeypatch, fake_engine):
    monkeypatch.setattr(deps, "PERMISSIONS", FakeDirectory({}))
    assert client.post("/api/ai/analyze", json={"prompt": "x"}).status_code == 401


def test_analyze_needs_a_view_permission(client, monkeypatch, fake_engine):
    _login(client, monkeypatch, permissions=())
    assert client.post("/api/ai/analyze", json={"prompt": "x"}).status_code == 403


def test_analyze_returns_the_model_output_and_caches_it(client, monkeypatch, fake_engine):
    _login(client, monkeypatch)
    calls = []
    _use_model(monkeypatch, "整体状况：进度落后。\n1. PMO 牵头追赶。", calls)

    response = client.post("/api/ai/analyze", json={"prompt": "分析项目总览"})
    assert response.status_code == 200
    body = response.json()
    assert body["content"] == "整体状况：进度落后。\n1. PMO 牵头追赶。"
    assert body["cached"] is False
    assert body["at"], "要带上分析时间，面板靠它标明结论是哪天算的"
    assert calls == ["分析项目总览"]
    assert len(fake_engine.saved) == 1


def test_same_prompt_hits_the_cache_and_skips_the_model(client, monkeypatch, fake_engine):
    _login(client, monkeypatch)
    calls = []
    _use_model(monkeypatch, "结论", calls)

    client.post("/api/ai/analyze", json={"prompt": "同一份数据"})
    second = client.post("/api/ai/analyze", json={"prompt": "同一份数据"})
    assert second.json()["content"] == "结论"
    assert second.json()["cached"] is True
    assert calls == ["同一份数据"], "第二次不应再打模型"


def test_different_prompts_do_not_share_a_cache_entry(client, monkeypatch, fake_engine):
    _login(client, monkeypatch)
    calls = []
    _use_model(monkeypatch, "结论", calls)
    client.post("/api/ai/analyze", json={"prompt": "全部项目"})
    client.post("/api/ai/analyze", json={"prompt": "本科室项目"})
    assert calls == ["全部项目", "本科室项目"]
    assert len(fake_engine.saved) == 2


def test_refresh_bypasses_the_cache(client, monkeypatch, fake_engine):
    _login(client, monkeypatch)
    calls = []
    _use_model(monkeypatch, "结论", calls)

    client.post("/api/ai/analyze", json={"prompt": "同一份数据"})
    forced = client.post("/api/ai/analyze", json={"prompt": "同一份数据", "refresh": True})
    assert forced.json()["cached"] is False
    assert calls == ["同一份数据", "同一份数据"]


def test_data_changes_do_not_invalidate_the_cache(client, monkeypatch, fake_engine):
    """核心诉求：底单改了、编辑了一行，进页面读的还是上次那份结论，不重新调模型。"""
    _login(client, monkeypatch)
    calls = []
    _use_model(monkeypatch, "结论", calls)

    first = {"prompt": "【成本分析】要点…SU083-A 1120.1%", "page": "cost", "asOf": "2026-06"}
    client.post("/api/ai/analyze", json=first)
    # 同一页同一个月，但数据变了 —— prompt 完全不同
    changed = {"prompt": "【成本分析】要点…SU083-A 998.0%（改过预算）", "page": "cost", "asOf": "2026-06"}
    second = client.post("/api/ai/analyze", json=changed)

    assert second.json()["cached"] is True
    assert calls == ["【成本分析】要点…SU083-A 1120.1%"], "数据变动不该触发重算"
    assert len(fake_engine.saved) == 1


def test_reanalyze_overwrites_the_cached_conclusion(client, monkeypatch, fake_engine):
    _login(client, monkeypatch)
    calls = []
    _use_model(monkeypatch, "结论", calls)
    body = {"prompt": "要点", "page": "cost", "asOf": "2026-06"}
    client.post("/api/ai/analyze", json=body)
    client.post("/api/ai/analyze", json=dict(body, refresh=True))
    assert len(calls) == 2
    assert len(fake_engine.saved) == 1, "重新分析应覆盖同一个键，不是另存一份"


def test_each_page_and_month_caches_separately(client, monkeypatch, fake_engine):
    _login(client, monkeypatch)
    calls = []
    _use_model(monkeypatch, "结论", calls)
    client.post("/api/ai/analyze", json={"prompt": "p", "page": "cost", "asOf": "2026-06"})
    client.post("/api/ai/analyze", json={"prompt": "p", "page": "risk", "asOf": "2026-06"})
    client.post("/api/ai/analyze", json={"prompt": "p", "page": "cost", "asOf": "2026-07"})
    assert len(fake_engine.saved) == 3, "页签、截止月各自一份结论"
    assert len(calls) == 3


def test_visible_scope_comes_from_the_server_not_the_request(client, monkeypatch, fake_engine):
    """可见范围若能由前端左右，改个参数就能读到别人范围内的结论。"""
    _login(client, monkeypatch)
    _use_model(monkeypatch, "全所结论")
    client.post("/api/ai/analyze", json={"prompt": "p", "page": "cost", "asOf": "2026-06"})
    key_all = next(iter(fake_engine.saved))

    # 换一个只能看本科室的人，同样的页签与月份
    fake_engine.saved.clear()
    _login(client, monkeypatch, permissions=(PERM_VIEW_DEPT,))
    monkeypatch.setattr(deps, "DEPARTMENTS", DepartmentResolver(resolver=lambda ids: [
        {"user_id": next(iter(ids)), "department_name": "化学研究一室", "lookup_status": "OK"}]))
    client.post("/api/ai/analyze", json={"prompt": "p", "page": "cost", "asOf": "2026-06"})
    key_dept = next(iter(fake_engine.saved))
    assert key_dept != key_all, "可见范围不同的人不能共用一份结论"


def test_unconfigured_ai_reports_503_not_a_model_error(client, monkeypatch, fake_engine):
    _login(client, monkeypatch)
    response = client.post("/api/ai/analyze", json={"prompt": "x"})
    assert response.status_code == 503
    assert fake_engine.reads == 0, "没配置就不该去查缓存"


def test_model_failure_surfaces_as_502_with_a_safe_message(client, monkeypatch, fake_engine):
    _login(client, monkeypatch)
    _use_model(monkeypatch, ai_client.AIError("模型服务不可达或超时"))
    response = client.post("/api/ai/analyze", json={"prompt": "x"})
    assert response.status_code == 502
    assert response.json()["detail"] == "模型服务不可达或超时"
    assert fake_engine.saved == {}, "失败不该写缓存"


def test_overlong_prompt_is_rejected(client, monkeypatch, fake_engine):
    _login(client, monkeypatch)
    _use_model(monkeypatch)
    response = client.post("/api/ai/analyze", json={"prompt": "x" * (routes_ai.MAX_PROMPT_CHARS + 1)})
    assert response.status_code == 422


def test_empty_prompt_is_rejected(client, monkeypatch, fake_engine):
    _login(client, monkeypatch)
    _use_model(monkeypatch)
    assert client.post("/api/ai/analyze", json={"prompt": ""}).status_code == 422


class TestClientEnd:
    """ai/client.py 里与模型服务衔接的细节。"""

    def test_url_suffix_v1_is_not_doubled(self, monkeypatch):
        monkeypatch.setattr(config, "AI_URL", "http://172.16.31.200:8112/v1")
        assert ai_client._endpoint() == "http://172.16.31.200:8112/v1/chat/completions"

    def test_bare_host_gets_v1(self, monkeypatch):
        monkeypatch.setattr(config, "AI_URL", "http://172.16.31.200:8112")
        assert ai_client._endpoint() == "http://172.16.31.200:8112/v1/chat/completions"

    def test_null_content_is_an_error_not_a_success(self):
        """思考链吃光 max_tokens 时 content 是 null，当成成功会让面板渲染空白。"""
        payload = {"choices": [{"message": {"role": "assistant", "content": None}}],
                   "usage": {"completion_tokens_details": {"reasoning_tokens": 400}}}
        with pytest.raises(ai_client.AIError):
            ai_client._content(payload)

    def test_missing_choices_is_an_error(self):
        with pytest.raises(ai_client.AIError):
            ai_client._content({})

    def test_content_is_stripped(self):
        payload = {"choices": [{"message": {"content": "  结论  "}}]}
        assert ai_client._content(payload) == "结论"

    def test_thinking_is_disabled_in_the_request_body(self, monkeypatch):
        """不关思考链时同一条分析要 12.6s，1700+ token 花在思考上。"""
        monkeypatch.setattr(config, "AI_URL", "http://ai.internal:8112")
        monkeypatch.setattr(config, "AI_MODEL", "deepseek-v4.1-flash")
        sent = {}

        class FakeResponse:
            def read(self):
                return b'{"choices":[{"message":{"content":"ok"}}]}'

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def fake_urlopen(request, timeout=None):
            sent["body"] = request.data
            sent["url"] = request.full_url
            return FakeResponse()

        monkeypatch.setattr(ai_client.urllib.request, "urlopen", fake_urlopen)
        assert ai_client.chat("提示") == "ok"

        import json

        body = json.loads(sent["body"].decode("utf-8"))
        assert body["chat_template_kwargs"] == {"thinking": False}
        assert body["model"] == "deepseek-v4.1-flash"
        assert sent["url"] == "http://ai.internal:8112/v1/chat/completions"
