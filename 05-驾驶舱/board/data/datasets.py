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


# 每张可编辑底单允许写入的字段。取自 V6 的编辑表单实际会写的键：
# projects 是 PROJ_FIELDS 22 项加上 saveProject() 重算的 team/teamN/totR/yrBelong；
# risks 是 RISK_FIELDS 8 项；issues 取「编辑」与「新增」两条路径的并集。
#
# 不在表里的字段一律拒收。要紧的是 projects/goals 的**主键字段不可写**：
# row_key 由 code（goals 还有 srcGoal）算出，放任改 code 会让覆盖层和底单行对不上，
# 编辑下次加载就凭空消失。issues/risks 的 code 是「这条问题挂在哪个项目」的引用字段，
# 表单里本来就能改，所以允许——但要另外校验改成的项目在不在可写范围内。
EDITABLE_FIELDS: dict[str, frozenset[str]] = {
    "projects": frozenset({
        "name", "big", "sub", "dept", "owner", "stage", "mkt", "spec", "batch", "shop",
        "start", "dur", "totB", "totS", "yrB", "yrS", "pw", "cat", "src",
        "tech", "qa", "pharm",
        "team", "teamN", "totR", "yrBelong",
    }),
    "goals": frozenset({"planLast", "fin", "status", "ontime"}),
    "issues": frozenset({
        "cat", "prio", "code", "desc", "respDept", "resp",
        "raiseYm", "targetYm", "prog", "status", "detail",
    }),
    "risks": frozenset({"type", "code", "owner", "level", "prob", "impact", "status", "desc"}),
    # 下面四张是网格编辑（底单详情页）才开的，字段取 IMPMAP 里那张表的导入列。
    # tasks 的 code 是「这条计划属于哪个项目」的引用，可改，同样要校验挂靠范围。
    "tasks": frozenset({
        "code", "ms", "work", "owner", "plan", "latest", "fin", "ontime", "status", "reason",
    }),
    # monthly 的 code + ym 是主键，不在这里——改了这两个等于换一行，要新增就建新行。
    # amt 是「本月投入」，改它必须跟着重算项目支出，见 routes_state.save_edits。
    "monthly": frozenset({"amt"}),
    "people": frozenset({"no", "name", "dept", "pos"}),
    # depts 的 dept 是主键，同上。
    "depts": frozenset({"director", "n"}),
}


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
    # 一个项目一个月一行；按行序号生成主键的话，导入顺序一变，同一行就换了身份。
    Dataset("monthly", ("code", "ym"), True),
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
