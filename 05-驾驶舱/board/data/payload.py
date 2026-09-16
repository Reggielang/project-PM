# -*- coding: utf-8 -*-
"""组装看板数据：MySQL → 按可见范围过滤 → V6 的 window.__DATA__ 形状。"""
from __future__ import annotations

from typing import Any

from data.datasets import DATASET_NAMES, META_DATASET
from data.visibility import filter_dataset_pairs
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
    # meta 是全所汇总（年度预算、人效等），V6 不对它做可见范围过滤，页面 KPI
    # 直接依赖这些数字；此处保持同样语义，裁剪会让概览页出现空值。
    data["meta"] = meta_pairs[0][1] if meta_pairs else {}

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
    """只要数据部分，与 V6 内置结构完全一致。"""
    return build_board_payload(scope, department, person)["data"]
