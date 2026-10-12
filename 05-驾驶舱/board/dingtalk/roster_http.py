"""定时提醒通过 PM 内部接口读取已保存的花名册。"""
from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import config
from dingtalk.roster import Roster, RosterError


def fetch() -> Roster:
    if not config.PM_API_KEY:
        raise RosterError("PM_API_KEY 未配置，不能访问内部花名册接口。")
    request = Request(
        config.BOARD_INTERNAL_URL.rstrip("/") + "/internal/roster",
        headers={"X-API-Key": config.PM_API_KEY},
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
