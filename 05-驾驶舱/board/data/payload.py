# -*- coding: utf-8 -*-
"""组装看板数据：MySQL → 按可见范围过滤 → V6 的 window.__DATA__ 形状。"""
from __future__ import annotations

from typing import Any

from data.datasets import DATASET_NAMES, META_DATASET
from data import spend, staff_efficiency
from data.visibility import (
    derive_totals,
    filter_dataset_pairs,
    restrict_org_wide,
    restrict_org_wide_pairs,
)
from db import engine, years
from data import rd


# 前四张是 V6 的行编辑（EDITS 的四个分组）；后六张是底单详情页的网格编辑。
# 这个元组同时决定 rowKeys / rowVersions 下发哪几张表，以及写侧允许改哪几张——
# routes_state 的 _check_dataset(editable_only=True) 认的就是它。
EDITABLE_DATASETS = ("projects", "goals", "issues", "risks",
                     "tasks", "monthly", "people", "depts", "nodes", "deviation",
                     "achieve", "it_projects", "engineering_worklist",
                     "staff_efficiency_depts", "staff_efficiency_projects")


def build_board_payload(scope: str, department: str | None, person: str | None,
                        allowed_datasets: frozenset[str] | None = None,
                        issue_categories: frozenset[str] | None = None,
                        issue_all_projects: bool = False, *, year=None, report_month=None) -> dict[str, Any]:
    """返回看板启动所需的三件套：数据、下标↔主键映射、编辑覆盖层。

    ``data`` 里已经是**当前值**——一条记录一个值，不再由前端合并。
    ``edits`` 恒为空，保留这个字段只是为了不改动 bridge.js 预载的形状。
    """
    if allowed_datasets is None:
        allowed_datasets = frozenset(DATASET_NAMES) - {"it_projects", "engineering_worklist"}
    # 只读 V6 的 12 张底单 + meta。V8 的关键指标台账同在 board_dataset_rows 里，
    # 不限范围的话它们会跟着被读出来再丢掉，首屏白读一遍全库。
    versioned = engine.fetch_dataset_rows_with_versions(DATASET_NAMES + (META_DATASET,))
    grouped = {name: [(key, row) for key, row, _v in rows] for name, rows in versioned.items()}
    versions = {name: {key: v for key, _row, v in rows} for name, rows in versioned.items()}
    pairs = {name: grouped.get(name, []) for name in DATASET_NAMES}
    # 无调用方明确授权时默认排除专属表，不能由scope=all获得IT内容。
    for name in ("it_projects", "engineering_worklist"):
        if name not in allowed_datasets:
            pairs[name] = []
    visible = filter_dataset_pairs(pairs, scope, department, person)
    # depts / people 上没有项目号，filter_dataset_pairs 够不着它们。这一刀必须落在
    # pairs 上而不是只落在 data 上：rowKeys 由 pairs 生成，而写侧校验只认 rowKeys，
    # 光裁 data 的话科室主任照样能改别的科室的编制和名册。
    visible = restrict_org_wide_pairs(visible, scope, department)
    visible = staff_efficiency.restrict_pairs(
        visible, scope, department, [row for _key, row in pairs.get("projects", [])],
        {str(row["code"]) for _key, row in visible.get("projects", []) if row.get("code")})
    if issue_all_projects:
        visible["issues"] = list(pairs["issues"])

    data: dict[str, Any] = {name: [row for _key, row in visible.get(name, [])] for name in DATASET_NAMES}
    meta_pairs = grouped.get(META_DATASET) or []
    raw_meta = meta_pairs[0][1] if meta_pairs else {}
    baseline = raw_meta.get("financeBaseline")
    data["meta"] = {key: value for key, value in raw_meta.items() if key != "financeBaseline"}

    row_keys = {name: [key for key, _row in visible.get(name, [])] for name in EDITABLE_DATASETS}

    # 历史遗留的覆盖层：正常情况下是空的（写入直接改 payload，并顺手清掉这一行的
    # 覆盖层）。merge_edits_into_rows.py 没跑、或者存在对不上底单行的孤儿时，
    # 这里兜住——宁可多合并一次，也不能让谁的编辑凭空消失。
    _apply_residual_overlay(data, row_keys)

    if issue_categories is not None:
        issue_pairs = [(row, key) for row, key in zip(data["issues"], row_keys["issues"])
                       if row.get("cat") in issue_categories and
                       (scope == "all" or issue_all_projects or row.get("code"))]
        data["issues"] = [row for row, _key in issue_pairs]
        row_keys["issues"] = [key for _row, key in issue_pairs]
        data["meta"] = dict(data["meta"])
        data["meta"]["issueCats"] = [cat for cat in data["meta"].get("issueCats", [])
                                     if cat in issue_categories]

    # 汇总类字段（已明确到项目的预算、年度目标计划数）一律按底单行现算，不读 meta
    # 里存着的快照——那份是首次装载写死的，项目与目标天天在改，早就漂了。
    annual = None
    if raw_meta.get("rdFirstYear") and "goals" in allowed_datasets and not issue_all_projects:
        year = rd.check_year(year if year is not None else rd.now().year)
        included = [(key,p) for key,p in zip(row_keys["projects"],data["projects"])
                    if p.get("rdStartYear",2000)<=year]
        row_keys["projects"]=[k for k,_ in included]
        data["projects"]=[p for _,p in included]
        data["meta"]["financeBaseline"] = baseline
        finance = engine.fetch_dataset_rows_with_versions(["rd_finance"]).get("rd_finance", [])
        records = {(r["year"], r["code"]):dict(r,version=v) for _,r,v in finance}
        rows, annual = rd.projection(data, records, year, scope, report_month)
        row_keys["goals"] = [row_keys["goals"][i] for i in rows]
        data["meta"].pop("rdFirstYear", None)
    derive_totals(data)

    # depts / people / achieve / meta 上没有项目号，按可见项目裁剪够不着它们。
    # 不收口就等于把全所名册、各科室编制、全所预算盘子发给只该看本科室的人。
    restrict_org_wide(data, scope, department)
    if annual and year>raw_meta["rdFirstYear"]:
        from collections import Counter
        counts=Counter(g.get("group") or "未分组" for g in data["goals"]
                       if g.get("inKpi")=="是" and g.get("status")!="已取消")
        data["achieve"]=[dict(goal=k,group=k,big="全部",byGroup=True,planN=n) for k,n in counts.items()]
        row_keys["achieve"]=[]
    if "issues" in allowed_datasets and data["issues"]:
        data["meta"]["issueCats"]=list(dict.fromkeys([*data["meta"].get("issueCats",[]),
            *(r["cat"] for r in data["issues"] if r.get("cat"))]))
    if issue_all_projects and issue_categories != frozenset():
        # 问题页新建/改挂项目需要代码清单；项目的其它字段及关联底单仍按原范围收口。
        data["projects"] = [{"code": row["code"]} for _key, row in pairs["projects"]
                            if row.get("code")]
        row_keys["projects"] = []

    # 行版本号跟 rowKeys 同序下发：提交编辑时带上它，服务端才能判断「我读到之后
    # 有没有别人改过这一行」。不带的话，两个人同开一个弹窗、后保存的会整表抹掉前一个人。
    row_versions = {
        name: [versions.get(name, {}).get(key, 1) for key in keys]
        for name, keys in row_keys.items()
    }
    if allowed_datasets is not None:
        for name in DATASET_NAMES:
            if name not in allowed_datasets:
                data[name] = []
        row_keys = {name: keys for name, keys in row_keys.items() if name in allowed_datasets}
        row_versions = {name: values for name, values in row_versions.items()
                        if name in allowed_datasets}
    if staff_efficiency.DATASETS <= allowed_datasets:
        data["staff_efficiency_summary"] = staff_efficiency.summarize(
            data[staff_efficiency.DEPTS], data[staff_efficiency.PROJECTS], scope)
        data["staff_efficiency_owner_views"] = staff_efficiency.owner_views(
            data[staff_efficiency.DEPTS],
            list(zip(row_keys[staff_efficiency.PROJECTS], data[staff_efficiency.PROJECTS])),
            [row for _key, row in visible.get("projects", [])])
    # 整表导入用的指纹，一张底单一个。行版本号管的是单行编辑，管不到整表覆盖：
    # 两个人各自开着页面，后导的那份会把先导的整张表抹掉，不报错也不提示。
    dataset_tokens = engine.dataset_tokens(
        DATASET_NAMES if allowed_datasets is None else
        tuple(name for name in DATASET_NAMES if name in allowed_datasets))
    if annual:
        dataset_tokens["goals"] = years.token_for(year,versioned.get("goals",[]))
    return {
        **({"annual":annual} if annual else {}),
        "data": data,
        "rowKeys": row_keys,
        "rowVersions": row_versions,
        "datasetTokens": dataset_tokens,
        "spendSources": {code: cutoff for code, cutoff in
                         spend.sources([row for _key, row in grouped.get("projects", [])],
                                       [row for _key, row in grouped.get("monthly", [])],
                                       baseline).items() if code in row_keys.get("projects", [])},
        "financeAsOf": (baseline or {}).get("asOf", ""),
        "edits": {name: {} for name in EDITABLE_DATASETS
                  if allowed_datasets is None or name in allowed_datasets},
    }


def _apply_residual_overlay(data: dict[str, Any], row_keys: dict[str, list[str]]) -> None:
    stored = engine.fetch_row_edits()
    if not stored:
        return
    for name in EDITABLE_DATASETS:
        patches = stored.get(name) or {}
        if not patches:
            continue
        keys = row_keys.get(name) or []
        for index, row in enumerate(data.get(name) or []):
            patch = patches.get(keys[index]) if index < len(keys) else None
            if patch:
                row.update(patch)


def build_board_data(scope: str, department: str | None, person: str | None,
                     allowed_datasets: frozenset[str] | None = None,
                     issue_categories: frozenset[str] | None = None,
                     issue_all_projects: bool = False) -> dict[str, Any]:
    """只要数据部分，与 V6 内置结构完全一致；值即当前值。"""
    return build_board_payload(scope, department, person, allowed_datasets,
                               issue_categories, issue_all_projects)["data"]


# 两层模型时期 /api/datasets 要单独合并一次覆盖层，现在 build_board_data 给的就是
# 当前值。名字先留着，调用方不用跟着改。
build_merged_board_data = build_board_data
