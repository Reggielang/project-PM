"""Canonical English column names for dashboard database tables.

The calculation layer keeps the source form labels in Chinese.  This module
defines the database contract at the boundary so MySQL schemas and exported
table data have stable ASCII column names.
"""

from __future__ import annotations

import pandas as pd


# Source/legacy column name -> canonical database column name.
DB_COLUMN_MAP = {
    "kpi_overview": {
        "id": "id",
        "项目总数": "project_total",
        "阶段完成率": "stage_completion_rate",
        "制剂阶段项目数": "formulation_project_count",
        "制剂阶段已完成项目数": "formulation_completed_project_count",
        "超支风险项目数": "cost_risk_project_count",
        "预警总数": "alert_total",
        "滞后项目占比": "lag_project_ratio",
        "平均滞后天数": "avg_lag_days",
    },
    "v1_stage_dist": {"项目阶段": "project_stage", "项目数": "project_count"},
    "v1_raw_stage_dist": {"原料药项目阶段": "raw_material_stage", "项目数": "project_count"},
    "v1_type_dist": {"项目类型": "project_type", "项目数": "project_count"},
    "v1_category_top10": {"产品类别": "product_category", "项目数": "project_count"},
    "v2_yearly_target": {
        "年度": "year",
        "阶段": "stage",
        "目标数": "target_count",
        "完成数": "completed_count",
        "完成率": "completion_rate",
    },
    "v2_lag_list": {
        "项目代码": "project_code",
        "阶段": "stage",
        "目标日期": "target_date",
        "偏差天数": "deviation_days",
        "风险等级": "risk_level",
        "RAG": "rag",
    },
    "v2_s_curve": {
        "日期": "date",
        "计划累计里程碑数": "planned_cumulative_milestones",
        "实际累计里程碑数": "actual_cumulative_milestones",
    },
    "v2_heatmap": {
        "项目代码": "project_code",
        "阶段": "stage",
        "偏差天数": "deviation_days",
        "RAG": "rag",
    },
    "v2_roll_forecast": {
        "项目代码": "project_code",
        "获批目标日期": "approval_target_date",
        "预计获批日期": "estimated_approval_date",
        "预计延迟天数": "estimated_delay_days",
    },
    "v3_dept": {
        "科室": "department",
        "项目数": "project_count",
        "去重负责人数": "unique_owner_count",
        "人均项目数": "projects_per_owner",
        "饱和度": "saturation",
    },
    "v3_project_team": {"项目代码": "project_code", "团队人数": "team_size"},
    "v4_cost": {
        "项目代码": "project_code",
        "项目阶段": "project_stage",
        "阶段类型": "stage_domain",
        "立项总预算": "approved_budget",
        "累计实际使用": "cumulative_actual_usage",
        "预算使用率": "budget_usage_rate",
        "成本风险": "cost_risk",
        "超支金额": "overspend_amount",
    },
    "v4_cost_yearly": {
        "年度": "year",
        "年度预算": "annual_budget",
        "累计实际使用": "cumulative_actual_usage",
    },
    "v_alert": {
        "项目代码": "project_code",
        "预警类型": "alert_type",
        "级别": "severity",
        "预警文案": "alert_message",
        "生成时间": "generated_at",
    },
}


def rename_for_db(table: str, frame: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of a derived table with its canonical DB column names."""
    try:
        mapping = DB_COLUMN_MAP[table]
    except KeyError as exc:
        raise KeyError(f"Unknown dashboard table: {table}") from exc
    renamed = frame.rename(columns=mapping).copy()
    non_ascii = [column for column in renamed.columns if not column.isascii()]
    if non_ascii:
        raise ValueError(f"Non-ASCII database columns for {table}: {non_ascii}")
    return renamed
