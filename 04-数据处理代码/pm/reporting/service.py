"""Orchestrate dashboard reads, KIMI analysis, rendering, and audit storage."""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from config import KIMI
from db import engine
from reporting.kimi import KimiRequestError, ReportValidationError, generate_kimi_insights
from reporting.render import build_dingtalk_payload, fallback_insights, render_markdown
from reporting.snapshot import REPORT_TABLES, build_report_snapshot


def generate_project_report(period: str, *, dry_run: bool = False) -> dict[str, Any]:
    """Return a JSON-ready report; model failures degrade to deterministic content."""
    engine.init_db(verbose=False)
    snapshot = build_report_snapshot(
        engine.fetch_dashboard_tables(REPORT_TABLES), period=period
    )
    status = "ok"
    error_message = None
    if dry_run:
        status = "preview"
        insights = fallback_insights(snapshot)
    else:
        try:
            insights = generate_kimi_insights(snapshot)
        except (KimiRequestError, ReportValidationError):
            status = "fallback"
            error_message = "KIMI analysis was unavailable or failed output validation."
            insights = fallback_insights(snapshot)

    markdown = render_markdown(snapshot, insights)
    result = {
        "report_id": str(uuid4()),
        "status": status,
        "period": period,
        "snapshot": snapshot,
        "insights": insights,
        "markdown": markdown,
        "dingtalk_payload": build_dingtalk_payload(markdown, period),
    }
    engine.save_ai_report_run({
        "report_id": result["report_id"],
        "period": period,
        "status": status,
        "data_as_of": snapshot["data_as_of"],
        "model_name": KIMI["model"] if status == "ok" else None,
        "snapshot_json": json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")),
        "report_json": json.dumps(result, ensure_ascii=False, separators=(",", ":")),
        "report_markdown": markdown,
        "error_message": error_message,
    })
    return result
