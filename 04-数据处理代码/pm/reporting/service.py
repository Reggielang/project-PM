"""Orchestrate dashboard reads, KIMI analysis, rendering, and audit storage."""
from __future__ import annotations

import json
import logging
from typing import Any
from uuid import uuid4

from config import KIMI
from db import engine
from reporting.kimi import KimiRequestError, ReportValidationError, generate_kimi_insights
from reporting.render import build_dingtalk_payload, fallback_insights, render_markdown
from reporting.snapshot import REPORT_TABLES, build_report_snapshot

LOGGER = logging.getLogger(__name__)


def _kimi_failure_message(error: Exception) -> str:
    """Return a safe, field-level diagnostic without retaining model output."""
    if isinstance(error, ReportValidationError):
        return f"KIMI response validation failed: {error}"
    return f"KIMI request failed: {type(error).__name__}"


def generate_project_report(period: str, *, dry_run: bool = False) -> dict[str, Any]:
    """生成并审计一份报告；模型失败时降级为确定性内容，仍可被自动化消费。"""
    # 每次生成前执行幂等建表/补列，支持在已有数据库上直接升级审计字段。
    engine.init_db(verbose=False)
    snapshot = build_report_snapshot(
        engine.fetch_dashboard_tables(REPORT_TABLES), period=period
    )
    report_id = str(uuid4())
    status = "ok"
    error_message = None
    if dry_run:
        # 预览模式不访问模型，便于先验证快照、排版和自动化接收方。
        status = "preview"
        insights = fallback_insights(snapshot)
    else:
        try:
            insights = generate_kimi_insights(snapshot)
        except (KimiRequestError, ReportValidationError) as error:
            # 模型网络异常或输出不合约时，不阻断领导看板的定期推送。
            status = "fallback"
            error_message = _kimi_failure_message(error)
            LOGGER.warning(
                "kimi_fallback report_id=%s period=%s detail=%s",
                report_id,
                period,
                error_message,
            )
            insights = fallback_insights(snapshot)

    markdown = render_markdown(snapshot, insights)
    result = {
        "report_id": report_id,
        "status": status,
        "period": period,
        "snapshot": snapshot,
        "insights": insights,
        "markdown": markdown,
        "dingtalk_payload": build_dingtalk_payload(markdown, period),
    }
    # 审计中分别保存事实快照、机器可读结果和最终正文，便于复盘每次生成。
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
