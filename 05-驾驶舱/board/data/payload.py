# -*- coding: utf-8 -*-
"""组装看板数据：MySQL → 按可见范围过滤 → V6 的 window.__DATA__ 形状。"""
from __future__ import annotations

from typing import Any

from data.datasets import DATASET_NAMES, META_DATASET
from data.visibility import filter_dataset_pairs, restrict_org_wide
from db import engine


# V6 只对这四张表做行编辑（EDITS 的四个分组）。
EDITABLE_DATASETS = ("projects", "goals", "issues", "risks")


def build_board_payload(scope: str, department: str | None, person: str | None) -> dict[str, Any]:
    """返回看板启动所需的三件套：数据、下标↔主键映射、编辑覆盖层。"""
    grouped = engine.fetch_dataset_rows_with_keys()
    pairs = {name: grouped.get(name, []) for name in DATASET_NAMES}
    visible = filter_dataset_pairs(pairs, scope, department, person)

    data: dict[str, Any] = {name: [row for _key, row in visible.get(name, [])] for name in DATASET_NAMES}
    meta_pairs = grouped.get(META_DATASET) or []
    data["meta"] = meta_pairs[0][1] if meta_pairs else {}

    # depts / people / achieve / meta 上没有项目号，按可见项目裁剪够不着它们。
    # 不收口就等于把全所名册、各科室编制、全所预算盘子发给只该看本科室的人。
    restrict_org_wide(data, scope, department)

    row_keys = {name: [key for key, _row in visible.get(name, [])] for name in EDITABLE_DATASETS}

    # 编辑覆盖层只下发可见行的部分，避免泄漏不可见项目被改成了什么。
    stored_edits = engine.fetch_row_edits()
    edits: dict[str, dict[str, Any]] = {}
    for name in EDITABLE_DATASETS:
        visible_keys = set(row_keys.get(name, []))
        edits[name] = {
            key: patch
            for key, patch in (stored_edits.get(name) or {}).items()
            if key in visible_keys
        }
    return {"data": data, "rowKeys": row_keys, "edits": edits}


def build_board_data(scope: str, department: str | None, person: str | None) -> dict[str, Any]:
    """只要数据部分，与 V6 内置结构完全一致。

    这是**基线**，不含编辑覆盖层——看板页面要的就是它，因为覆盖层由 bridge 预载进
    localStorage，再由看板自己的 applyEdits() 合并（「撤销本条修改」靠的就是两者分开）。
    """
    return build_board_payload(scope, department, person)["data"]


def build_merged_board_data(scope: str, department: str | None, person: str | None) -> dict[str, Any]:
    """基线 + 编辑覆盖层合并后的数据，和看板屏幕上、导出 CSV 里看到的是同一份。

    给 ``GET /api/datasets`` 这类「我要一份当前数据」的调用方用。它们不会执行看板的
    applyEdits()，只给基线等于把人家的编辑全丢了——页面上改完的值在接口里查不到。
    """
    payload = build_board_payload(scope, department, person)
    data = payload["data"]
    for name in EDITABLE_DATASETS:
        patches = payload["edits"].get(name) or {}
        if not patches:
            continue
        keys = payload["rowKeys"].get(name) or []
        for index, row in enumerate(data.get(name) or []):
            patch = patches.get(keys[index]) if index < len(keys) else None
            if patch:
                row.update(patch)
    return data
