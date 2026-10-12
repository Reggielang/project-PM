"""DingTalk organization lookups used by the people-load read model.

The YiDa EmployeeField contains both a display name and a paired ``*_id``
value.  This module deliberately resolves departments by that opaque user ID;
display names are never used as an identity key.
"""
from __future__ import annotations

import json
import re
from typing import Any, Mapping
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from config import DINGTALK_SSO_APP_KEY, DINGTALK_SSO_APP_SECRET


LEGACY_API_BASE = "https://oapi.dingtalk.com"
LAB_DEPARTMENT_RE = re.compile(r"(?:^|[-－—/／])((?:化学研究|药理)[^-－—/／]*室)(?:[-－—/／]|$)")
ROOM_NUMBER_RE = re.compile(r"([0-9一二三四五六七八九十]+)室")
SECTION_NUMBER_RE = re.compile(r"(?:制剂|质量|合成|纯化发酵)([0-9一二三四五六七八九十]+)科")
CN_NUMBERS = {
    "1": "一", "2": "二", "3": "三", "4": "四", "5": "五", "6": "六", "7": "七", "8": "八", "9": "九", "10": "十",
    "一": "一", "二": "二", "三": "三", "四": "四", "五": "五", "六": "六", "七": "七", "八": "八", "九": "九", "十": "十",
}


class DingTalkDirectoryError(RuntimeError):
    """A bounded lookup error that does not expose credentials or response data."""


def _department_from_path(path: str | None, fallback: str | None = None) -> str | None:
    """Extract the owning research-room name from a full DingTalk path.

    A user can be returned with leaf groups plus their ancestors.  We use the
    research-room segment (for example ``化学研究四室``), not the leaf group,
    so one person is assigned to one business科室 in the cockpit.
    """
    text = str(path or "").strip()
    match = LAB_DEPARTMENT_RE.search(text)
    if match:
        return match.group(1)
    fallback_text = str(fallback or "").strip()
    fallback_match = LAB_DEPARTMENT_RE.fullmatch(fallback_text)
    if fallback_match:
        return fallback_match.group(1)
    # When the app can read a leaf department but not its parent, DingTalk
    # names still carry the room number (for example ``1室工艺5组`` or
    # ``制剂二科``).  This is a bounded naming convention, not a name lookup.
    match = ROOM_NUMBER_RE.search(fallback_text) or SECTION_NUMBER_RE.search(fallback_text)
    if match:
        number = CN_NUMBERS.get(match.group(1), match.group(1))
        return f"化学研究{number}室"
    return None


