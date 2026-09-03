"""Build the project-pipeline snapshot used by the interactive dashboard.

YiDa remains the authoritative source.  This module deliberately creates a
small, display-oriented read model instead of copying every source field.
"""
from __future__ import annotations

import json
from datetime import date, datetime

import pandas as pd

from calc.build import MILESTONE_PASS, PERSONNEL_FIELDS, STAGE_IDX
from stage_resolution import (
    FORMULATION_STAGE_FIELD,
    is_raw_material_project,
    resolve_project_stage,
)
from yida.forms import TABLES


MILESTONES = (
    ("formulation", "处方工艺", "总体进度目标时间-处方工艺"),
    ("nonclinical", "非临床研究", "总体进度目标时间-非临床研究"),
    ("clinical", "临床研究", "总体进度目标时间-临床研究/BE"),
    ("validation", "工艺验证", "总体进度目标时间-工艺验证"),
    ("registration", "注册申报", "总体进度目标时间-中国注册申报"),
    ("supplement", "发补回复", "总体进度目标时间-中国发补回复"),
    ("approval", "产品获批", "总体进度目标时间-中国产品获批"),
)
RAW_MATERIAL_PROJECT_TYPES = {"API", "原料药", "辅料"}
F1_PERSON_LABELS = ("项目负责人", *PERSONNEL_FIELDS)


def _text(value):
    """Return a trimmed string while treating pandas missing values as blank."""
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


def _number(value):
    """Coerce a YiDa numeric field to a database-friendly float."""
    if value is None or pd.isna(value):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _datetime_text(value):
    """Normalize YiDa timestamps to MySQL DATETIME text in Asia/Shanghai."""
    text = _text(value)
    if not text:
        return None
    try:
        timestamp = pd.to_datetime(text, errors="raise")
    except (TypeError, ValueError):
        return None
    if pd.isna(timestamp):
        return None
    if timestamp.tzinfo is not None:
        timestamp = timestamp.tz_convert("Asia/Shanghai").tz_localize(None)
    return timestamp.strftime("%Y-%m-%d %H:%M:%S")


def _rows(frame):
    """Normalize empty or missing DataFrames into ordinary record dictionaries."""
    return [] if frame is None or frame.empty else frame.to_dict("records")


def _latest_f1_by_project(rows):
    """Keep one F1 row per project code and report duplicate source rows.

    F1 is the project master, while ``pipeline_project_snapshots`` has one
    row per ``(sync_id, project_code)``.  When YiDa contains the same code
    more than once, retain the latest modified row; use ``inst_id`` as a
    deterministic tie-breaker instead of merging business fields.
    """
    selected = {}
    duplicate_codes = set()
    missing_code_count = 0

    def rank(row):
        return (
            _text(row.get("_modified_time")) or "",
            _text(row.get("inst_id")) or "",
        )

    for row in rows:
        code = _text(row.get("项目代码"))
        if not code:
            missing_code_count += 1
            continue
        current = selected.get(code)
        if current is not None:
            duplicate_codes.add(code)
        if current is None or rank(row) >= rank(current):
            selected[code] = row

    return list(selected.values()), sorted(duplicate_codes), missing_code_count


def _raw_member_ids(source, label):
    """Read the EmployeeField paired ``*_id`` values from one F1 source row."""
    raw = source.get("_raw")
    if not isinstance(raw, dict):
        return ()
    field = TABLES["F1"].by_label.get(label)
    if field is None:
        return ()
    value = raw.get(field.fid + "_id")
    if isinstance(value, dict):
        value = value.get("userId") or value.get("userid") or value.get("id")
    values = value if isinstance(value, list) else [value]
    result = []
    for item in values:
        if isinstance(item, dict):
            item = item.get("userId") or item.get("userid") or item.get("id")
        item = _text(item)
        if item and item not in result:
            result.append(item)
    return tuple(result)


def _member_pairs(source, label):
    """Return display-name/``userid`` pairs without using names as identity."""
    names = [name.strip() for name in (_text(source.get(label)) or "").split("、") if name.strip()]
    ids = list(_raw_member_ids(source, label))
    pairs = []
    for index, name in enumerate(names):
        user_id = ids[index] if index < len(ids) else None
        pairs.append((name, user_id))
    # A malformed EmployeeField should still retain IDs for directory lookup;
    # the unmatched ID is kept with an empty display name and never displayed.
    for user_id in ids[len(names):]:
        pairs.append((None, user_id))
    return tuple(pairs)


