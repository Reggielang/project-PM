"""Build a compact, fact-only input for the project-report generator."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Mapping, Sequence


REPORT_TABLES = (
    "kpi_overview",
    "v1_stage_dist",
    "v2_yearly_target",
    "v2_lag_list",
    "v3_dept",
    "v4_cost",
    "v4_cost_yearly",
    "v_alert",
)


def _json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _text(value: Any, limit: int = 160) -> str:
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    return text[:limit]


def _number(value: Any, default: float = 0) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _rows(tables: Mapping[str, Sequence[Mapping[str, Any]]], name: str) -> list[dict[str, Any]]:
    return [{key: _json_value(value) for key, value in row.items()} for row in tables.get(name, [])]


def _max_generated_at(alerts: Sequence[Mapping[str, Any]], fallback: datetime) -> str:
    values = [row.get("generated_at") for row in alerts if row.get("generated_at")]
    if not values:
        return fallback.isoformat(timespec="seconds")
    return max(str(value) for value in values)


def build_report_snapshot(
    tables: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    period: str,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Create the small, allowlisted fact set available to report rendering and KIMI."""
    if period not in {"weekly", "monthly"}:
        raise ValueError("period must be 'weekly' or 'monthly'")

    generated_at = generated_at or datetime.now()
    kpi_rows = _rows(tables, "kpi_overview")
    kpi = kpi_rows[0] if kpi_rows else {}
    stage_distribution = _rows(tables, "v1_stage_dist")
    yearly_targets = _rows(tables, "v2_yearly_target")
    lag_list = _rows(tables, "v2_lag_list")
    departments = _rows(tables, "v3_dept")
    cost_rows = _rows(tables, "v4_cost")
    yearly_cost = _rows(tables, "v4_cost_yearly")
    alerts = _rows(tables, "v_alert")

    risk_projects = [
        {
            "project_code": _text(row.get("project_code"), 64),
            "project_stage": _text(row.get("project_stage"), 80),
            "budget_usage_rate": _number(row.get("budget_usage_rate")),
            "overspend_amount": _number(row.get("overspend_amount")),
        }
        for row in cost_rows
        if _text(row.get("cost_risk")) not in {"", "无", "正常"}
    ]
    risk_projects.sort(
        key=lambda row: (row["budget_usage_rate"], row["overspend_amount"]), reverse=True
    )

    alert_items = [
        {
            "project_code": _text(row.get("project_code"), 64),
            "alert_type": _text(row.get("alert_type"), 80),
            "severity": _text(row.get("severity"), 16),
            "message": _text(row.get("alert_message"), 200),
        }
        for row in alerts
    ][:10]
    project_codes = sorted(
        {
            row["project_code"]
            for row in risk_projects + alert_items
            if row["project_code"]
        }
    )

    data_quality: list[str] = []
    if not kpi_rows:
        data_quality.append("未读取到看板汇总指标，报告仅能展示有限信息。")
    if not yearly_targets:
        data_quality.append("进度里程碑目标日期未完整配置，暂不对项目进度作整体结论。")
    if not cost_rows:
        data_quality.append("未读取到项目成本明细，无法识别成本风险。")

    return {
        "schema_version": 1,
        "period": period,
        "generated_at": generated_at.isoformat(timespec="seconds"),
        "data_as_of": _max_generated_at(alerts, generated_at),
        "overview": {
            "project_total": int(_number(kpi.get("project_total"))),
            "stage_completion_rate": _number(kpi.get("stage_completion_rate")),
            "cost_risk_project_count": int(_number(kpi.get("cost_risk_project_count"))),
            "alert_total": int(_number(kpi.get("alert_total"), len(alerts))),
            "lag_project_ratio": _number(kpi.get("lag_project_ratio")),
            "avg_lag_days": _number(kpi.get("avg_lag_days")),
        },
        "progress": {
            "available": bool(yearly_targets),
            "lag_item_count": len(lag_list),
            "top_lag_items": [
                {
                    "project_code": _text(row.get("project_code"), 64),
                    "stage": _text(row.get("stage"), 80),
                    "deviation_days": int(_number(row.get("deviation_days"))),
                    "risk_level": _text(row.get("risk_level"), 16),
                }
                for row in lag_list[:10]
            ],
        },
        "cost": {
            "approved_budget_total": round(sum(_number(row.get("approved_budget")) for row in cost_rows), 4),
            "actual_usage_total": round(sum(_number(row.get("cumulative_actual_usage")) for row in cost_rows), 4),
            "overspend_total": round(sum(_number(row.get("overspend_amount")) for row in cost_rows), 4),
            "risk_projects": risk_projects[:10],
            "yearly": yearly_cost[:6],
        },
        "alerts": alert_items,
        "stage_distribution": [
            {
                "project_stage": _text(row.get("project_stage"), 80),
                "project_count": int(_number(row.get("project_count"))),
            }
            for row in stage_distribution[:20]
        ],
        "department_load": [
            {
                "department": _text(row.get("department"), 80),
                "project_count": int(_number(row.get("project_count"))),
                "projects_per_owner": _number(row.get("projects_per_owner")),
                "saturation": _text(row.get("saturation"), 16),
            }
            for row in departments[:10]
        ],
        "project_codes": project_codes,
        "data_quality": data_quality,
        "source_table_counts": {name: len(_rows(tables, name)) for name in REPORT_TABLES},
    }