class DingTalkDirectoryClient:
    """Small legacy OpenAPI client for user and department details.

    The DingTalk SSO application credentials work with the v2 user and
    department detail endpoints.  We keep this client separate from the robot
    sender because organization reads and message delivery have different
    failure semantics and permissions.
    """

    def __init__(self, app_key: str = DINGTALK_SSO_APP_KEY,
                 app_secret: str = DINGTALK_SSO_APP_SECRET):
        self.app_key = str(app_key or "").strip()
        self.app_secret = str(app_secret or "").strip()
        self._access_token: str | None = None
        self._departments: dict[str, dict[str, Any]] = {}

    @property
    def configured(self) -> bool:
        return bool(self.app_key and self.app_secret)

    def _token(self) -> str:
        if self._access_token:
            return self._access_token
        if not self.configured:
            raise DingTalkDirectoryError("DingTalk directory credentials are not configured.")
        query = urlencode({"appkey": self.app_key, "appsecret": self.app_secret})
        request = Request(f"{LEGACY_API_BASE}/gettoken?{query}", method="GET")
        try:
            with urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DingTalkDirectoryError("DingTalk directory token request failed.") from exc
        if not isinstance(payload, dict) or payload.get("errcode") not in (None, 0):
            raise DingTalkDirectoryError("DingTalk directory token request was rejected.")
        token = payload.get("access_token")
        if not isinstance(token, str) or not token:
            raise DingTalkDirectoryError("DingTalk directory token response is invalid.")
        self._access_token = token
        return token

    def access_token(self) -> str:
        """公开取 token。发消息要把它拼进 URL，不能只靠本类的 get/post 包装。"""
        return self._token()

    def get_json(self, path: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """GET 一个 legacy 接口。给同包的 roster 用，免得它去碰私有方法。"""
        query = dict(params or {})
        query["access_token"] = self._token()
        request = Request(f"{LEGACY_API_BASE}{path}?{urlencode(query)}", method="GET")
        try:
            with urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DingTalkDirectoryError("DingTalk directory API request failed.") from exc
        if not isinstance(payload, dict) or payload.get("errcode") not in (None, 0):
            raise DingTalkDirectoryError("DingTalk directory API request was rejected.")
        return payload

    def post_json(self, path: str, body: Mapping[str, Any]) -> dict[str, Any]:
        """``_post`` 的公开名字。同上。"""
        return self._post(path, body)

    def _post(self, path: str, body: Mapping[str, Any]) -> dict[str, Any]:
        request = Request(
            f"{LEGACY_API_BASE}{path}?{urlencode({'access_token': self._token()})}",
            data=json.dumps(dict(body), ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DingTalkDirectoryError("DingTalk directory API request failed.") from exc
        if not isinstance(payload, dict) or payload.get("errcode") not in (None, 0):
            raise DingTalkDirectoryError("DingTalk directory API request was rejected.")
        return payload

    def user_detail(self, user_id: str) -> dict[str, Any]:
        """Read one employee by ``userid`` and return only identity/dept IDs."""
        result = self._post("/topapi/v2/user/get", {"userid": user_id}).get("result")
        if not isinstance(result, dict):
            raise DingTalkDirectoryError("DingTalk user detail response is invalid.")
        return {
            "user_id": str(result.get("userid") or user_id),
            "user_name": str(result.get("name") or "").strip(),
            "department_ids": [str(value) for value in result.get("dept_id_list", []) if value is not None],
        }

    def department_detail(self, department_id: str) -> dict[str, Any]:
        """Read one department and cache it for the current refresh."""
        key = str(department_id)
        if key in self._departments:
            return self._departments[key]
        result = self._post("/topapi/v2/department/get", {"dept_id": int(key)}).get("result")
        if not isinstance(result, dict):
            raise DingTalkDirectoryError("DingTalk department detail response is invalid.")
        row = {
            "department_id": key,
            "department_name": str(result.get("name") or "").strip(),
            "parent_id": (
                str(result.get("parent_id"))
                if result.get("parent_id") not in (None, 0, "0")
                else None
            ),
        }
        self._departments[key] = row
        return row

    def department_path(self, department_id: str) -> str:
        """Build a bounded ``parent → child`` path from department IDs."""
        chain: list[str] = []
        current = str(department_id)
        seen: set[str] = set()
        while current and current not in seen and len(chain) < 20:
            seen.add(current)
            try:
                row = self.department_detail(current)
            except DingTalkDirectoryError:
                # Department scope may contain the user's leaf without its
                # ancestors.  Keep the readable leaf path and resolve its
                # room from the naming convention when possible.
                break
            name = str(row.get("department_name") or "").strip()
            if name:
                chain.append(name)
            current = str(row.get("parent_id") or "")
        return "-".join(reversed(chain))

    def resolve(self, user_ids: Mapping[str, str]) -> list[dict[str, Any]]:
        """Resolve all IDs independently so one inaccessible user never hides others."""
        rows: list[dict[str, Any]] = []
        for user_id, display_name in user_ids.items():
            user_id = str(user_id).strip()
            base = {"user_id": user_id, "user_name": str(display_name or "").strip()}
            if not user_id:
                continue
            try:
                user = self.user_detail(user_id)
                department_rows = [self.department_detail(dept_id) for dept_id in user["department_ids"]]
                paths = [self.department_path(item["department_id"]) for item in department_rows]
                room_names = [
                    _department_from_path(path, item.get("department_name"))
                    for path, item in zip(paths, department_rows)
                ]
                room_names = [name for name in room_names if name]
                rows.append({
                    **base,
                    "user_name": user.get("user_name") or base["user_name"],
                    "department_name": sorted(set(room_names))[0] if room_names else None,
                    "department_path": "、".join(paths) or None,
                    "lookup_status": "OK" if room_names else "NO_LAB_DEPARTMENT",
                })
            except DingTalkDirectoryError:
                rows.append({**base, "department_name": None, "department_path": None, "lookup_status": "LOOKUP_FAILED"})
        return rows


def resolve_person_directory(user_ids: Mapping[str, str]) -> list[dict[str, Any]]:
    """Resolve a refresh's user IDs, returning explicit statuses on failure."""
    client = DingTalkDirectoryClient()
    if not client.configured:
        return [
            {
                "user_id": str(user_id), "user_name": str(name or ""),
                "department_name": None, "department_path": None,
                "lookup_status": "NOT_CONFIGURED",
            }
            for user_id, name in user_ids.items() if str(user_id).strip()
        ]
    return client.resolve(user_ids)
