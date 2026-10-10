"""周提醒读取 Web 服务保存的花名册，并生成内部任务凭证。"""
from __future__ import annotations

import hashlib
import hmac
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import config
from dingtalk.roster import Roster, RosterError


def internal_token(secret: str) -> str:
    """从已有会话密钥派生内部任务接口凭证。"""
    if not secret:
        raise RosterError("BOARD_SESSION_SECRET 未配置，不能访问内部任务接口。")
    return hmac.new(secret.encode("utf-8"), b"pm-board-roster-v1", hashlib.sha256).hexdigest()


def fetch() -> Roster:
    request = Request(
        config.BOARD_INTERNAL_URL.rstrip("/") + "/internal/roster",
        headers={"X-Board-Internal-Token": internal_token(config.BOARD_SESSION_SECRET)},
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.load(response)
    except HTTPError as exc:
        raise RosterError(f"花名册接口返回 HTTP {exc.code}。") from exc
    except (URLError, OSError, ValueError) as exc:
        raise RosterError(f"花名册接口请求失败：{type(exc).__name__}。") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("people"), dict) or not payload["people"]:
        raise RosterError("花名册接口返回的数据无效。")
    try:
        built_at = float(payload["builtAt"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RosterError("花名册接口缺少有效的构建时间。") from exc
    return Roster(payload["people"], built_at)
