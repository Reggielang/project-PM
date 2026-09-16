# -*- coding: utf-8 -*-
"""服务端可见范围过滤。

前端的 ``visProjects()`` 只是二次过滤——真正的隔离必须在这里完成，否则
打开开发者工具就能拿到全量数据。过滤语义与 V6 保持一致：
- 科室：``(p.dept || '').indexOf(S.dept) >= 0`` 子串匹配；
- 本人：``p.owner === S.person || p.team.includes(S.person)``；
- 关联表：``!r.code || 可见项目包含 r.code``，行上没有 code 的一律保留。
"""
from __future__ import annotations

from typing import Any, Callable

from auth.permissions import SCOPE_ALL, SCOPE_DEPT, SCOPE_OWN
from data.datasets import SCOPED_DATASETS


Row = dict[str, Any]
Pair = tuple[str, Row]


def project_predicate(scope: str, department: str | None, person: str | None) -> Callable[[Row], bool]:
    """返回项目行的可见性判定；范围所需信息缺失时一律不可见，不放行全量。"""
    if scope == SCOPE_ALL:
        return lambda row: True
    if scope == SCOPE_DEPT:
        if not department:
            return lambda row: False
        return lambda row: department in str(row.get("dept") or "")
    if scope == SCOPE_OWN:
        if not person:
            return lambda row: False
        return lambda row: row.get("owner") == person or person in (row.get("team") or [])
    return lambda row: False


def visible_projects(
    projects: list[Row],
    scope: str,
    department: str | None,
    person: str | None,
) -> list[Row]:
    """按可见范围筛出项目行。"""
    keep = project_predicate(scope, department, person)
    return [row for row in projects if keep(row)]


def filter_datasets(
    datasets: dict[str, list[Row]],
    scope: str,
    department: str | None,
    person: str | None,
) -> dict[str, list[Row]]:
    """按可见项目裁剪全部关联底单。"""
    if scope == SCOPE_ALL:
        return {name: list(rows) for name, rows in datasets.items()}
    projects = visible_projects(datasets.get("projects", []), scope, department, person)
    visible_codes = {str(row.get("code")) for row in projects if row.get("code")}
    output: dict[str, list[Row]] = {}
    for name, rows in datasets.items():
        if name == "projects":
            output[name] = projects
        elif name in SCOPED_DATASETS:
            output[name] = [
                row for row in rows if not row.get("code") or str(row.get("code")) in visible_codes
            ]
        else:
            output[name] = list(rows)
    return output


def filter_dataset_pairs(
    pairs_by_dataset: dict[str, list[Pair]],
    scope: str,
    department: str | None,
    person: str | None,
) -> dict[str, list[Pair]]:
    """与 :func:`filter_datasets` 同样的规则，但保留每行的 row_key。

    看板用数组下标做 issues/risks 的编辑 key，而每个人看到的数组是裁剪过的，
    所以必须把「下标 → row_key」的对应关系一起下发，否则多人编辑会串行。
    """
    if scope == SCOPE_ALL:
        return {name: list(pairs) for name, pairs in pairs_by_dataset.items()}
    keep = project_predicate(scope, department, person)
    project_pairs = [pair for pair in pairs_by_dataset.get("projects", []) if keep(pair[1])]
    visible_codes = {str(row.get("code")) for _key, row in project_pairs if row.get("code")}
    output: dict[str, list[Pair]] = {}
    for name, pairs in pairs_by_dataset.items():
        if name == "projects":
            output[name] = project_pairs
        elif name in SCOPED_DATASETS:
            output[name] = [
                pair for pair in pairs
                if not pair[1].get("code") or str(pair[1].get("code")) in visible_codes
            ]
        else:
            output[name] = list(pairs)
    return output
