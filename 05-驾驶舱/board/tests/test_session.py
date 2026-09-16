# -*- coding: utf-8 -*-
"""会话 Cookie：签名、过期与畸形输入。"""
from __future__ import annotations

import pytest

from auth.session import Principal, decode_session, encode_session
from errors import AuthError


SECRET = "test-secret"


def test_round_trip_keeps_all_identifiers():
    principal = Principal("uid-1", "杨琳", ("uid-1", "union-1", "open-1"))
    token = encode_session(principal, secret=SECRET, now=1000, max_age=600)
    decoded = decode_session(token, secret=SECRET, now=1100)
    assert decoded.user_id == "uid-1"
    assert decoded.display_name == "杨琳"
    assert decoded.identifiers == ("uid-1", "union-1", "open-1")


def test_expired_session_is_rejected():
    token = encode_session(Principal("uid-1"), secret=SECRET, now=1000, max_age=600)
    assert decode_session(token, secret=SECRET, now=1601) is None


def test_tampered_payload_is_rejected():
    token = encode_session(Principal("uid-1"), secret=SECRET, now=1000)
    encoded, signature = token.split(".", 1)
    assert decode_session(f"{encoded}x.{signature}", secret=SECRET, now=1000) is None


def test_other_secret_cannot_forge_a_session():
    token = encode_session(Principal("uid-1"), secret="attacker", now=1000)
    assert decode_session(token, secret=SECRET, now=1000) is None


@pytest.mark.parametrize("token", [None, "", "no-dot", "a.b", "." * 10])
def test_malformed_tokens_return_no_identity(token):
    assert decode_session(token, secret=SECRET) is None


def test_missing_secret_refuses_to_sign():
    with pytest.raises(AuthError) as excinfo:
        encode_session(Principal("uid-1"), secret="")
    assert excinfo.value.code == "SESSION_NOT_CONFIGURED"


def test_principal_requires_a_user_id():
    with pytest.raises(ValueError):
        Principal("  ")