def extract_person_user_ids(f1):
    """Collect all F1 owner/member IDs and their display names for lookup."""
    users = {}
    for source in _rows(f1):
        for label in F1_PERSON_LABELS:
            for name, user_id in _member_pairs(source, label):
                if user_id:
                    users.setdefault(user_id, name or "")
    return users


def _project_people_pairs(source):
    """Merge the three specialist fields by user ID, preserving F1 field order."""
    people = []
    seen_ids = set()
    seen_names_without_id = set()
    for label in PERSONNEL_FIELDS:
        for name, user_id in _member_pairs(source, label):
            key = ("id", user_id) if user_id else ("name", name)
            if (user_id and user_id in seen_ids) or (not user_id and name in seen_names_without_id):
                continue
            if user_id:
                seen_ids.add(user_id)
            elif name:
                seen_names_without_id.add(name)
            if name:
                people.append((name, user_id))
    return tuple(people)


def _json_text(value):
    """Serialize a small list for the MySQL snapshot while keeping NULL for empty."""
    return json.dumps(list(value), ensure_ascii=False, separators=(",", ":")) if value else None


def _latest_by_project(rows):
    """Keep the newest F2 submission for each project without assuming a period type."""
    latest = {}
    for row in rows:
        code = _text(row.get("关联项目"))
        if not code:
            continue
        rank = max(
            _text(row.get("填报周期-周")) or "",
            _text(row.get("填报周期-月")) or "",
            _text(row.get("_modified_time")) or "",
        )
        current = latest.get(code)
        if current is None or rank >= current[0]:
            latest[code] = (rank, row)
    return {code: row for code, (_rank, row) in latest.items()}


def _cost_by_project(rows):
    """Aggregate F3 amounts by the exact project code selected in YiDa."""
    result = {}
    for row in rows:
        code = _text(row.get("关联项目"))
        amount = _number(row.get("实际使用金额"))
        if code and amount is not None:
            result[code] = result.get(code, 0.0) + amount
    return result


def _f5_by_product_code(rows):
    """Select the latest F5 row when a product code was maintained more than once."""
    result = {}
    duplicate_codes = set()
    for row in rows:
        code = _text(row.get("产品代码"))
        if not code:
            continue
        current = result.get(code)
        if current is not None:
            duplicate_codes.add(code)
        if current is None or (_text(row.get("_modified_time")) or "") >= (_text(current.get("_modified_time")) or ""):
            result[code] = row
    return result, duplicate_codes


def _api_stage(f5_row):
    """Resolve API status from the business field, preserving missing data explicitly."""
    if not f5_row:
        return "原料药阶段未配置", "F5.原料药阶段缺失"
    project_stage = _text(f5_row.get("原料药项目阶段"))
    if project_stage:
        return project_stage, "F5.原料药项目阶段"
    development_stage = _text(f5_row.get("原料药研发阶段"))
    if development_stage:
        # The current live form keeps values in this legacy sibling field.
        return development_stage, "F5.原料药研发阶段"
    return "原料药阶段未配置", "F5.原料药阶段缺失"


def _is_raw_material_project(project_type):
    """Identify API/raw-material/excipient rows without inventing a stage mapping."""
    text = _text(project_type) or ""
    return text.upper() in RAW_MATERIAL_PROJECT_TYPES or "原料药" in text or "辅料" in text


def _health(budget_usage_rate):
    """Describe only budget execution; source-stage completeness is reported separately."""
    if budget_usage_rate is None:
        return "UNKNOWN", "未配置立项总预算"
    if budget_usage_rate > 1.5:
        return "RED", "成本风险：预算使用率超过 150%"
    if budget_usage_rate > 1.2:
        return "YELLOW", "成本关注：预算使用率超过 120%"
    return "GREEN", "成本执行正常"


def _milestone_rows(project, sync_id):
    """Materialize seven milestones using the latest populated date as a boundary.

    A populated later node proves that every earlier node was completed even
    when its own date was left blank.  The first node after that boundary is
    the next node; dates are never inferred for display.
    """
    stage_domain = "原料药/辅料" if is_raw_material_project(project.get("项目类型")) else "制剂"
    target_dates = [_datetime_text(project.get(field)) for _code, _name, field in MILESTONES]
    dated_indexes = [index for index, value in enumerate(target_dates) if value]
    last_dated_index = max(dated_indexes) if dated_indexes else -1
    current_index = last_dated_index + 1 if last_dated_index + 1 < len(MILESTONES) else None
    rows = []
    for index, (code, name, field) in enumerate(MILESTONES):
        rows.append({
            "sync_id": sync_id,
            "project_code": project["项目代码"],
            "milestone_code": code,
            "milestone_name": name,
            "target_date": target_dates[index],
            "is_completed": int(index <= last_dated_index),
            "is_current": int(index == current_index),
            "stage_domain": stage_domain,
        })
    return rows


