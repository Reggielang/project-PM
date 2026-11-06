# -*- coding: utf-8 -*-
"""人效比固定底稿、确切项目关联与现算总表。"""
from __future__ import annotations

import hashlib
import re
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from openpyxl import load_workbook
from data.km import SPLIT_PARENT
from data.projects import people_of

DEPTS = "staff_efficiency_depts"
PROJECTS = "staff_efficiency_projects"
DATASETS = frozenset((DEPTS, PROJECTS))
DEPARTMENTS = ("一室", "二室", "三室", "四室")
DEPARTMENT_NAMES = {name: name for name in DEPARTMENTS}
DEPARTMENT_NAMES.update({"化学研究" + name: name for name in DEPARTMENTS})
STAGES = ("在研", "申报", "发补", "变更/工艺优化/协助调查", "评估调研")
COUNT_FIELDS = ("researchN", "declarationN", "supplementN", "changeN", "evaluationN")
DEFAULT_SOURCE = Path(__file__).resolve().parents[3] / "assets" / "各室人效比情况-9月-表1已统计（公式版）.xlsx"
PROJECT_FIELDS = ("dept", "stageCategory", "sourceCode", "projectName", "sourceStage", "stageFactor",
                  "difficultyFactor", "workloadFactor", "formulationPeople", "qualityPeople", "projectTotal", "remark")
SUMMARY_HEADERS = ("科室", "总编制人数", "现有总人数", "在研项目数", "申报项目数", "发补项目数",
                   "变更/工艺优化/协助调查", "评估调研", "总跟进项目数", "综合项目数（各室项目工作量系数之和）",
                   "人效比（人数/综合项目数）", "目前可承接新项目情况")
DETAIL_HEADERS = ("科室", "阶段归类", "项目代码", "项目名称", "9月项目阶段", "阶段系数", "项目难度系数",
                  "项目工作量系数", "项目人员（制剂/合成/纯化）", "项目人员（质量）", "项目总人数", "备注")


