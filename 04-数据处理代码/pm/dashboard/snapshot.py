"""Convert dashboard metric tables into rows suitable for YiDa local sync."""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal


# Each key is the stable identity of one row in its dashboard table.
SNAPSHOT_KEY_COLUMNS = {
    "kpi_overview": ("id",),
    "v1_stage_dist": ("project_stage",),
    "v1_raw_stage_dist": ("raw_material_stage",),
    "v1_type_dist": ("project_type",),
    "v1_category_top10": ("product_category",),
    "v2_yearly_target": ("year", "stage"),
    "v2_lag_list": ("project_code", "stage"),
    "v2_s_curve": ("date",),
    "v2_heatmap": ("project_code", "stage"),
    "v2_roll_forecast": ("project_code",),
    "v3_dept": ("department",),
    "v3_project_team": ("project_code",),
    "v4_cost": ("project_code",),
    "v4_cost_yearly": ("year",),
    "v_alert": ("project_code", "alert_type"),
}


def _json_value(value):
    """Return a JSON-safe scalar without leaking database-specific types."""
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def build_snapshot_rows(tables, snapshot_time):
    """Flatten metric rows into stable key/value records for a YiDa local table."""
    result = []
    for dataset, records in tables.items():
        key_columns = SNAPSHOT_KEY_COLUMNS.get(dataset)
        if key_columns is None:
            raise ValueError(f"Unsupported dashboard snapshot table: {dataset}")
        for record in records:
            record_key = json.dumps(
                [_json_value(record.get(column)) for column in key_columns],
                ensure_ascii=False,
                separators=(",", ":"),
            )
            for metric, raw_value in record.items():
                if metric in key_columns:
                    continue
                value = _json_value(raw_value)
                result.append(
                    {
                        "snapshotKey": f"{dataset}:{record_key}:{metric}",
                        "snapshotTime": snapshot_time,
                        "dataset": dataset,
                        "recordKey": record_key,
                        "metric": metric,
                        "value": value,
                        "text": "" if value is None else str(value),
                    }
                )
    return result
