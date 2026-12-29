# -*- coding: utf-8 -*-
"""驾驶舱业务页面的固定代码与角色交集。"""
from __future__ import annotations

PAGE_ORDER = (
    "overview", "progress", "budget", "cost", "staff", "capacity", "issues", "risk", "km", "it", "engineering", "data", "log",
)
BUSINESS_PAGES = frozenset(PAGE_ORDER)
DIRECTIVE_PAGES = frozenset(("overview", "progress", "cost", "staff", "issues", "risk", "data"))
LOG_ROLES = frozenset({"Admin"})
IT_ROLES = frozenset(("IT部", "Admin", "董事长"))
ENGINEERING_ROLES = frozenset(("工程部", "Admin", "董事长"))
RELATED_PAGES = frozenset(("overview", "progress", "issues", "risk"))
MANAGEMENT_PAGES = RELATED_PAGES | {"data", "capacity", "budget"}

# 原版项目详情弹窗可从多个页面打开，所需底单是这些页面的共享数据。
PROJECT_DETAIL_DATASETS = frozenset((
    "projects", "goals", "tasks", "nodes", "deviation", "issues", "risks",
))
PAGE_DATASETS = {
    "budget": frozenset(), "capacity": frozenset(),
    "overview": PROJECT_DETAIL_DATASETS | {"achieve", "depts"},
    "progress": PROJECT_DETAIL_DATASETS | {"achieve", "depts"},
    "cost": PROJECT_DETAIL_DATASETS | {"depts"},
    "staff": PROJECT_DETAIL_DATASETS | {"people", "depts", "staff_efficiency_depts", "staff_efficiency_projects"},
    "issues": PROJECT_DETAIL_DATASETS | {"depts"},
    "risk": PROJECT_DETAIL_DATASETS | {"achieve", "people", "depts", "monthly"},
    "km": frozenset(("projects",)),
    "it": frozenset(("it_projects",)),
    "engineering": frozenset(("engineering_worklist",)),
    "data": PROJECT_DETAIL_DATASETS | {"achieve", "cost", "people", "depts", "monthly", "directives"},
    "log": frozenset(),
}

META_BUDGET_FIELDS = frozenset((
    "budgetScope", "yearBudget", "namedBudget", "otherBudget", "spendAll",
    "spendProj", "nonProj", "pwGroup", "pwNamed", "pwNonProj",
))
META_FIELDS_BY_PAGE = {
    "budget": frozenset(), "capacity": frozenset(),
    "overview": META_BUDGET_FIELDS | {"msName", "subtypes", "issueCats", "directors"},
    "progress": frozenset(("msName", "subtypes")),
    "cost": META_BUDGET_FIELDS | {"subtypes"},
    "staff": frozenset(("directors",)),
    "issues": frozenset(("issueCats",)),
    "risk": META_BUDGET_FIELDS | {"issueCats"},
    "km": frozenset(),
    "it": frozenset(),
    "engineering": frozenset(),
    "data": META_BUDGET_FIELDS | {"msName", "subtypes", "issueCats", "directors", "generated"},
    "log": frozenset(),
}


def visible_pages(allowed_pages, board_role: str, scope: str, role: str = "") -> tuple[str, ...]:
    if scope == "none":
        return ()
    allowed = frozenset(allowed_pages)
    if role == "董事长" and scope != "all":
        allowed -= {"it", "engineering"}
    if role == "PMO":
        allowed &= RELATED_PAGES
    elif role == "项目管理":
        allowed &= MANAGEMENT_PAGES
    return tuple(
        page for page in PAGE_ORDER
        if page in allowed and (page != "log" or board_role in LOG_ROLES)
        and (page not in {"budget", "capacity"} or role not in {"工程部", "IT部"})
        and (page != "it" or role in IT_ROLES)
        and (page != "engineering" or role in ENGINEERING_ROLES)
    )


def datasets_for_pages(pages) -> frozenset[str]:
    result = frozenset()
    for page in pages:
        result |= PAGE_DATASETS.get(page, frozenset())
    return result


def datasets_for_role(pages, role: str) -> frozenset[str]:
    """页面依赖与专属底单授权取交集；数据中心不是全表授权。"""
    result = datasets_for_pages(pages) - {"it_projects", "engineering_worklist"}
    if role == "工程部":
        return frozenset(("engineering_worklist",)) if "engineering" in pages else frozenset()
    if role == "IT部":
        # 问题页仍需要项目代码等共享只读数据；data页只增补可维护底单。
        result = datasets_for_pages(tuple(p for p in pages if p != "data")) - {"it_projects"}
        if "issues" in pages:
            result |= {"issues"}
    if role in IT_ROLES and "it" in pages:
        result |= {"it_projects"}
    if role in ENGINEERING_ROLES and "engineering" in pages:
        result |= {"engineering_worklist"}
    return frozenset(result)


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