def build_pipeline_snapshot(f1, f2, f3, f5, sync_id="", directory=None):
    """Return normalized project rows, milestone rows, and source-data diagnostics.

    Status selection follows the confirmed business rule: 普通制剂 reads F1
    制剂项目阶段, while API/raw-material/excipient rows read F1 原料药项目阶段.
    The caller persists this result atomically.
    """
    f1_rows, duplicate_f1_codes, missing_code_count = _latest_f1_by_project(_rows(f1))
    f1_codes = {_text(row.get("项目代码")) for row in f1_rows if _text(row.get("项目代码"))}
    f2_by_project = _latest_by_project(_rows(f2))
    cost_by_project = _cost_by_project(_rows(f3))
    f5_by_code, duplicate_f5_codes = _f5_by_product_code(_rows(f5))
    projects = []
    milestones = []
    api_stage_missing_count = 0

    for source in f1_rows:
        project_code = _text(source.get("项目代码"))
        if not project_code:
            continue
        project_type = _text(source.get("项目类型")) or "未填写"
        f5_row = f5_by_code.get(project_code)
        if is_raw_material_project(project_type):
            project_status, status_source = resolve_project_stage(source)
            if project_status is None:
                api_stage_missing_count += 1
                project_status = "原料药项目阶段未配置"
        else:
            project_status, status_source = resolve_project_stage(source)
            project_status = project_status or "制剂项目阶段未配置"

        budget = _number(source.get("立项总预算"))
        actual_usage = cost_by_project.get(project_code, 0.0)
        usage_rate = round(actual_usage / budget, 4) if budget else None
        overspend = actual_usage - budget if budget is not None else None
        health, health_reason = _health(usage_rate)
        latest = f2_by_project.get(project_code, {})
        latest_period = _text(latest.get("填报周期-周")) or _text(latest.get("填报周期-月"))
        people_pairs = _project_people_pairs(source)
        people = tuple(name for name, _user_id in people_pairs)
        # Keep the list aligned with ``team_member_names``; null placeholders
        # make a malformed/missing EmployeeField visible instead of shifting
        # the next person's userid onto the wrong name.
        people_user_ids = tuple(user_id for _name, user_id in people_pairs)
        owner_pairs = _member_pairs(source, "项目负责人")
        owner_user_id = next((user_id for _name, user_id in owner_pairs if user_id), None)
        directory_row = (directory or {}).get(owner_user_id) if owner_user_id else None

        row = {
            "sync_id": sync_id,
            "project_code": project_code,
            "source_f1_instance_id": _text(source.get("inst_id")),
            "source_f5_instance_id": _text(f5_row.get("inst_id")) if f5_row else None,
            "project_name": _text(source.get("产品名称")) or project_code,
            "english_name": _text(source.get("英文名称")),
            "dosage_form": _text(source.get("剂型")),
            "treatment_area": _text(source.get("产品类别")),
            "project_type": project_type,
            "project_status": project_status,
            "status_source": status_source,
            "formulation_stage": _text(source.get(FORMULATION_STAGE_FIELD)),
            "api_stage": _text(source.get("原料药项目阶段")) if is_raw_material_project(project_type) else None,
            "pipeline_type": _text((f5_row or {}).get("管线类型")),
            "owner_name": _text(source.get("项目负责人")),
            "owner_user_id": owner_user_id,
            "owner_department_name": _text((directory_row or {}).get("department_name")),
            "department_name": _text(source.get("项目负责科室")),
            "team_member_names": "、".join(people) if people else None,
            "team_member_user_ids_json": _json_text(people_user_ids),
            "team_size": len(people) if people else None,
            "project_started_at": _datetime_text(source.get("立项通过时间")),
            "approved_budget_yuan": budget,
            "actual_usage_yuan": round(actual_usage, 4),
            "budget_usage_rate": usage_rate,
            "overspend_yuan": overspend,
            "health": health,
            "health_reason": health_reason,
            "latest_update_period": latest_period,
            "latest_stage_update": _text(latest.get("项目任务进度")) or _text(latest.get("阶段进度")),
            "latest_next_milestone": _text(latest.get("下一里程碑")),
            "latest_corrective_action": _text(latest.get("纠偏措施")),
            "source_f1_modified_at": _datetime_text(source.get("_modified_time")),
            "source_f2_modified_at": _datetime_text(latest.get("_modified_time")),
            "source_f5_modified_at": _datetime_text((f5_row or {}).get("_modified_time")),
        }
        projects.append(row)
        milestones.extend(_milestone_rows(source, sync_id))

    return projects, milestones, {
        "f1_missing_project_code_count": missing_code_count,
        "f1_duplicate_project_code_count": len(duplicate_f1_codes),
        "f1_duplicate_project_codes": duplicate_f1_codes,
        "f3_unmatched_project_count": len(set(cost_by_project) - f1_codes),
        "f2_unmatched_project_count": len(set(f2_by_project) - f1_codes),
        "f5_duplicate_product_code_count": len(duplicate_f5_codes),
        "api_stage_missing_count": api_stage_missing_count,
    }


