# -*- coding: utf-8 -*-
"""服务端可见范围过滤。

前端的 ``visProjects()`` 只是二次过滤——真正的隔离必须在这里完成，否则
打开开发者工具就能拿到全量数据。过滤语义与 V6 保持一致：
- 科室：``(p.dept || '').indexOf(S.dept) >= 0`` 子串匹配；
- 本人：负责人逐人精确匹配，或本人在团队成员中；
- 关联表：``!r.code || 可见项目包含 r.code``，行上没有 code 的一律保留。
"""
from __future__ import annotations

from typing import Any, Callable

from auth.permissions import SCOPE_ALL, SCOPE_DEPT, SCOPE_OWN
from data.datasets import SCOPED_DATASETS
from data.km import expand_codes
from data.projects import people_of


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
        return lambda row: person in people_of(row.get("owner")) or person in (row.get("team") or [])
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


# 下面这几张表上没有项目号，filter_datasets 的「按可见项目裁剪」够不着它们，
# 于是原样下发——等于把全所名册、各科室编制、全所预算盘子交给只该看本科室的人。
# 看板前端对其中一部分做了二次过滤（pgStaff 会按 S.dept 裁 depts），但那只是 UI，
# F12 打开 window.__DATA__ 仍是全量。所以收口必须在这里做。
_MONEY_FROM_PROJECTS = {
    # meta 字段 → 从可见项目的哪一列求和
    "namedBudget": "yrB",
    "spendProj": "yrS",
}


def _dept_names(projects: list[Row]) -> set[str]:
    """可见项目涉及的科室名。dept 可能是「化学研究一室、二室」这种并列写法。"""
    names: set[str] = set()
    for row in projects:
        text = str(row.get("dept") or "")
        for part in text.replace("，", "、").split("、"):
            part = part.strip()
            if part:
                names.add(part)
    return names


def _people_on(projects: list[Row]) -> set[str]:
    """可见项目的负责人与团队成员。这些名字本来就在 projects[].team 里，
    带上他们的名册行不算多给信息，但能让人员效率页的科室/岗位列不至于空着。"""
    names: set[str] = set()
    for row in projects:
        names.update(people_of(row.get("owner")))
        for member in row.get("team") or []:
            if member:
                names.add(str(member))
    return names


def _sum(rows: list[Row], field: str) -> float:
    total = 0.0
    for row in rows:
        value = row.get(field)
        if isinstance(value, (int, float)):
            total += float(value)
    return round(total, 6 if field=="yrB" and any("financeVersion" in row for row in rows) else 2)


def recount_achieve(data: dict[str, Any]) -> None:
    """``achieve.planN`` 一律按当前 goals 现算，**原地改**。

    存的是首次装载时的快照。删一个项目会连带删掉它的年度目标，存量的分母却不动，
    完成率当场虚高；新增目标则反过来。以前只有「看不到全部」的人这里是现算的
    （收口在 :func:`restrict_org_wide` 里），全所可见的人读存量值——同一个达成率
    两个口径。现在提到外面，对所有人都现算。

    ``achieve`` 只有 planN 会被看板取用，其余列 ``achieveNow()`` 都按可见目标现算。
    """
    planned: dict[tuple, int] = {}
    for goal in data.get("goals") or []:
        if goal.get("inKpi") != "是" or goal.get("status") == "已取消":
            continue
        key = (goal.get("goal"), goal.get("big"))
        planned[key] = planned.get(key, 0) + 1
    data["achieve"] = [
        dict(row, planN=planned.get((row.get("goal"), row.get("big")), 0))
        for row in (data.get("achieve") or [])
    ]


def derive_totals(data: dict[str, Any]) -> None:
    """能从底单行算出来的汇总一律现算，不用 meta 里存着的那份。**原地改**。

    存量值会漂：meta 是首次装载时写死的，而项目、目标天天在改。2026-09-18 实测
    库里 ``namedBudget`` = 9548.56，而当时 76 个在管项目的 ``Σ yrB`` = 11919.63，
    差 2371 万元——成本页那个「已明确到项目」是个两个月前的快照。

    ``yearBudget`` 是例外：它是财务给的全所盘子，任何一张底单里都没有它的来源，
    只能沿用库里存的值。机动预算则是「盘子减去已明确到项目的部分」，跟着现算。

    这一层对所有人都跑；``restrict_org_wide()`` 随后会按可见范围再收一次口，
    那边的口径（机动池归零、总预算即本范围预算）优先。
    """
    recount_achieve(data)
    meta = data.get("meta")
    if not isinstance(meta, dict):
        return
    named = _sum(data.get("projects") or [], "yrB")
    fresh = dict(meta, namedBudget=named)
    year = meta.get("yearBudget")
    if isinstance(year, (int, float)):
        fresh["otherBudget"] = round(year - named, 6 if any("financeVersion" in row for row in data.get("projects",[])) else 2)
    data["meta"] = fresh


