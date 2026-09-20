# -*- coding: utf-8 -*-
"""系统日志：登录留痕、来源 IP、以及「只有管理员和 PMO 能看」。

日志里有全所每个人的登录时间、来源 IP 和改动明细，不是业务数据。所以这一层盯三件事：

1. 权限收口在**服务端**——看不到这一页的人，连 ``B.log`` 都是空的。只藏前端页签的话，
   打开开发者工具看 ``__BRIDGE__`` 就能把别人的 IP 全读出来。
2. IP 只认 TCP 对端地址。``X-Forwarded-For`` 是客户端能随便写的头，前面没有反向代理
   时认它，等于让人自己往审计日志里填一个假 IP。
3. 登录本身要留痕——原来的日志只记「谁改了什么」，一个人进来翻一圈什么都没动就完全没记录。
"""
from __future__ import annotations

import pytest
from fastapi import Request

import config
from api import deps
from auth.permissions import (
    ALL_PERMISSIONS,
    LOG_VIEWER_ROLES,
    PERM_VIEW_ALL,
    BoardGrant,
)


def _grant(role: str, board_role: str) -> BoardGrant:
    return BoardGrant(user_id="uid-1", display_name="罗洪浪", role=role,
                      board_role=board_role, permissions=frozenset(ALL_PERMISSIONS))


# ---- 谁能看 ----

@pytest.mark.parametrize("board_role, allowed", [
    ("Admin", True),
    ("项目管理员(PMO)", True),
    ("董事长", False),          # 看得到全部项目，但日志不是业务数据
    ("所长", False),
    ("科室主任", False),
    ("项目负责人", False),
])
def test_only_admin_and_pmo_can_view_the_log(board_role, allowed):
    assert _grant("x", board_role).can_view_log is allowed


def test_the_role_list_holds_board_role_names_not_yida_ones():
    """宜搭里那个角色叫 PMO，看板里叫「项目管理员(PMO)」。写错一边就是谁都看不到。"""
    assert LOG_VIEWER_ROLES == {"Admin", "项目管理员(PMO)"}
    assert _grant("PMO", "项目管理员(PMO)").can_view_log is True
    assert _grant("PMO", "PMO").can_view_log is False, "看板角色名没映射过就不该放行"


def test_viewing_the_log_is_not_implied_by_seeing_every_project():
    """董事长有「查看全部项目」，但那是业务范围，跟看不看得到别人的登录 IP 是两回事。"""
    chairman = BoardGrant(user_id="u", display_name="x", role="董事长",
                          board_role="董事长", permissions=frozenset({PERM_VIEW_ALL}))
    assert chairman.can_view_all is True
    assert chairman.can_view_log is False


# ---- 来源 IP ----

def _request(peer: str | None, forwarded: str | None = None) -> Request:
    headers = []
    if forwarded is not None:
        headers.append((b"x-forwarded-for", forwarded.encode()))
    scope = {"type": "http", "headers": headers, "client": (peer, 5000) if peer else None}
    return Request(scope)


def test_ip_comes_from_the_socket_not_from_a_header(monkeypatch):
    """默认不认 X-Forwarded-For：前面没代理时认它，等于让人自己填一个假 IP 进审计日志。"""
    monkeypatch.setattr(config, "BOARD_TRUST_PROXY_IP", False)
    assert deps.client_ip(_request("10.1.2.3", forwarded="1.2.3.4")) == "10.1.2.3"


def test_the_header_is_honoured_only_when_a_proxy_is_declared(monkeypatch):
    """确实挂了会覆写该头的 nginx/SLB，才取链上最左边那个（原始客户端）。"""
    monkeypatch.setattr(config, "BOARD_TRUST_PROXY_IP", True)
    assert deps.client_ip(_request("172.17.0.1", forwarded="1.2.3.4, 172.17.0.1")) == "1.2.3.4"


def test_falls_back_to_the_socket_when_the_header_is_empty(monkeypatch):
    monkeypatch.setattr(config, "BOARD_TRUST_PROXY_IP", True)
    assert deps.client_ip(_request("10.1.2.3", forwarded="  ")) == "10.1.2.3"


def test_no_client_is_an_empty_string_not_a_crash(monkeypatch):
    """ASGI 的 client 允许是 None（比如走 unix socket）。写日志不能因此抛异常。"""
    monkeypatch.setattr(config, "BOARD_TRUST_PROXY_IP", False)
    assert deps.client_ip(_request(None)) == ""


def test_an_absurdly_long_header_is_cut_to_the_column_width(monkeypatch):
    """ip 列是 VARCHAR(45)。不截断的话这条 INSERT 整条失败，登录反而被日志拖垮。"""
    monkeypatch.setattr(config, "BOARD_TRUST_PROXY_IP", True)
    assert len(deps.client_ip(_request("10.0.0.1", forwarded="9" * 500))) == 45


# ---- 登录留痕 ----

def test_login_is_written_to_the_log_with_who_when_and_where(monkeypatch):
    """原来的日志只记「谁改了什么」，一个人进来翻一圈什么都没动就完全没记录。"""
    from api import routes_auth

    written = []
    monkeypatch.setattr(routes_auth.engine, "append_action_log",
                        lambda uid, entries: written.append((uid, entries)))
    monkeypatch.setattr(config, "BOARD_TRUST_PROXY_IP", False)

    class Who:
        user_id = "uid-9"
        display_name = "罗洪浪"

    routes_auth._record_login(Who(), _request("10.1.2.3"), "浏览器钉钉扫码")

    assert len(written) == 1
    user_id, entries = written[0]
    assert user_id == "uid-9"
    entry = entries[0]
    assert entry["who"] == "罗洪浪"
    assert entry["act"] == "登录"
    assert entry["det"] == "浏览器钉钉扫码"
    assert entry["ip"] == "10.1.2.3"
    assert entry["t"], "时间不能是空的，审计就是要按时间倒查"


def test_a_failing_log_write_does_not_block_the_login(monkeypatch, caplog):
    """人已经通过钉钉验明身份了，为了一条日志把人挡在门外不合适——但要留 error。"""
    from api import routes_auth

    def boom(uid, entries):
        raise RuntimeError("库挂了")

    monkeypatch.setattr(routes_auth.engine, "append_action_log", boom)
    monkeypatch.setattr(config, "BOARD_TRUST_PROXY_IP", False)

    class Who:
        user_id = "uid-9"
        display_name = "罗洪浪"

    with caplog.at_level("ERROR"):
        routes_auth._record_login(Who(), _request("10.1.2.3"), "钉钉工作台免登")
    assert "board_login_log_failed" in caplog.text, "静默吞掉的话，审计日志缺条目没人知道"


def test_both_login_paths_record(monkeypatch):
    """钉钉容器内免登和浏览器扫码是两条独立的路径，漏一条就有人永远不留痕。"""
    import inspect

    from api import routes_auth

    for name in ("dingtalk_login", "dingtalk_sso_callback"):
        source = inspect.getsource(getattr(routes_auth, name))
        assert "_record_login(" in source, f"{name} 没有登录留痕"
