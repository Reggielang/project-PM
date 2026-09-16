# -*- coding: utf-8 -*-
"""V6 看板的 12 张底单定义。

``row_key`` 与 V6 的编辑覆盖层 key 保持一致：projects 用 ``code``、goals 用
``code|srcGoal``、其余按行序号。``scoped`` 表示该表随项目可见范围过滤，语义
照搬 V6 的 ``fCode()``：行上没有 code 的一律保留。
"""
from __future__ import annotations

from dataclasses import dataclass


META_DATASET = "meta"
META_ROW_KEY = "meta"


@dataclass(frozen=True)
class Dataset:
    name: str
    key_fields: tuple[str, ...]   # 空元组表示按行序号生成 row_key
    scoped: bool                  # 是否随项目可见范围过滤


DATASETS: tuple[Dataset, ...] = (
    Dataset("projects", ("code",), True),
    Dataset("tasks", (), True),
    Dataset("goals", ("code", "srcGoal"), True),
    Dataset("achieve", (), False),
    Dataset("cost", (), True),
    Dataset("depts", ("dept",), False),
    Dataset("people", (), False),
    Dataset("issues", (), True),
    Dataset("risks", (), True),
    Dataset("nodes", (), True),
    Dataset("directives", (), False),
    Dataset("monthly", (), True),
)

DATASETS_BY_NAME = {item.name: item for item in DATASETS}
DATASET_NAMES = tuple(item.name for item in DATASETS)
SCOPED_DATASETS = frozenset(item.name for item in DATASETS if item.scoped)


def row_key_for(dataset: Dataset, row: dict, index: int) -> str:
    """生成稳定的行主键；缺少主键字段时退回行序号，保持导入顺序。"""
    if not dataset.key_fields:
        return f"#{index}"
    parts = [str(row.get(field) or "").strip() for field in dataset.key_fields]
    if not any(parts):
        return f"#{index}"
    return "|".join(parts)
