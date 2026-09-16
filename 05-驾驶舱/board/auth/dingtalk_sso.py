# -*- coding: utf-8 -*-
"""钉钉登录：authCode → 企业 userId。

关键点：``/contact/users/me`` 只返回 unionId / openId，与宜搭 EmployeeField
里存的企业 userId 不是同一命名空间，必须再用应用级 token 调
``topapi/user/getbyunionid`` 映射一次，否则权限永远匹配不上。
"""
from __future__ import annotations

import json
import re
import secrets
import urllib.error
import urllib.request
from typing import Any, Callable
from urllib.parse import urlencode

import config
from auth.session import Principal
from errors import AuthError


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
        detail = f"钉钉登录服务不可用（HTTP {exc.code}）。"
        if provider_code:
            detail = f"钉钉登录服务不可用（HTTP {exc.code}，code {provider_code}）。"
        raise AuthError("DINGTALK_SSO_UPSTREAM", detail) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AuthError("DINGTALK_SSO_UPSTREAM", "钉钉登录服务不可用。") from exc
    try:
        result = json.loads(raw) if raw else {}
    except json.JSONDecodeError as exc:
        raise AuthError("DINGTALK_SSO_INVALID_RESPONSE", "钉钉登录返回了无法解析的数据。") from exc
    if not isinstance(result, dict):
        raise AuthError("DINGTALK_SSO_INVALID_RESPONSE", "钉钉登录返回了无法解析的数据。")
    return result


def _unique_text(values: list[Any]) -> tuple[str, ...]:
    output: list[str] = []
    for value in values:
        value = str(value or "").strip()
        if value and value not in output:
            output.append(value)
    return tuple(output)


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
            body={"appKey": self.app_key, "appSecret": self.app_secret},
            timeout=self.timeout,
        )
        access_token = str(token_result.get("accessToken") or "").strip()
        if not access_token:
            raise AuthError("DINGTALK_SSO_APP_TOKEN_FAILED", "钉钉未签发应用令牌，无法解析身份。")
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
            raise AuthError("DINGTALK_SSO_USER_FAILED", "钉钉未返回企业 userId。")
        return user_id

    def exchange_auth_code(self, auth_code: str) -> Principal:
        code = str(auth_code or "").strip()
        if not code or len(code) > 512:
            raise AuthError("INVALID_AUTH_CODE", "钉钉授权码无效。")
        if not self.app_key or not self.app_secret or not self.corp_id:
            raise AuthError("DINGTALK_SSO_NOT_CONFIGURED", "钉钉登录未配置。")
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
            raise AuthError("DINGTALK_SSO_TOKEN_FAILED", "钉钉未签发用户令牌。")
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
            raise AuthError("DINGTALK_SSO_USER_FAILED", "无法获取钉钉身份。")
        return Principal(
            user_id=identifiers[0],
            display_name=str(user_info.get("nick") or user_info.get("name") or "").strip(),
            identifiers=identifiers,
        )


def create_sso_state() -> str:
    """Create an unpredictable short-lived OAuth state value."""
    return secrets.token_urlsafe(32)


def build_authorization_url(state: str) -> str:
    """Build the fixed DingTalk OAuth authorization URL without open redirects."""
    if not config.DINGTALK_SSO_APP_KEY or not config.DINGTALK_CORP_ID or not config.DINGTALK_SSO_REDIRECT_URI:
        raise AuthError("DINGTALK_SSO_NOT_CONFIGURED", "钉钉登录未配置。")
    query = urlencode({
        "redirect_uri": config.DINGTALK_SSO_REDIRECT_URI,
        "response_type": "code",
        "client_id": config.DINGTALK_SSO_APP_KEY,
        # corpId 存在时钉钉要求同时申请组织范围；Contact.User.Read 是
        # /contact/users/me 解析身份所必需的。
        "scope": "openid corpid Contact.User.Read",
        "state": state,
        "prompt": "consent",
        "corpId": config.DINGTALK_CORP_ID,
    })
    return f"{config.DINGTALK_SSO_AUTHORIZE_URL}?{query}"
