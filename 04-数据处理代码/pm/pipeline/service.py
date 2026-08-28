"""Build the project-pipeline snapshot used by the interactive dashboard.

YiDa remains the authoritative source.  This module deliberately creates a
small, display-oriented read model instead of copying every source field.
"""
from __future__ import annotations

from datetime import date, datetime

import pandas as pd

from calc.build import MILESTONE_PASS, PERSONNEL_FIELDS, STAGE_IDX
from stage_resolution import (
    FORMULATION_STAGE_FIELD,
    is_raw_material_project,
    resolve_project_stage,
)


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


def _personnel_names(source):
    """合并 F1 工艺、质量、药理人员；同一人跨角色仅保留一次。"""
    people = []
    seen = set()
    for field in PERSONNEL_FIELDS:
        for name in (_text(source.get(field)) or "").split("、"):
            name = name.strip()
            if name and name not in seen:
                seen.add(name)
                people.append(name)
    return tuple(people)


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
    """Materialize all seven F1 planning milestones for a project detail view."""
    formulation_stage = _text(project.get(FORMULATION_STAGE_FIELD)) or _text(project.get("项目阶段"))
    stage_index = STAGE_IDX.get(formulation_stage)
    completed = []
    for code, name, field in MILESTONES:
        completed.append(stage_index is not None and stage_index > MILESTONE_PASS[name])
    current_index = next((index for index, value in enumerate(completed) if not value), None)
    rows = []
    for index, (code, name, field) in enumerate(MILESTONES):
        rows.append({
            "sync_id": sync_id,
            "project_code": project["项目代码"],
            "milestone_code": code,
            "milestone_name": name,
            "target_date": _datetime_text(project.get(field)),
            "is_completed": int(completed[index]),
            "is_current": int(index == current_index),
        })
    return rows


def build_pipeline_snapshot(f1, f2, f3, f5, sync_id=""):
    """Return normalized project rows, milestone rows, and source-data diagnostics.

    Status selection follows the confirmed business rule: 普通制剂 reads F1
    项目阶段, while API rows read F5 原料药项目阶段 (or its populated legacy
    sibling 原料药研发阶段).  The caller persists this result atomically.
    """
    f1_rows = _rows(f1)
    f1_codes = {_text(row.get("项目代码")) for row in f1_rows if _text(row.get("项目代码"))}
    f2_by_project = _latest_by_project(_rows(f2))
    cost_by_project = _cost_by_project(_rows(f3))
    f5_by_code, duplicate_f5_codes = _f5_by_product_code(_rows(f5))
    projects = []
    milestones = []
    missing_code_count = 0
    api_stage_missing_count = 0

    for source in f1_rows:
        project_code = _text(source.get("项目代码"))
        if not project_code:
            missing_code_count += 1
            continue
        project_type = _text(source.get("项目类型")) or "未填写"
        f5_row = f5_by_code.get(project_code)
        if is_raw_material_project(project_type):
            project_status, status_source = resolve_project_stage(source, f5_row)
            if project_status is None:
                api_stage_missing_count += 1
                project_status = "原料药项目阶段未配置"
        else:
            project_status, status_source = resolve_project_stage(source, f5_row)
            project_status = project_status or "制剂项目阶段未配置"

        budget = _number(source.get("立项总预算"))
        actual_usage = cost_by_project.get(project_code, 0.0)
        usage_rate = round(actual_usage / budget, 4) if budget else None
        overspend = max(actual_usage - budget, 0.0) if budget is not None else None
        health, health_reason = _health(usage_rate)
        latest = f2_by_project.get(project_code, {})
        latest_period = _text(latest.get("填报周期-周")) or _text(latest.get("填报周期-月"))
        people = _personnel_names(source)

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
            "formulation_stage": _text(source.get(FORMULATION_STAGE_FIELD)) or _text(source.get("项目阶段")),
            "api_stage": project_status if is_raw_material_project(project_type) else None,
            "pipeline_type": _text((f5_row or {}).get("管线类型")),
            "owner_name": _text(source.get("项目负责人")),
            "department_name": _text(source.get("项目负责科室")),
            "team_member_names": "、".join(people) if people else None,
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
        "f3_unmatched_project_count": len(set(cost_by_project) - f1_codes),
        "f2_unmatched_project_count": len(set(f2_by_project) - f1_codes),
        "f5_duplicate_product_code_count": len(duplicate_f5_codes),
        "api_stage_missing_count": api_stage_missing_count,
    }
