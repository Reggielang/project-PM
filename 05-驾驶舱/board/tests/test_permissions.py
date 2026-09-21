# -*- coding: utf-8 -*-
"""权限表解析：宜搭返回形态 → 角色 + 权限位。"""
from __future__ import annotations

import pytest

from auth.permissions import (
    PERM_DIRECT,
    PERM_EDIT_EXPORT,
    PERM_VIEW_ALL,
    PERM_VIEW_DEPT,
    PERM_VIEW_OWN,
    PERMISSION_FORM_UUID,
    SCOPE_ALL,
    SCOPE_DEPT,
    SCOPE_NONE,
    SCOPE_OWN,
    PermissionDirectory,
    PermissionSourceError,
    load_grants,
)


def _row(role, user_ids, permissions, names=None):
    """构造一行宜搭实例；展示值按宜搭实际返回的「姓名(userId)」写法。"""
    names = names or {user_id: f"用户{index}" for index, user_id in enumerate(user_ids)}
    return {
        "data": {
            "radioField_mu296clk": role,
            "radioField_mu296clk_id": role,
            "employeeField_mt6o071d": [f"{names[user_id]}({user_id})" for user_id in user_ids],
            "employeeField_mt6o071d_id": list(user_ids),
            "checkboxField_mu296clj": list(permissions),
            "checkboxField_mu296clj_id": list(permissions),
        }
    }


class FakeClient:
    def __init__(self, instances):
        self.instances = instances
        self.requested = []

    def fetch_all(self, form_uuid):
        self.requested.append(form_uuid)
        return self.instances


def test_reads_the_permission_form_and_splits_each_row_into_people():
    client = FakeClient([
        _row("PMO", ["u1", "u2"], [PERM_VIEW_ALL, PERM_EDIT_EXPORT], {"u1": "管静", "u2": "张飘飘"}),
    ])
    grants = load_grants(client)
    assert client.requested == [PERMISSION_FORM_UUID]
    assert set(grants) == {"u1", "u2"}
    assert grants["u1"].display_name == "管静"
    assert grants["u1"].role == "PMO"
    assert grants["u1"].board_role == "项目管理员(PMO)"
    assert grants["u1"].permissions == frozenset({PERM_VIEW_ALL, PERM_EDIT_EXPORT})


def test_admin_keeps_its_own_board_role():
    grants = load_grants(FakeClient([_row("Admin", ["u9"], [PERM_VIEW_ALL, PERM_DIRECT])]))
    assert grants["u9"].board_role == "Admin"


def test_one_person_in_two_rows_merges_permissions_and_takes_the_higher_role():
    client = FakeClient([
        _row("项目负责人", ["u1"], [PERM_VIEW_OWN, PERM_EDIT_EXPORT]),
        _row("科室主任", ["u1"], [PERM_VIEW_DEPT]),
    ])
    grant = load_grants(client)["u1"]
    assert grant.role == "科室主任"
    assert grant.permissions == frozenset({PERM_VIEW_OWN, PERM_EDIT_EXPORT, PERM_VIEW_DEPT})


def test_unknown_role_is_skipped_rather_than_granted():
    grants = load_grants(FakeClient([_row("外部顾问", ["u1"], [PERM_VIEW_ALL])]))
    assert grants == {}


@pytest.mark.parametrize(
    "permissions,expected",
    [
        ([PERM_VIEW_ALL, PERM_VIEW_DEPT, PERM_VIEW_OWN], SCOPE_ALL),
        ([PERM_VIEW_DEPT, PERM_VIEW_OWN], SCOPE_DEPT),
        ([PERM_VIEW_OWN], SCOPE_OWN),
        ([PERM_EDIT_EXPORT], SCOPE_NONE),
    ],
)
def test_scope_follows_the_widest_view_permission(permissions, expected):
    grants = load_grants(FakeClient([_row("PMO", ["u1"], permissions)]))
    assert grants["u1"].scope == expected


def test_display_name_falls_back_when_the_value_has_no_bracket():
    client = FakeClient([{
        "data": {
            "radioField_mu296clk": "所长",
            "employeeField_mt6o071d": ["李某"],
            "employeeField_mt6o071d_id": ["u7"],
            "checkboxField_mu296clj": [PERM_VIEW_ALL, PERM_DIRECT],
        }
    }])
    assert load_grants(client)["u7"].display_name == "李某"


def test_radio_field_dict_form_is_normalized():
    client = FakeClient([{
        "data": {
            "radioField_mu296clk": {"value": "董事长"},
            "employeeField_mt6o071d": ["董事长本人(u5)"],
            "employeeField_mt6o071d_id": ["u5"],
            "checkboxField_mu296clj": [PERM_VIEW_ALL],
        }
    }])
    assert load_grants(client)["u5"].board_role == "董事长"


def test_directory_caches_within_ttl_and_matches_any_identifier():
    client = FakeClient([_row("PMO", ["enterprise-id"], [PERM_VIEW_ALL])])
    directory = PermissionDirectory(client_factory=lambda: client, cache_ttl=600)
    assert directory.grant_for(("union-id", "enterprise-id")).role == "PMO"
    assert directory.grant_for(("enterprise-id",)) is not None
    assert len(client.requested) == 1  # 第二次命中缓存，没有再打宜搭


def test_directory_reports_source_failure_instead_of_denying_access():
    def explode():
        raise RuntimeError("yida down")

    directory = PermissionDirectory(client_factory=explode, cache_ttl=0)
    with pytest.raises(PermissionSourceError):
        directory.all_grants()


def test_unlisted_person_has_no_grant():
    client = FakeClient([_row("PMO", ["u1"], [PERM_VIEW_ALL])])
    directory = PermissionDirectory(client_factory=lambda: client, cache_ttl=600)
    assert directory.grant_for(("someone-else",)) is None
