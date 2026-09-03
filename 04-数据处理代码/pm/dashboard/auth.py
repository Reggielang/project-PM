"""DingTalk H5 identity and YiDa dashboard-permission checks."""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urlencode

import config
from dingtalk.recipients import resolve_dashboard_user_ids


SESSION_COOKIE_NAME = "pm_dashboard_session"
SSO_STATE_COOKIE_NAME = "pm_dingtalk_sso_state"
DEFAULT_SESSION_MAX_AGE = 8 * 60 * 60
SSO_STATE_MAX_AGE = 5 * 60
LOGGER = logging.getLogger(__name__)


def _identity_fingerprint(value: str) -> str:
    """Provide a stable, non-reversible identifier for permission diagnostics."""
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:12]


class DashboardAuthError(RuntimeError):
    """A safe, classified authentication/authorization failure."""

    def __init__(self, code: str, message: str = "Dashboard authentication failed."):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class DashboardPrincipal:
    """The current DingTalk person; identifiers may contain unionId/openId/userId."""

    user_id: str
    display_name: str = ""
    identifiers: tuple[str, ...] = ()

    def __post_init__(self):
        primary = str(self.user_id or "").strip()
        if not primary:
            raise ValueError("Dashboard principal user_id is required.")
        values: list[str] = []
        for value in (primary, *(self.identifiers or ())):
            normalized = str(value or "").strip()
            if normalized and normalized not in values:
                values.append(normalized)
        object.__setattr__(self, "user_id", primary)
        object.__setattr__(self, "display_name", str(self.display_name or "").strip())
        object.__setattr__(self, "identifiers", tuple(values))


def _unique_text(values: list[Any]) -> tuple[str, ...]:
    output: list[str] = []
    for value in values:
        value = str(value or "").strip()
        if value and value not in output:
            output.append(value)
    return tuple(output)


