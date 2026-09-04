# -*- coding: utf-8 -*-
"""驾驶舱已计算指标表的只读读取（不读取宜搭原始表单明细）"""
from . import core

DASHBOARD_TABLES = (
    "kpi_overview", "v1_stage_dist", "v1_raw_stage_dist", "v2_yearly_target", "v2_lag_list",
    "v3_dept", "v4_cost", "v4_cost_yearly", "v_alert",
)
DASHBOARD_SNAPSHOT_TABLES = (
    "kpi_overview", "v1_stage_dist", "v1_raw_stage_dist", "v1_type_dist", "v1_category_top10",
    "v2_yearly_target", "v2_lag_list", "v2_s_curve", "v2_heatmap",
    "v2_roll_forecast", "v3_dept", "v3_project_team", "v4_cost",
    "v4_cost_yearly", "v_alert",
)


def _fetch_dashboard_tables(table_names, allowed_names):
    names = tuple(table_names)
    unknown = set(names) - set(allowed_names)
    if unknown:
        raise ValueError(f"Unsupported dashboard tables: {sorted(unknown)}")
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            result = {}
            for name in names:
                cur.execute(f"SELECT * FROM `{name}`")
                result[name] = cur.fetchall()
            return result
    finally:
        conn.close()


def fetch_dashboard_tables(table_names=DASHBOARD_TABLES):
    """只读 AI 报告所需的指标白名单，避免把明细或敏感数据发送到模型。"""
    return _fetch_dashboard_tables(table_names, DASHBOARD_TABLES)


def fetch_dashboard_snapshot_tables():
    """读取驾驶舱所需的 14 张已计算指标表，不读取宜达原始表单明细。"""
    return _fetch_dashboard_tables(DASHBOARD_SNAPSHOT_TABLES, DASHBOARD_SNAPSHOT_TABLES)
