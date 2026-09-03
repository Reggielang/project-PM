# -*- coding: utf-8 -*-
"""Resolve formulation and API/excipient stages without mixing their meanings.

The two stage systems are maintained independently in YiDa.  Formulation
milestones and completion rates must only use the formulation stage, whereas
API/excipient project status reads only the dedicated F1 API stage.
F5 and the legacy generic stage are not used as fallbacks.
"""
from __future__ import annotations

from collections import defaultdict

import pandas as pd


FORMULATION_STAGE_FIELD = "制剂项目阶段"
RAW_STAGE_F1_FIELD = "原料药项目阶段"
RAW_STAGE_F5_FIELD = "原料药项目阶段"
RAW_STAGE_F5_LEGACY_FIELD = "原料药研发阶段"
RAW_MATERIAL_PROJECT_TYPES = {"API", "原料药", "辅料"}


def text(value):
    """Return a trimmed string while treating pandas missing values as blank."""
    if value is None:
        return None
    try:
        if bool(pd.isna(value)):
            return None
    except (TypeError, ValueError):
        pass
    value = str(value).strip()
    return value or None


def is_raw_material_project(project_type):
    """Identify API/raw-material/excipient projects from their project type."""
    value = text(project_type) or ""
    return (
        value.upper() in RAW_MATERIAL_PROJECT_TYPES
        or "原料药" in value
        or "辅料" in value
    )


def build_f5_index(rows):
    """Return the latest F5 row by product code plus duplicated code count."""
    index = {}
    duplicates = set()
    for row in rows:
        code = text(row.get("产品代码"))
        if not code:
            continue
        current = index.get(code)
        if current is not None:
            duplicates.add(code)
        if current is None or (text(row.get("_modified_time")) or "") >= (
            text(current.get("_modified_time")) or ""
        ):
            index[code] = row
    return index, duplicates


def formulation_stage(source):
    """Read only the dedicated F1 formulation-stage field."""
    return text(source.get(FORMULATION_STAGE_FIELD))


def resolve_project_stage(source, f5_row=None):
    """Resolve one display status from the matching F1 field only."""
    if not is_raw_material_project(source.get("项目类型")):
        stage = formulation_stage(source)
        return stage, "F1.制剂项目阶段" if stage else "F1.制剂项目阶段未配置"

    stage = text(source.get(RAW_STAGE_F1_FIELD))
    if stage:
        return stage, "F1.原料药项目阶段"
    return None, "原料药项目阶段未配置"


def resolve_stage_frame(f1, f5=None):
    """Attach resolved stage, stage domain, and source metadata to F1 rows."""
    rows = []
    for source in ([] if f1 is None or f1.empty else f1.to_dict("records")):
        row = dict(source)
        raw_project = is_raw_material_project(row.get("项目类型"))
        stage, stage_source = resolve_project_stage(row)
        row["项目阶段"] = stage
        row["阶段来源"] = stage_source
        row["阶段类型"] = "原料药/辅料" if raw_project else "制剂"
        row["制剂项目阶段"] = formulation_stage(row)
        row["原料药项目阶段"] = text(row.get(RAW_STAGE_F1_FIELD))
        rows.append(row)
    return pd.DataFrame(rows)