def _request_json(
    method: str,
    url: str,
    *,
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 20,
) -> dict[str, Any]:
    """Call a DingTalk endpoint without exposing response bodies or tokens."""
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    request_headers = {"Accept": "application/json"}
    if body is not None:
        request_headers["Content-Type"] = "application/json"
    request_headers.update(headers or {})
    request = urllib.request.Request(url, data=payload, method=method, headers=request_headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        # Return only a bounded provider code for diagnosis; never expose the
        # response body, which could contain request metadata or credentials.
        provider_code = ""
        try:
            error_payload = json.loads(exc.read().decode("utf-8"))
            candidate = (
                error_payload.get("code") or error_payload.get("errcode")
                if isinstance(error_payload, dict)
                else None
            )
            if isinstance(candidate, (str, int)) and re.fullmatch(r"[A-Za-z0-9._-]{1,200}", str(candidate)):
                provider_code = str(candidate)
        except (UnicodeDecodeError, json.JSONDecodeError, OSError):
            pass
        detail = f"DingTalk authentication unavailable (HTTP {exc.code})."
        if provider_code:
            detail = f"DingTalk authentication unavailable (HTTP {exc.code}, code {provider_code})."
        raise DashboardAuthError("DINGTALK_SSO_UPSTREAM", detail) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise DashboardAuthError("DINGTALK_SSO_UPSTREAM", "DingTalk authentication is unavailable.") from exc
    try:
        result = json.loads(raw) if raw else {}
    except json.JSONDecodeError as exc:
        raise DashboardAuthError("DINGTALK_SSO_INVALID_RESPONSE", "DingTalk authentication returned invalid data.") from exc
    if not isinstance(result, dict):
        raise DashboardAuthError("DINGTALK_SSO_INVALID_RESPONSE", "DingTalk authentication returned invalid data.")
    return result


class DingTalkSSOClient:
    """Exchange a DingTalk H5 auth code for the current person's identity."""

    def __init__(
        self,
        app_key: str,
        app_secret: str,
        corp_id: str,
        *,
        api_base: str | None = None,
        legacy_api_base: str | None = None,
        timeout: int = 20,
        request_json: Callable[..., dict[str, Any]] | None = None,
    ):
        self.app_key = str(app_key or "").strip()
        self.app_secret = str(app_secret or "").strip()
        self.corp_id = str(corp_id or "").strip()
        self.api_base = (api_base or config.DINGTALK_SSO_API_BASE).rstrip("/")
        self.legacy_api_base = (legacy_api_base or config.DINGTALK_SSO_LEGACY_API_BASE).rstrip("/")
        self.timeout = timeout
        self.request_json = request_json or _request_json

    def _fetch_app_access_token(self) -> str:
        """Get an app-scoped token for the unionId-to-userId mapping API."""
        token_result = self.request_json(
            "POST",
            f"{self.api_base}/oauth2/accessToken",
            body={
                "appKey": self.app_key,
                "appSecret": self.app_secret,
            },
            timeout=self.timeout,
        )
        access_token = str(token_result.get("accessToken") or "").strip()
        if not access_token:
            raise DashboardAuthError(
                "DINGTALK_SSO_APP_TOKEN_FAILED",
                "DingTalk did not issue an application token for identity mapping.",
            )
        return access_token

    def _resolve_enterprise_user_id(self, union_id: str) -> str:
        """Convert the SSO unionId into the enterprise userId stored by YiDa."""
        app_access_token = self._fetch_app_access_token()
        mapping_url = (
            f"{self.legacy_api_base}/topapi/user/getbyunionid?"
            f"{urlencode({'access_token': app_access_token})}"
        )
        mapping_result = self.request_json(
            "POST",
            mapping_url,
            body={"unionid": union_id},
            timeout=self.timeout,
        )
        result = mapping_result.get("result") or {}
        if not isinstance(result, dict):
            result = {}
        user_id = str(result.get("userid") or result.get("userId") or "").strip()
        if not user_id:
            raise DashboardAuthError(
                "DINGTALK_SSO_USER_FAILED",
                "DingTalk did not return an enterprise user ID.",
            )
        return user_id

    def exchange_auth_code(self, auth_code: str) -> DashboardPrincipal:
        code = str(auth_code or "").strip()
        if not code or len(code) > 512:
            raise DashboardAuthError("INVALID_AUTH_CODE", "The DingTalk auth code is invalid.")
        if not self.app_key or not self.app_secret or not self.corp_id:
            raise DashboardAuthError("DINGTALK_SSO_NOT_CONFIGURED", "DingTalk SSO is not configured.")
        token_result = self.request_json(
            "POST",
            f"{self.api_base}/oauth2/userAccessToken",
            body={
                "clientId": self.app_key,
                "clientSecret": self.app_secret,
                "code": code,
                "grantType": "authorization_code",
            },
            timeout=self.timeout,
        )
        access_token = str(token_result.get("accessToken") or "").strip()
        if not access_token:
            raise DashboardAuthError("DINGTALK_SSO_TOKEN_FAILED", "DingTalk did not issue a user token.")
        user_info = self.request_json(
            "GET",
            f"{self.api_base}/contact/users/me",
            headers={"x-acs-dingtalk-access-token": access_token},
            timeout=self.timeout,
        )
        raw_identifiers = _unique_text([
            user_info.get("userId"),
            user_info.get("userid"),
            user_info.get("unionId"),
            user_info.get("openId"),
        ])
        union_id = str(user_info.get("unionId") or "").strip()
        enterprise_user_id = self._resolve_enterprise_user_id(union_id) if union_id else ""
        identifiers = _unique_text([enterprise_user_id, *raw_identifiers])
        if not identifiers:
            raise DashboardAuthError("DINGTALK_SSO_USER_FAILED", "DingTalk user identity is unavailable.")
        return DashboardPrincipal(
            user_id=identifiers[0],
            display_name=str(user_info.get("nick") or user_info.get("name") or "").strip(),
            identifiers=identifiers,
        )


def encode_session(
    principal: DashboardPrincipal,
    *,
    secret: str,
    now: int | None = None,
    max_age: int = DEFAULT_SESSION_MAX_AGE,
) -> str:
    """Create a compact HMAC-signed session cookie value."""
    signing_secret = str(secret or "").encode("utf-8")
    if not signing_secret:
        raise DashboardAuthError("DASHBOARD_SESSION_NOT_CONFIGURED", "Dashboard session signing is not configured.")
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
) -> DashboardPrincipal | None:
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
        return DashboardPrincipal(user_id, display_name, identifiers)
    except (KeyError, TypeError, ValueError, UnicodeError, binascii.Error, json.JSONDecodeError):
        return None


