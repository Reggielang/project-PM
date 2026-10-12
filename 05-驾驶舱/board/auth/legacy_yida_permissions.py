# -*- coding: utf-8 -*-
"""只供一次性迁移读取旧宜搭权限；驾驶舱运行时不调用此模块。"""
from __future__ import annotations

import logging
import re
from typing import Any

import config
from auth.permissions import BoardGrant, ROLE_PRIORITY, ROLE_TO_BOARD_ROLE
from yida.client import YidaClient


PERMISSION_FORM_UUID = "FORM-42361F205E6C4C0690367A1D374FE47CXA6L"
USER_FIELD_ID = "employeeField_mt6o071d"
USER_ID_FIELD_ID = USER_FIELD_ID + "_id"
PERMISSION_FIELD_ID = "checkboxField_mu296clj"
ROLE_FIELD_ID = "radioField_mu296clk"
NAME_WITH_ID_RE = re.compile(r"^(?P<name>.*?)\((?P<user_id>[^()]+)\)$")
LOGGER = logging.getLogger(__name__)


def _text(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("value") or value.get("label")
    return str(value or "").strip()


def _text_list(value: Any) -> list[str]:
    if value in (None, ""):
        return []
    items = value if isinstance(value, list) else [value]
    output = []
    for item in items:
        item_text = _text(item)
        if item_text and item_text not in output:
            output.append(item_text)
    return output


def _names_by_user_id(display_values: list[str], user_ids: list[str]) -> dict[str, str]:
    mapping = {}
    unparsed = []
    for value in display_values:
        matched = NAME_WITH_ID_RE.match(value)
        if matched:
            mapping[matched.group("user_id").strip()] = matched.group("name").strip()
        else:
            unparsed.append(value)
    if unparsed:
        for user_id, name in zip([uid for uid in user_ids if uid not in mapping], unparsed):
            mapping[user_id] = name
    return mapping


def load_grants_from_instances(instances: list[dict]) -> dict[str, BoardGrant]:
    """保持旧服务的多行并集、姓名和角色优先级规则。"""
    merged = {}
    for instance in instances:
        data = instance.get("data") or {}
        role = _text(data.get(ROLE_FIELD_ID))
        if role not in ROLE_TO_BOARD_ROLE:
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
    grants = {}
    for user_id, item in merged.items():
        role = min(item["roles"], key=ROLE_PRIORITY.index)
        grants[user_id] = BoardGrant(
            user_id=user_id,
            display_name=item["name"],
            role=role,
            board_role=ROLE_TO_BOARD_ROLE[role],
            permissions=item["permissions"],
        )
    return grants


def build_client() -> YidaClient:
    return YidaClient(
        config.APP_KEY, config.APP_SECRET, config.APP_TYPE,
        config.SYSTEM_TOKEN, config.USER_ID, token_file=config.TOKEN_FILE,
    )


def load_grants(client: Any | None = None) -> dict[str, BoardGrant]:
    source = client or build_client()
    return load_grants_from_instances(source.fetch_all(PERMISSION_FORM_UUID))
