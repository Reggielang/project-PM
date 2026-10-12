# -*- coding: utf-8 -*-
"""驾驶舱业务页面的固定代码与角色交集。"""
from __future__ import annotations

PAGE_ORDER = (
    "overview", "progress", "cost", "staff", "issues", "risk", "km", "data", "log",
)
BUSINESS_PAGES = frozenset(PAGE_ORDER)
DIRECTIVE_PAGES = frozenset(PAGE_ORDER[:6] + ("data",))
LOG_ROLES = frozenset(("Admin", "项目管理员(PMO)"))

# 原版项目详情弹窗可从多个页面打开，所需底单是这些页面的共享数据。
PROJECT_DETAIL_DATASETS = frozenset((
    "projects", "goals", "tasks", "nodes", "deviation", "issues", "risks",
))
PAGE_DATASETS = {
    "overview": PROJECT_DETAIL_DATASETS | {"achieve", "depts"},
    "progress": PROJECT_DETAIL_DATASETS | {"achieve", "depts"},
    "cost": PROJECT_DETAIL_DATASETS | {"depts"},
    "staff": PROJECT_DETAIL_DATASETS | {"people", "depts"},
    "issues": PROJECT_DETAIL_DATASETS | {"depts"},
    "risk": PROJECT_DETAIL_DATASETS | {"achieve", "people", "depts", "monthly"},
    "km": frozenset(("projects",)),
    "data": PROJECT_DETAIL_DATASETS | {"achieve", "cost", "people", "depts", "monthly", "directives"},
    "log": frozenset(),
}

META_BUDGET_FIELDS = frozenset((
    "budgetScope", "yearBudget", "namedBudget", "otherBudget", "spendAll",
    "spendProj", "nonProj", "pwGroup", "pwNamed", "pwNonProj",
))
META_FIELDS_BY_PAGE = {
    "overview": META_BUDGET_FIELDS | {"msName", "subtypes", "issueCats", "directors"},
    "progress": frozenset(("msName", "subtypes")),
    "cost": META_BUDGET_FIELDS | {"subtypes"},
    "staff": frozenset(("directors",)),
    "issues": frozenset(("issueCats",)),
    "risk": META_BUDGET_FIELDS | {"issueCats"},
    "km": frozenset(),
    "data": META_BUDGET_FIELDS | {"msName", "subtypes", "issueCats", "directors", "generated"},
    "log": frozenset(),
}


def visible_pages(allowed_pages, board_role: str, scope: str) -> tuple[str, ...]:
    if scope == "none":
        return ()
    allowed = frozenset(allowed_pages)
    return tuple(
        page for page in PAGE_ORDER
        if page in allowed and (page != "log" or board_role in LOG_ROLES)
    )


def datasets_for_pages(pages) -> frozenset[str]:
    result = frozenset()
    for page in pages:
        result |= PAGE_DATASETS.get(page, frozenset())
    return result


def meta_for_pages(meta: dict, pages) -> dict:
    """保留原版脚本所需形状，不向失权页面下发汇总数值。"""
    allowed = {"asOf"}
    for page in pages:
        allowed.update(META_FIELDS_BY_PAGE.get(page, ()))
    neutral = {
        "msName": {}, "subtypes": {"制剂": [], "原料药": []},
        "issueCats": [], "directors": {}, "generated": "", "budgetScope": "",
    }
    neutral.update({field: 0 for field in META_BUDGET_FIELDS - {"budgetScope"}})
    return {field: value if field in allowed else neutral.get(field)
            for field, value in meta.items() if field in allowed or field in neutral}