def read_workbook(path: str | Path) -> dict:
    path = Path(path)
    if path.name.startswith("~$"):
        raise ValueError("不能使用Excel锁文件作为底稿。")
    book = load_workbook(path, data_only=False)
    try:
        sheet = book["人效比"]
        for row, expected in ((4, SUMMARY_HEADERS), (13, DETAIL_HEADERS)):
            actual = tuple(c.value for c in sheet[row][1:13])
            if actual != expected:
                raise ValueError(f"人效比第{row}行表头已变化，请核对底稿。")
        depts = []
        for cells in sheet.iter_rows(min_row=5, max_row=8, min_col=2, max_col=13):
            values = [c.value for c in cells]
            depts.append({"dept": values[0], "headcount": values[1], "actualHeadcount": values[2],
                          "capacityNote": values[11] or ""})
        if tuple(r["dept"] for r in depts) != DEPARTMENTS:
            raise ValueError("底稿科室与四室口径不一致。")
        depts.append({"dept": "__all__", "capacityNote": sheet["M9"].value or ""})
        projects = []
        for cells in sheet.iter_rows(min_row=14, max_row=sheet.max_row, min_col=2, max_col=13):
            if cells[0].value not in DEPARTMENTS or cells[1].value not in STAGES:
                continue
            row = dict(zip(PROJECT_FIELDS, (c.value for c in cells)))
            if not row["sourceCode"] or not row["projectName"]:
                raise ValueError(f"第{cells[0].row}行缺项目代码或名称。")
            if cells[10].data_type == "f":
                n = cells[0].row
                expected = f'=IF(COUNT(J{n}:K{n})=0,"",J{n}+K{n})'
                if row["projectTotal"] != expected:
                    raise ValueError(f"第{n}行项目总人数公式已变化，请核对。")
                people = [row[k] for k in ("formulationPeople", "qualityPeople") if row[k] is not None]
                row["projectTotal"] = float(sum(Decimal(str(v)) for v in people)) if people else None
            row["remark"] = row["remark"] or ""
            projects.append(row)
        identities = [(r["dept"], r["sourceCode"]) for r in projects]
        if not projects or len(identities) != len(set(identities)):
            raise ValueError("底稿没有项目或存在重复的科室/项目代码。")
        return {"depts": depts, "projects": projects,
                "source": {"filename": path.name, "sheet": sheet.title, "monthLabel": "9月",
                           "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}}
    finally:
        book.close()


def resolve_codes(source_code: str, master_codes: set[str]) -> set[str]:
    """只接受确切代码、末尾市场说明及已登记的合并关系。"""
    code = str(source_code or "").strip()
    if code in master_codes:
        return {code}
    code = re.sub(r"（[^（）]*）$", "", code).strip()
    if code in master_codes:
        return {code}
    linked = set()
    for part in code.split("/"):
        match = part if part in master_codes else SPLIT_PARENT.get(part)
        if not match or match not in master_codes:
            return set()
        linked.add(match)
    return linked


def restrict_pairs(pairs: dict, scope: str, department: str | None, master_projects: list[dict],
                   visible_codes: set[str]) -> dict:
    """底稿身份不变；科室按底稿，项目负责人按当前系统项目授权。"""
    result = dict(pairs)
    projects = pairs.get(PROJECTS, [])
    depts = pairs.get(DEPTS, [])
    if scope == "all":
        return result
    if scope == "dept":
        dept = DEPARTMENT_NAMES.get(department)
        projects = [p for p in projects if dept and p[1].get("dept") == dept]
        depts = [p for p in depts if dept and p[1].get("dept") == dept]
    elif scope == "own":
        master_codes = {r["code"] for r in master_projects if r.get("code")}
        projects = [p for p in projects if (codes := resolve_codes(p[1].get("sourceCode"), master_codes))
                    and codes <= visible_codes]
        visible_depts = {p[1]["dept"] for p in projects}
        depts = [p for p in depts if p[1].get("dept") in visible_depts]
    else:
        projects, depts = [], []
    result[PROJECTS], result[DEPTS] = projects, depts
    return result


def can_edit_capacity(role: str, scope: str) -> bool:
    return role == "Admin" or (role == "科室主任" and scope == "dept")


def _round(value: Decimal, places: str) -> float:
    return float(value.quantize(Decimal(places), rounding=ROUND_HALF_UP))


def summarize(depts: list[dict], projects: list[dict], scope: str) -> list[dict]:
    rows = []
    by_dept = {r["dept"]: r for r in depts}
    for name in DEPARTMENTS:
        if name not in by_dept:
            continue
        row = dict(by_dept[name])
        details = [p for p in projects if p["dept"] == name]
        for stage, field in zip(STAGES, COUNT_FIELDS):
            row[field] = sum(p["stageCategory"] == stage for p in details)
        row["totalN"] = len(details)
        row["missingWorkload"] = sum(p.get("workloadFactor") in (None, "") for p in details)
        weighted = sum((Decimal(str(p["workloadFactor"])) for p in details
                        if p.get("workloadFactor") not in (None, "")), Decimal(0))
        row["weightedProjects"] = None if row["missingWorkload"] else _round(weighted, ".1")
        denominator = row["weightedProjects"]
        row["ratio"] = (_round(Decimal(str(row["actualHeadcount"])) / Decimal(str(denominator)), ".01")
                        if denominator else None)
        rows.append(row)
    if not rows:
        return []
    total = {"dept": "__all__", "capacityNote": by_dept.get("__all__", {}).get("capacityNote", "") if scope == "all" else ""}
    for field in ("headcount", "actualHeadcount", "totalN", "missingWorkload") + COUNT_FIELDS:
        total[field] = sum(r[field] for r in rows)
    total["weightedProjects"] = (None if total["missingWorkload"] else
        float(sum((Decimal(str(r["weightedProjects"])) for r in rows), Decimal(0))))
    denominator = total["weightedProjects"]
    total["ratio"] = (_round(Decimal(str(total["actualHeadcount"])) / Decimal(str(denominator)), ".01")
                      if denominator else None)
    return rows + [total]


def owner_views(depts: list[dict], project_pairs: list[tuple[str, dict]], master_projects: list[dict]) -> list[dict]:
    """只对已授权底稿与主项目生成负责人筛选投影，不扩展可见范围。"""
    master = {p['code']: p for p in master_projects if p.get('code')}
    grouped = {}
    for key, row in project_pairs:
        codes = resolve_codes(row.get('sourceCode'), set(master))
        owners = {name for code in codes for name in people_of(master[code].get('owner'))}
        for owner in owners:
            grouped.setdefault(owner, []).append((key, row))
    views = []
    for owner in sorted(grouped):
        pairs = grouped[owner]
        departments = {row['dept'] for _key, row in pairs}
        views.append({'owner': owner, 'rowKeys': [key for key, _row in pairs],
                      'summary': summarize([d for d in depts if d['dept'] in departments],
                                           [row for _key, row in pairs], 'own')})
    return views


def capacity_predictions(summary: list[dict], master_projects: list[dict], goals: list[dict],
                         year: int, owner: str | None = None) -> list[dict]:
    """按已授权主项目及当年年度目标预测，不写回或覆盖人工承接说明。"""
    master = {p["code"]: p for p in master_projects if p.get("code")}
    annual_goals = {}
    for goal in goals:
        plan = str(goal.get("planFirst") or goal.get("planLast") or "")
        if plan[:4] != str(year):
            continue
        for code in resolve_codes(goal.get("code"), set(master)):
            annual_goals.setdefault(code, []).append(goal)
    owners = {}
    for code, project in master.items():
        targets = annual_goals.get(code, [])
        complete = bool(targets) and all(g.get("fin") for g in targets)
        departments = {DEPARTMENT_NAMES[part.strip()] for part in
                       re.split(r"[、,，;/；\n]+", str(project.get("dept") or ""))
                       if part.strip() in DEPARTMENT_NAMES}
        for name in people_of(project.get("owner")):
            record = owners.setdefault(name, {"depts": set(), "unfinished": set()})
            record["depts"].update(departments)
            if not complete:
                record["unfinished"].add(code)
    visible_depts = {row["dept"] for row in summary if row["dept"] != "__all__"}
    placeholders = {"某项目组，几个什么类型的项目，每月更新，手动补充", "累计可承接新项目几个"}
    result = []
    for row in summary:
        departments = visible_depts if row["dept"] == "__all__" else {row["dept"]}
        eligible = [name for name in sorted(owners) if (not owner or name == owner)
                    and owners[name]["depts"] & departments and len(owners[name]["unfinished"]) <= 2]
        prediction = ("可承接新项目的负责人：\n" + "\n".join(
            f"{name}（未完成{len(owners[name]['unfinished'])}个项目）" for name in eligible)
            if eligible else "当前可见范围暂无未完成项目数≤2的负责人")
        note = str(row.get("capacityNote") or "").strip()
        result.append(dict(row, capacityPrediction=prediction, capacityAuto=not note or note in placeholders))
    return result