class DashboardPermissionChecker:
    """Short-lived cache of people with ``radioField_mt6s9n3x == dashboard``."""

    def __init__(self, client_factory: Callable[[], Any] | None = None, cache_ttl: int = 60):
        self.client_factory = client_factory
        self.cache_ttl = max(0, int(cache_ttl))
        self._allowed_ids: frozenset[str] = frozenset()
        self._expires_at = 0.0

    def _load(self) -> frozenset[str]:
        try:
            from etl import build_client

            client = self.client_factory() if self.client_factory else build_client()
            allowed_ids = frozenset(resolve_dashboard_user_ids(client=client))
            LOGGER.info(
                "dashboard_permission_loaded allowed_count=%d allowed_fingerprints=%s",
                len(allowed_ids),
                ",".join(sorted(_identity_fingerprint(value) for value in allowed_ids)) or "-",
            )
            return allowed_ids
        except DashboardAuthError:
            raise
        except Exception as exc:
            raise DashboardAuthError(
                "DASHBOARD_PERMISSION_UNAVAILABLE",
                "Dashboard permission data is unavailable.",
            ) from exc

    def has_permission(self, principal: DashboardPrincipal) -> bool:
        now = time.monotonic()
        if now >= self._expires_at:
            self._allowed_ids = self._load()
            self._expires_at = now + self.cache_ttl
        matched = bool(set(principal.identifiers) & self._allowed_ids)
        if not matched:
            LOGGER.warning(
                "dashboard_permission_denied principal_fingerprints=%s allowed_fingerprints=%s",
                ",".join(sorted(_identity_fingerprint(value) for value in principal.identifiers)) or "-",
                ",".join(sorted(_identity_fingerprint(value) for value in self._allowed_ids)) or "-",
            )
        return matched


def dashboard_auth_enabled() -> bool:
    return bool(config.DASHBOARD_AUTH_ENABLED)


def session_from_request(request: Any) -> DashboardPrincipal | None:
    return decode_session(
        request.cookies.get(SESSION_COOKIE_NAME),
        secret=config.DASHBOARD_SESSION_SECRET,
    )


def set_session_cookie(response: Any, principal: DashboardPrincipal) -> None:
    token = encode_session(
        principal,
        secret=config.DASHBOARD_SESSION_SECRET,
        max_age=config.DASHBOARD_SESSION_MAX_AGE_SECONDS,
    )
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=config.DASHBOARD_SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=config.DASHBOARD_SESSION_SECURE,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Any) -> None:
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")


def create_sso_state() -> str:
    """Create an unpredictable short-lived OAuth state value."""
    return secrets.token_urlsafe(32)


def build_authorization_url(state: str) -> str:
    """Build the fixed DingTalk OAuth authorization URL without open redirects."""
    if not config.DINGTALK_SSO_APP_KEY or not config.DINGTALK_CORP_ID or not config.DINGTALK_SSO_REDIRECT_URI:
        raise DashboardAuthError("DINGTALK_SSO_NOT_CONFIGURED", "DingTalk SSO is not configured.")
    query = urlencode({
        "redirect_uri": config.DINGTALK_SSO_REDIRECT_URI,
        "response_type": "code",
        "client_id": config.DINGTALK_SSO_APP_KEY,
        # When corpId is supplied, DingTalk requires the organization scope
        # as well as openid; otherwise authorization fails before callback.
        # Contact.User.Read is required by /contact/users/me to resolve the
        # DingTalk user identity used by the dashboard permission check.
        "scope": "openid corpid Contact.User.Read",
        "state": state,
        "prompt": "consent",
        "corpId": config.DINGTALK_CORP_ID,
    })
    return f"{config.DINGTALK_SSO_AUTHORIZE_URL}?{query}"


def set_sso_state_cookie(response: Any, state: str) -> None:
    """Bind a browser-started OAuth request to the callback browser."""
    response.set_cookie(
        SSO_STATE_COOKIE_NAME,
        state,
        max_age=SSO_STATE_MAX_AGE,
        httponly=True,
        secure=config.DASHBOARD_SESSION_SECURE,
        samesite="lax",
        path="/",
    )


def clear_sso_state_cookie(response: Any) -> None:
    response.delete_cookie(SSO_STATE_COOKIE_NAME, path="/")