def _latest_followup_rows(rows):
    """Keep one source row per YiDa instance and expose malformed duplicates."""
    selected = {}
    duplicate_ids = set()
    missing_instance_count = 0
    for row in rows:
        instance_id = _text(row.get("inst_id"))
        if not instance_id:
            missing_instance_count += 1
            continue
        current = selected.get(instance_id)
        if current is not None:
            duplicate_ids.add(instance_id)
        if current is None or (_text(row.get("_modified_time")) or "") >= (_text(current.get("_modified_time")) or ""):
            selected[instance_id] = row
    return list(selected.values()), len(duplicate_ids), missing_instance_count


def _followup_project_names(f1):
    """Resolve follow-up projects only by the exact F1 project code."""
    rows, _duplicates, _missing = _latest_f1_by_project(_rows(f1))
    return {
        _text(row.get("项目代码")): _text(row.get("产品名称")) or _text(row.get("项目代码"))
        for row in rows if _text(row.get("项目代码"))
    }


def _followup_rows(rows, project_names, sync_id, *, kind):
    """Map F8/F9 fields to their compact, source-traceable dashboard records."""
    selected, duplicate_count, missing_instance_count = _latest_followup_rows(_rows(rows))
    result = []
    missing_project_count = 0
    unmatched_project_codes = set()
    for source in selected:
        project_code = _text(source.get("关联项目"))
        if not project_code:
            missing_project_count += 1
        project_name = project_names.get(project_code)
        if project_code and project_name is None:
            unmatched_project_codes.add(project_code)
        row = {
            "sync_id": sync_id,
            "source_instance_id": _text(source.get("inst_id")),
            "project_code": project_code,
            "project_name": project_name,
            "priority_order": _number(source.get("优先级排序")) if kind == "issue" else None,
            "description": _text(source.get("问题描述" if kind == "issue" else "风险描述")),
            "reported_at": _datetime_text(source.get("提出日期")),
            "planned_close_at": _datetime_text(source.get("计划解决日期")),
            "closed_at": _datetime_text(source.get("闭环日期(实际解决日期)")),
            "department_name": _text(source.get("责任部门")),
            "owner_name": _text(source.get("责任人")),
            "status": _text(source.get("当前状态")),
            "outcome": _text(source.get("处理措施" if kind == "issue" else "处理结果")),
            "source_modified_at": _datetime_text(source.get("_modified_time")),
        }
        if kind == "issue":
            row["issue_type"] = _text(source.get("问题类型"))
        else:
            row["risk_type"] = _text(source.get("预警类型"))
            row["risk_level"] = _text(source.get("风险等级"))
        result.append(row)
    quality_prefix = "f8" if kind == "issue" else "f9"
    return result, {
        f"{quality_prefix}_duplicate_instance_id_count": duplicate_count,
        f"{quality_prefix}_missing_instance_id_count": missing_instance_count,
        f"{quality_prefix}_missing_project_count": missing_project_count,
        f"{quality_prefix}_unmatched_project_count": len(unmatched_project_codes),
        f"{quality_prefix}_unmatched_project_codes": sorted(unmatched_project_codes),
    }


def build_followup_snapshots(f1, f8, f9, sync_id=""):
    """Build F8 issues and F9 risks for the same immutable pipeline snapshot."""
    project_names = _followup_project_names(f1)
    issues, issue_quality = _followup_rows(f8, project_names, sync_id, kind="issue")
    risks, risk_quality = _followup_rows(f9, project_names, sync_id, kind="risk")
    return issues, risks, {**issue_quality, **risk_quality}