def org_wide_predicates(
    projects: list[Row], scope: str, department: str | None
) -> tuple[Callable[[Row], bool], Callable[[Row], bool], Callable[[Any], bool]] | None:
    """depts / people 两张表「这一行归不归我」的判定，scope 为全部时返回 None。

    抽出来是因为它有两个调用方：:func:`restrict_org_wide` 裁 ``data``，
    payload 裁 ``rowKeys``。两边必须同源——写侧校验只认 rowKeys，
    光裁 data 的话，页面上看不见的科室/人员行照样改得动。
    """
    if scope == SCOPE_ALL:
        return None
    if scope == SCOPE_DEPT and department:
        visible_depts = {department}
    else:
        # 项目负责人：以他可见项目所属的科室为准。
        visible_depts = _dept_names(projects)
    teammates = _people_on(projects)

    def in_scope(name: Any) -> bool:
        text = str(name or "")
        return any(dept and dept in text for dept in visible_depts)

    def dept_row(row: Row) -> bool:
        return in_scope(row.get("dept"))

    def people_row(row: Row) -> bool:
        return in_scope(row.get("dept")) or str(row.get("name") or "") in teammates

    return dept_row, people_row, in_scope


def restrict_org_wide_pairs(
    pairs: dict[str, list[tuple[str, Row]]], scope: str, department: str | None
) -> dict[str, list[tuple[str, Row]]]:
    """同上，但作用在 ``(row_key, row)`` 对上，返回新字典。"""
    projects = [row for _key, row in pairs.get("projects", [])]
    preds = org_wide_predicates(projects, scope, department)
    if preds is None:
        return pairs
    dept_row, people_row, _name = preds
    output = dict(pairs)
    output["depts"] = [item for item in pairs.get("depts", []) if dept_row(item[1])]
    output["people"] = [item for item in pairs.get("people", []) if people_row(item[1])]
    return output


def restrict_org_wide(data: dict[str, Any], scope: str, department: str | None) -> None:
    """把 depts / people / achieve / meta 收口到可见范围，**原地改**。

    scope 为「查看全部」时什么都不做。
    """
    if scope == SCOPE_ALL:
        return

    projects = data.get("projects") or []
    preds = org_wide_predicates(projects, scope, department)
    if preds is None:
        return
    dept_row, people_row, in_scope = preds

    data["depts"] = [row for row in (data.get("depts") or []) if dept_row(row)]
    data["people"] = [row for row in (data.get("people") or []) if people_row(row)]

    meta = data.get("meta")
    if not isinstance(meta, dict):
        return
    scoped = dict(meta)
    for field, column in _MONEY_FROM_PROJECTS.items():
        scoped[field] = _sum(projects, column)
    # 机动预算与非项目归集科目都是所级的池子，落不到科室头上，按 0 记。
    scoped["otherBudget"] = 0.0
    scoped["nonProj"] = 0.0
    scoped["yearBudget"] = scoped["namedBudget"]
    scoped["spendAll"] = scoped["spendProj"]
    scoped["budgetScope"] = "本可见范围"
    directors = meta.get("directors")
    if isinstance(directors, dict):
        scoped["directors"] = {k: v for k, v in directors.items() if in_scope(k)}
    data["meta"] = scoped


# ---------------------------------------------------------------------------
# 关键指标台账（V8）的可见范围
# ---------------------------------------------------------------------------
def visible_km_codes(
    projects: list[Row],
    scope: str,
    department: str | None,
    person: str | None,
) -> set[str] | None:
    """关键指标台账里允许读写的项目代码；``None`` 表示不限（可见全部项目）。

    返回集合同时含主数据代码与拆分后的子代码：项目主数据里 ``CR287/CA288``
    是合并的一行，而关键指标按 ``CR287`` / ``CA288`` 两个项目分别记账，
    只放行主数据代码的话这两个项目的台账会被整批判为不可见。
    """
    if scope == SCOPE_ALL:
        return None
    codes = {
        str(row.get("code"))
        for row in visible_projects(projects, scope, department, person)
        if row.get("code")
    }
    allowed = set(codes)
    allowed.update(expand_codes(codes))
    return allowed


def km_code_allowed(code: str | None, allowed: set[str] | None) -> bool:
    """单个代码是否在可见范围内。``allowed`` 为 None 时一律放行。"""
    if allowed is None:
        return True
    return str(code or "").strip() in allowed


def filter_km_pairs(
    pairs_by_dataset: dict[str, list[Pair]],
    allowed: set[str] | None,
) -> dict[str, list[Pair]]:
    """按可见代码裁剪台账行。行上没有 code 的一律丢弃——台账必须挂在项目上。"""
    if allowed is None:
        return {name: list(pairs) for name, pairs in pairs_by_dataset.items()}
    return {
        name: [pair for pair in pairs if km_code_allowed(pair[1].get("code"), allowed)]
        for name, pairs in pairs_by_dataset.items()
    }
