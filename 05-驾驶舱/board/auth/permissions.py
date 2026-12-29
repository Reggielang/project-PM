# -*- coding: utf-8 -*-
"""驾驶舱权限：每次按企业 userId 读取成员归属与角色策略。"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable

from auth.page_access import PAGE_ORDER, datasets_for_role, visible_pages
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

# 宜搭角色 → V6 看板角色。除 PMO 外同名；Admin 是本次新增的看板角色。
ROLE_TO_BOARD_ROLE = {
    "Admin": "Admin",
    "董事长": "董事长",
    "所长": "所长",
    "PMO": "项目管理员(PMO)",
    "科室主任": "科室主任",
    "科室副主任": "科室副主任",
    "项目负责人": "项目负责人",
    "工程部": "项目负责人",
    "IT部": "项目负责人",  # V6 原版看板按此角色计算本人项目
}

# 一人出现在多行时的取舍顺序，靠前者胜出。
ROLE_PRIORITY = ("Admin", "董事长", "所长", "PMO", "科室主任", "科室副主任", "项目负责人")

# 能看系统日志的角色。存的是**看板角色名**（ROLE_TO_BOARD_ROLE 的值），不是宜搭原值：
# 宜搭里叫 PMO，看板里叫「项目管理员(PMO)」，这里必须用后者。
# 日志里有全所每个人的登录时间、IP 和改过什么，不是业务数据，只给管理员和 PMO。
LOG_VIEWER_ROLES = frozenset({"Admin", "项目管理员(PMO)"})

# 能删项目的角色。删项目是级联软删——连带这个项目的进度计划、年度目标、关键节点、
# 问题、风险和 14 张关键指标台账一起消失，是本系统影响面最大的单个动作。
# 它不跟「编辑/导出」这个权限位走：项目负责人也可能持有该位，
# 谁手一滑都能把自己名下整条线删掉。锁到角色上，跟系统日志同一个口径。
# 存的是**看板角色名**（ROLE_TO_BOARD_ROLE 的值），宜搭里叫 PMO、看板里叫「项目管理员(PMO)」。
PROJECT_ADMIN_ROLES = frozenset({"Admin", "项目管理员(PMO)"})

# 能改项目优先度的角色。优先度是**立项管理部按季度正式发布**的排序，不是研发填报项。
# 开给所有有「编辑/导出」的人，等于任何一个项目负责人都能把自己的项目改成第 1 名；
# 而且下一次发布跑一遍导入脚本，手改的会被静默覆盖——「改了看着生效、过几天自己变回去」
# 是最难查的一类。所以锁到角色上，跟删项目、看系统日志同一个口径。
#
# 成员跟 PROJECT_ADMIN_ROLES 眼下一样，但**不复用**它：那一个管的是「能不能删项目」，
# 合成一个之后，改「谁能删项目」会顺手改掉「谁能改优先度」，两件毫不相干的事。
PRIORITY_ADMIN_ROLES = frozenset({"Admin", "项目管理员(PMO)"})

SCOPE_ALL = "all"
SCOPE_DEPT = "dept"
SCOPE_OWN = "own"
SCOPE_NONE = "none"

class PermissionSourceError(RuntimeError):
    """授权库暂时读不到；调用方必须拒绝放行。"""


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
        if "staff" not in pages or self.scope == "own" or self.role == "项目负责人":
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
        """能不能看系统日志（谁登录过、谁改了什么、从哪个 IP）。

        按**角色**判，不另开一个宜搭权限位：需求就是「只有管理员和 PMO 能看」，
        而这两个是角色不是权限；另开权限位得让管理员逐人去宜搭里勾一遍，多一道手续。
        要改成可逐人授权的话，把这里换成 ``self.has("查看系统日志")`` 并把它加进
        ALL_PERMISSIONS，前后端其余地方都不用动。
        """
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
