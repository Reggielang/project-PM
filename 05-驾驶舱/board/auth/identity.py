# -*- coding: utf-8 -*-
"""把钉钉身份 + 宜搭授权解析成 V6 看板需要的 role / dept / person。

看板数据里的人是中文姓名（``owner: "杨琳"``），钉钉身份是 userId：
- 姓名取自权限表的 EmployeeField 展示值，与看板数据同源同写法（含「张瑜1」这类重名后缀）；
- 科室取自钉钉通讯录，由 directory 模块归一成「化学研究X室」再与看板 depts 对齐。
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from auth.permissions import SCOPE_DEPT, SCOPE_OWN, BoardGrant
from auth.session import Principal
from dingtalk.directory import resolve_person_directory


# 组织架构变化远慢于权限表，单独用一个较长的缓存，避免每次请求都打通讯录。
DIRECTORY_CACHE_SECONDS = 3600
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class BoardIdentity:
    """一次请求内使用的看板身份。"""

    user_id: str
    display_name: str
    board_role: str
    scope: str
    department: str | None
    person: str | None
    directory_status: str


class DepartmentResolver:
    """userId → 末级科室名的进程内缓存。"""

    def __init__(self, cache_ttl: int = DIRECTORY_CACHE_SECONDS, resolver=None):
        self.cache_ttl = max(0, int(cache_ttl))
        self.resolver = resolver or resolve_person_directory
        self._cache: dict[str, tuple[float, str | None, str]] = {}

    def resolve(self, user_id: str, display_name: str = "") -> tuple[str | None, str]:
        """返回 (科室名, 查询状态)；查不到时状态说明原因，不抛错。"""
        key = str(user_id or "").strip()
        if not key:
            return None, "NO_USER_ID"
        cached = self._cache.get(key)
        now = time.monotonic()
        if cached and now < cached[0]:
            return cached[1], cached[2]
        try:
            rows = self.resolver({key: display_name})
        except Exception as exc:
            # 通讯录不可用不应挡住登录；科室为空时看板会提示选择范围。
            LOGGER.warning("board_directory_lookup_failed error_type=%s", type(exc).__name__)
            return None, "LOOKUP_FAILED"
        row = rows[0] if rows else {}
        department = row.get("department_name") or None
        status = str(row.get("lookup_status") or "UNKNOWN")
        self._cache[key] = (now + self.cache_ttl, department, status)
        return department, status


def resolve_board_identity(
    principal: Principal,
    grant: BoardGrant,
    department_resolver: DepartmentResolver,
) -> BoardIdentity:
    """按授权范围决定是否需要查科室，只在必要时打通讯录。"""
    display_name = grant.display_name or principal.display_name
    scope = grant.scope
    department = None
    status = "NOT_NEEDED"
    if scope == SCOPE_DEPT:
        department, status = department_resolver.resolve(grant.user_id, display_name)
    return BoardIdentity(
        user_id=grant.user_id,
        display_name=display_name,
        board_role=grant.board_role,
        scope=scope,
        department=department,
        person=display_name if scope == SCOPE_OWN else None,
        directory_status=status,
    )
