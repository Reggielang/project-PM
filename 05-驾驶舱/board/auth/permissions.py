# -*- coding: utf-8 -*-
"""驾驶舱权限：读宜搭「FZ-权限配置表维护」并解析为角色 + 权限位。

该表是本系统唯一的权限来源。一行 = 一个角色 + 一组权限位 + 一批被授权人，
同一个人可能出现在多行，此时权限位取并集、角色取优先级最高的一个。
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Callable

import config
from yida.client import YidaClient


PERMISSION_FORM_UUID = "FORM-42361F205E6C4C0690367A1D374FE47CXA6L"
USER_FIELD_ID = "employeeField_mt6o071d"
USER_ID_FIELD_ID = USER_FIELD_ID + "_id"
PERMISSION_FIELD_ID = "checkboxField_mu296clj"
ROLE_FIELD_ID = "radioField_mu296clk"

# 权限位：必须与宜搭 CheckboxField 的选项值逐字一致，改一个字即静默失效。
# （斜杠两边有没有空格都算「一个字」——「编辑/导出」和「编辑 / 导出」不是同一个值。）
PERM_VIEW_ALL = "查看全部项目"
PERM_VIEW_DEPT = "查看本科室项目"
PERM_VIEW_OWN = "查看本人项目"
# 原来分成「填报任务 / 问题」和「导入 / 导出底单」两位。实测 44 人里 41 人两位都有、
# 另外 3 人两位都无，从来没有人只拿其中一位——两位事实上是绑定的，合成一位。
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
    "项目负责人": "项目负责人",
}

# 一人出现在多行时的取舍顺序，靠前者胜出。
ROLE_PRIORITY = ("Admin", "董事长", "所长", "PMO", "科室主任", "项目负责人")

# 能看系统日志的角色。存的是**看板角色名**（ROLE_TO_BOARD_ROLE 的值），不是宜搭原值：
# 宜搭里叫 PMO，看板里叫「项目管理员(PMO)」，这里必须用后者。
# 日志里有全所每个人的登录时间、IP 和改过什么，不是业务数据，只给管理员和 PMO。
LOG_VIEWER_ROLES = frozenset({"Admin", "项目管理员(PMO)"})

# 能删项目的角色。删项目是级联软删——连带这个项目的进度计划、年度目标、关键节点、
# 问题、风险和 14 张关键指标台账一起消失，是本系统影响面最大的单个动作。
# 它不跟「编辑/导出」这个权限位走：那一位现在 41 个人都有，其中 28 个是项目负责人，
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

NAME_WITH_ID_RE = re.compile(r"^(?P<name>.*?)\((?P<user_id>[^()]+)\)$")
LOGGER = logging.getLogger(__name__)


class PermissionSourceError(RuntimeError):
    """权限表暂时读不到；调用方必须拒绝放行而不是降级为无权限。"""


@dataclass(frozen=True)
class BoardGrant:
    """一个人在驾驶舱里的最终授权。"""

    user_id: str
    display_name: str
    role: str                      # 宜搭里的角色原值
    board_role: str                # V6 看板使用的角色名
    permissions: frozenset[str]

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
        if self.can_view_all:
            return SCOPE_ALL
        if self.can_view_dept:
            return SCOPE_DEPT
        if self.can_view_own:
            return SCOPE_OWN
        return SCOPE_NONE


def _text(value: Any) -> str:
    """宜搭标量归一：RadioField 可能返回 str 或 {"value": ...}。"""
    if isinstance(value, dict):
        value = value.get("value") or value.get("label")
    return str(value or "").strip()


def _text_list(value: Any) -> list[str]:
    """CheckboxField / EmployeeField 归一为字符串列表。"""
    if value in (None, ""):
        return []
    items = value if isinstance(value, list) else [value]
    output: list[str] = []
    for item in items:
        text = _text(item)
        if text and text not in output:
            output.append(text)
    return output


def _names_by_user_id(display_values: list[str], user_ids: list[str]) -> dict[str, str]:
    """把 EmployeeField 的「姓名(userId)」展示值解析为 {userId: 姓名}。

    以括号内的 ID 为准；个别值没有括号时按位置回退，避免整行丢姓名。
    """
    mapping: dict[str, str] = {}
    unparsed: list[str] = []
    for value in display_values:
        matched = NAME_WITH_ID_RE.match(value)
        if matched:
            mapping[matched.group("user_id").strip()] = matched.group("name").strip()
        else:
            unparsed.append(value)
    if unparsed:
        for user_id, name in zip(
            [uid for uid in user_ids if uid not in mapping], unparsed
        ):
            mapping[user_id] = name
    return mapping


def load_grants(client: Any | None = None) -> dict[str, BoardGrant]:
    """读权限表，返回 {钉钉 userId: BoardGrant}。"""
    source = client or build_client()
    merged: dict[str, dict[str, Any]] = {}
    for instance in source.fetch_all(PERMISSION_FORM_UUID):
        data = instance.get("data") or {}
        role = _text(data.get(ROLE_FIELD_ID))
        if role not in ROLE_TO_BOARD_ROLE:
            # 宜搭里新增了角色但代码未登记；跳过并留痕，不静默当成有权限。
            LOGGER.warning("board_permission_unknown_role role=%r", role[:32])
            continue
        permissions = frozenset(_text_list(data.get(PERMISSION_FIELD_ID)))
        user_ids = _text_list(data.get(USER_ID_FIELD_ID))
        names = _names_by_user_id(_text_list(data.get(USER_FIELD_ID)), user_ids)
        for user_id in user_ids:
            current = merged.setdefault(
                user_id,
                {"name": names.get(user_id, ""), "roles": [], "permissions": frozenset()},
            )
            current["roles"].append(role)
            current["permissions"] |= permissions
            if not current["name"]:
                current["name"] = names.get(user_id, "")
    grants: dict[str, BoardGrant] = {}
    for user_id, item in merged.items():
        role = min(item["roles"], key=_role_rank)
        grants[user_id] = BoardGrant(
            user_id=user_id,
            display_name=item["name"],
            role=role,
            board_role=ROLE_TO_BOARD_ROLE[role],
            permissions=item["permissions"],
        )
    return grants


def _role_rank(role: str) -> int:
    return ROLE_PRIORITY.index(role) if role in ROLE_PRIORITY else len(ROLE_PRIORITY)


def build_client() -> YidaClient:
    return YidaClient(
        config.APP_KEY,
        config.APP_SECRET,
        config.APP_TYPE,
        config.SYSTEM_TOKEN,
        config.USER_ID,
        token_file=config.TOKEN_FILE,
    )


class PermissionDirectory:
    """权限表的短期缓存；宜搭改完权限最迟 TTL 后生效。"""

    def __init__(
        self,
        client_factory: Callable[[], Any] | None = None,
        cache_ttl: int | None = None,
    ):
        self.client_factory = client_factory
        self.cache_ttl = (
            config.BOARD_PERMISSION_CACHE_SECONDS if cache_ttl is None else max(0, int(cache_ttl))
        )
        self._grants: dict[str, BoardGrant] = {}
        self._expires_at = 0.0

    def _load(self) -> dict[str, BoardGrant]:
        try:
            client = self.client_factory() if self.client_factory else build_client()
            grants = load_grants(client)
        except Exception as exc:
            raise PermissionSourceError("权限数据暂时不可用。") from exc
        LOGGER.info("board_permission_loaded granted_count=%d", len(grants))
        return grants

    def all_grants(self) -> dict[str, BoardGrant]:
        now = time.monotonic()
        if now >= self._expires_at:
            self._grants = self._load()
            self._expires_at = now + self.cache_ttl
        return self._grants

    def grant_for(self, identifiers: tuple[str, ...] | list[str]) -> BoardGrant | None:
        """按登录人的多个身份标识查授权；命中任一即可。"""
        grants = self.all_grants()
        for identifier in identifiers:
            grant = grants.get(str(identifier or "").strip())
            if grant is not None:
                return grant
        return None
