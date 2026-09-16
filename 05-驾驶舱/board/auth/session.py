# -*- coding: utf-8 -*-
"""浏览器会话：HMAC 签名的 Cookie，只存身份不存权限结论。

权限每次请求都重新判定（读 PermissionDirectory 的短期缓存），因此宜搭里
移除一个人后，其已签发的会话最迟在缓存 TTL 后失效。
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any

import config
from errors import AuthError


SESSION_COOKIE_NAME = "pm_board_session"
SSO_STATE_COOKIE_NAME = "pm_board_sso_state"
DEFAULT_SESSION_MAX_AGE = 8 * 60 * 60
SSO_STATE_MAX_AGE = 5 * 60


def identity_fingerprint(value: str) -> str:
    """Provide a stable, non-reversible identifier for permission diagnostics."""
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:12]


@dataclass(frozen=True)
class Principal:
    """当前钉钉登录人；identifiers 可能含企业 userId / unionId / openId。"""

    user_id: str
    display_name: str = ""
    identifiers: tuple[str, ...] = ()

    def __post_init__(self):
        primary = str(self.user_id or "").strip()
        if not primary:
            raise ValueError("Principal user_id is required.")
        values: list[str] = []
        for value in (primary, *(self.identifiers or ())):
            normalized = str(value or "").strip()
            if normalized and normalized not in values:
                values.append(normalized)
        object.__setattr__(self, "user_id", primary)
        object.__setattr__(self, "display_name", str(self.display_name or "").strip())
        object.__setattr__(self, "identifiers", tuple(values))


def encode_session(
    principal: Principal,
    *,
    secret: str,
    now: int | None = None,
    max_age: int = DEFAULT_SESSION_MAX_AGE,
) -> str:
    """Create a compact HMAC-signed session cookie value."""
    signing_secret = str(secret or "").encode("utf-8")
    if not signing_secret:
        raise AuthError("SESSION_NOT_CONFIGURED", "会话签名密钥未配置。")
    issued_at = int(time.time() if now is None else now)
    payload = {
        "v": 1,
        "uid": principal.user_id,
        "name": principal.display_name,
        "ids": list(principal.identifiers),
        "iat": issued_at,
        "exp": issued_at + max(60, int(max_age)),
    }
    encoded = base64.urlsafe_b64encode(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).decode("ascii").rstrip("=")
    signature = hmac.new(signing_secret, encoded.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{encoded}.{signature}"


def decode_session(
    token: str | None,
    *,
    secret: str,
    now: int | None = None,
) -> Principal | None:
    """Verify a session cookie and return no identity on any malformed input."""
    signing_secret = str(secret or "").encode("utf-8")
    if not signing_secret or not token or len(token) > 8192:
        return None
    try:
        encoded, signature = token.split(".", 1)
    except ValueError:
        return None
    try:
        expected = hmac.new(signing_secret, encoded.encode("ascii"), hashlib.sha256).hexdigest()
    except UnicodeEncodeError:
        return None
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        issued_at = int(payload["iat"])
        expires_at = int(payload["exp"])
        current = int(time.time() if now is None else now)
        if payload.get("v") != 1 or issued_at > current + 60 or expires_at <= current:
            return None
        user_id = str(payload.get("uid") or "").strip()
        display_name = str(payload.get("name") or "").strip()
        identifiers = tuple(str(value).strip() for value in payload.get("ids") or () if str(value).strip())
        return Principal(user_id, display_name, identifiers)
    except (KeyError, TypeError, ValueError, UnicodeError, binascii.Error, json.JSONDecodeError):
        return None


def auth_enabled() -> bool:
    return bool(config.BOARD_AUTH_ENABLED)


def session_from_request(request: Any) -> Principal | None:
    return decode_session(
        request.cookies.get(SESSION_COOKIE_NAME),
        secret=config.BOARD_SESSION_SECRET,
    )


def set_session_cookie(response: Any, principal: Principal) -> None:
    token = encode_session(
        principal,
        secret=config.BOARD_SESSION_SECRET,
        max_age=config.BOARD_SESSION_MAX_AGE_SECONDS,
    )
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=config.BOARD_SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=config.BOARD_SESSION_SECURE,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Any) -> None:
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")


def set_sso_state_cookie(response: Any, state: str) -> None:
    """Bind a browser-started OAuth request to the callback browser."""
    response.set_cookie(
        SSO_STATE_COOKIE_NAME,
        state,
        max_age=SSO_STATE_MAX_AGE,
        httponly=True,
        secure=config.BOARD_SESSION_SECURE,
        samesite="lax",
        path="/",
    )


def clear_sso_state_cookie(response: Any) -> None:
    response.delete_cookie(SSO_STATE_COOKIE_NAME, path="/")
