# -*- coding: utf-8 -*-
"""驾驶舱权限：每次按企业 userId 读取成员归属与角色策略。"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable

from auth.page_access import LOG_ROLES, PAGE_ORDER, datasets_for_role, visible_pages
from db import engine


# 权限代码保留旧值，迁移前后服务端判定口径一致。
# （斜杠两边有没有空格都算「一个字」——「编辑/导出」和「编辑 / 导出」不是同一个值。）
PERM_VIEW_ALL = "查看全部项目"
PERM_VIEW_DEPT = "查看本科室项目"
PERM_VIEW_OWN = "查看本人项目"
# 原来分成「填报任务 / 问题」和「导入 / 导出底单」两位，旧程序已合成一位。
PERM_EDIT_EXPORT = "编辑/导出"
PERM_DIRECT = "下达批示"
PERM_EXPORT_MONTHLY = "导出月度报告"

ALL_PERMISSIONS = (
    PERM_VIEW_ALL,
    PERM_VIEW_DEPT,
    PERM_VIEW_OWN,
    PERM_EDIT_EXPORT,
    PERM_DIRECT,
    PERM_EXPORT_MONTHLY,
)

# 保留授权表和历史记录的 PMO 键，用户界面使用新的业务名称。
ROLE_TO_BOARD_ROLE = {
    "Admin": "Admin",
    "董事长": "董事长",
    "所长": "所长",
    "PMO": "关联业务负责人",
    "项目管理": "项目管理",
    "科室主任": "科室主任",
    "科室副主任": "科室副主任",
    "项目负责人": "项目负责人",
    "工程部": "项目负责人",
    "IT部": "项目负责人",
}

ROLE_PRIORITY = ("Admin", "董事长", "所长", "项目管理", "PMO", "科室主任", "科室副主任", "项目负责人")

# 编辑/导出不授予日志、级联删除、优先度维护权限。
LOG_VIEWER_ROLES = LOG_ROLES
PROJECT_ADMIN_ROLES = frozenset({"Admin"})
PRIORITY_ADMIN_ROLES = frozenset({"Admin"})

SCOPE_ALL = "all"
SCOPE_DEPT = "dept"
SCOPE_OWN = "own"
SCOPE_NONE = "none"

class PermissionSourceError(RuntimeError):
    """授权库暂时读不到；调用方必须拒绝放行。"""


def capacity_allowed(role, pages, permissions):
    if role == "项目管理":
        return PERM_VIEW_ALL in permissions
    if "staff" not in pages:
        return False
    if role == "项目负责人":
        return set(permissions).intersection({PERM_VIEW_ALL, PERM_VIEW_DEPT, PERM_VIEW_OWN}) == {PERM_VIEW_OWN}
    return bool({PERM_VIEW_ALL, PERM_VIEW_DEPT}.intersection(permissions))


@dataclass(frozen=True)
class BoardGrant:
    """一个人在驾驶舱里的最终授权。"""

    user_id: str
    display_name: str
    role: str                      # 迁移前的角色原值
    board_role: str                # V6 看板使用的角色名
    permissions: frozenset[str]
    allowed_pages: frozenset[str] = frozenset(PAGE_ORDER) - {"budget", "capacity"}
    issue_categories: frozenset[str] | None = None

    @property
    def effective_pages(self) -> tuple[str, ...]:
        pages = self.allowed_pages
        if "capacity" in pages and not capacity_allowed(self.role, pages, self.permissions):
            pages = pages - {"capacity"}
        return visible_pages(pages, self.board_role, self.scope, self.role)

    @property
    def allowed_datasets(self) -> frozenset[str]:
        return datasets_for_role(self.effective_pages, self.role)

    @property
    def issue_all_projects(self) -> bool:
        """IT部的问题范围跨全部项目，其它底单仍使用角色的项目范围。"""
        return self.role == "IT部" and "issues" in self.effective_pages

    def has(self, permission: str) -> bool:
        return permission in self.permissions

    @property
    def can_view_all(self) -> bool:
        return self.has(PERM_VIEW_ALL)

    @property
    def can_view_dept(self) -> bool:
        return self.has(PERM_VIEW_DEPT)

    @property
    def can_view_own(self) -> bool:
        return self.has(PERM_VIEW_OWN)

    @property
    def can_edit(self) -> bool:
        """改底单、新增行、导入导出，都看这一位。"""
        return self.has(PERM_EDIT_EXPORT)

    @property
    def can_admin_projects(self) -> bool:
        """能不能删项目。级联软删，按**角色**判，见 PROJECT_ADMIN_ROLES。"""
        return self.board_role in PROJECT_ADMIN_ROLES

    @property
    def can_edit_priority(self) -> bool:
        """能不能改项目优先度那几列。按**角色**判，见 PRIORITY_ADMIN_ROLES。

        这是本系统里第一个**按列**的权限。现有模型（``_writable``）管的是「能改哪些行」，
        列的白名单是全局一份；这一位把白名单按角色裁一刀，服务端下发给网格的
        ``editableFields`` 里就没有这几列，格子自动变灰。
        """
        return self.board_role in PRIORITY_ADMIN_ROLES

    @property
    def can_direct(self) -> bool:
        """对应 V6 的 canDirect()：下达批示。"""
        return self.has(PERM_DIRECT)

    @property
    def can_view_log(self) -> bool:
        return self.board_role in LOG_VIEWER_ROLES

    @property
    def scope(self) -> str:
        """可见范围，决定服务端下发哪些行。"""
        if self.role == "科室副主任":
            return SCOPE_DEPT if self.can_view_dept else SCOPE_NONE
        if self.can_view_all:
            return SCOPE_ALL
        if self.can_view_dept:
            return SCOPE_DEPT
        if self.can_view_own:
            return SCOPE_OWN
        return SCOPE_NONE


def _json_list(value) -> list[str]:
    parsed = json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value
    if not isinstance(parsed, list) or any(not isinstance(item, str) for item in parsed):
        raise ValueError("授权集合格式无效")
    return parsed


def grant_from_row(row: dict) -> BoardGrant:
    role = str(row["role"])
    if role not in ROLE_TO_BOARD_ROLE:
        raise ValueError("授权角色无效")
    permissions = frozenset(_json_list(row["permissions"])) & frozenset(ALL_PERMISSIONS)
    pages = frozenset(_json_list(row["allowed_pages"])) & frozenset(PAGE_ORDER)
    categories = (None if row.get("issue_categories") is None else
                  frozenset(_json_list(row["issue_categories"])))
    return BoardGrant(
        user_id=str(row["user_id"]),
        display_name=str(row["board_person_name"]),
        role=role,
        board_role=ROLE_TO_BOARD_ROLE[role],
        permissions=permissions,
        allowed_pages=pages,
        issue_categories=categories,
    )


class PermissionDirectory:
    """当前 MySQL 角色授权，不缓存；管理员保存后下一次请求立即生效。"""

    def __init__(self, conn_factory: Callable | None = None):
        self.conn_factory = conn_factory or engine.get_conn

    def grant_for(self, user_id: str) -> BoardGrant | None:
        try:
            conn = self.conn_factory()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT g.`user_id`, g.`board_person_name`, g.`role`, "
                        "p.`permissions`, p.`allowed_pages`, p.`issue_categories` "
                        "FROM `board_access_grants` g "
                        "JOIN `board_role_policies` p ON p.`role` = g.`role` "
                        "WHERE g.`user_id` = %s AND NOT EXISTS ("
                        "SELECT 1 FROM board_dataset_rows s WHERE s.dataset='center_spaces' "
                        "AND s.row_key=g.user_id AND s.deleted_at IS NULL "
                        "AND JSON_UNQUOTE(JSON_EXTRACT(s.payload,'$.board'))='false')",
                        (user_id,),
                    )
                    row = cur.fetchone()
            finally:
                conn.close()
            return grant_from_row(row) if row else None
        except Exception as exc:
            raise PermissionSourceError("权限数据暂时不可用。") from exc

    def all_grants(self) -> dict[str, BoardGrant]:
        try:
            conn = self.conn_factory()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT g.`user_id`, g.`board_person_name`, g.`role`, "
                        "p.`permissions`, p.`allowed_pages`, p.`issue_categories` "
                        "FROM `board_access_grants` g "
                        "JOIN `board_role_policies` p ON p.`role` = g.`role`"
                    )
                    rows = cur.fetchall()
            finally:
                conn.close()
            return {row["user_id"]: grant_from_row(row) for row in rows}
        except Exception as exc:
            raise PermissionSourceError("权限数据暂时不可用。") from exc
