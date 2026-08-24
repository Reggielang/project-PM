"""Auditable delivery of persisted PM reports and F7 PNG artifacts to DingTalk users."""
from __future__ import annotations

import hashlib
from collections import Counter
from typing import Any

from config import (
    DINGTALK_GANTT_RECIPIENT_USER_IDS,
    DINGTALK_REPORT_RECIPIENT_USER_IDS,
    DINGTALK_ROBOT,
)
from db import engine
from dingtalk.robot import DingTalkRobotClient, DingTalkRobotError


def _report_title(period: str) -> str:
    return "项目整体周报" if period == "weekly" else "项目整体月报"


def _delivery_summary(job_id: str) -> dict[str, Any]:
    """Expose counts and metadata, never the pushed report/image content itself."""
    records = engine.fetch_dingtalk_delivery_logs(job_id)
    counts = Counter(record["status"] for record in records)
    total = len(records)
    sent = counts["SENT"]
    failed = counts["FAILED"]
    unknown = counts["SENDING"]
    if total == 0:
        status = "EMPTY"
    elif sent == total:
        status = "SENT"
    elif sent:
        status = "PARTIAL"
    elif unknown:
        status = "UNKNOWN"
    else:
        status = "FAILED"
    return {
        "status": status,
        "total": total,
        "sent": sent,
        "failed": failed,
        "unknown": unknown,
    }


def _send_record(
    client: DingTalkRobotClient,
    record: dict[str, Any],
    *,
    report_title: str,
    report_markdown: str,
) -> None:
    """Attempt one prepared row exactly once; an interrupted SENDING row is not replayed blindly."""
    if record["status"] != "PENDING":
        return
    engine.begin_dingtalk_delivery(record["delivery_id"])
    try:
        recipient = (record["recipient_user_id"],)
        if record["delivery_type"] == "REPORT":
            process_key = client.send_markdown(report_title, report_markdown, recipients=recipient)
        elif record["delivery_type"] == "GANTT":
            artifact = engine.fetch_gantt_chart_artifact(record["artifact_key"])
            if artifact is None:
                raise DingTalkRobotError("Gantt chart artifact is unavailable.")
            if hashlib.sha256(artifact["image_png"]).hexdigest() != artifact["image_sha256"]:
                raise DingTalkRobotError("Gantt chart artifact integrity check failed.")
            process_key = client.send_png(
                f"gantt-{artifact['chart_id']}.png", artifact["image_png"], recipients=recipient
            )
        else:
            raise DingTalkRobotError("Unsupported DingTalk delivery type.")
    except DingTalkRobotError as exc:
        engine.mark_dingtalk_delivery_failed(record["delivery_id"], str(exc))
    except Exception:
        # Do not preserve provider payloads, network details, or credentials in the audit table.
        engine.mark_dingtalk_delivery_failed(record["delivery_id"], "DingTalk delivery failed.")
    else:
        engine.mark_dingtalk_delivery_sent(record["delivery_id"], process_key)


def _new_client(recipients: tuple[str, ...]) -> DingTalkRobotClient:
    """Bind a client to one configured delivery audience without mixing report and Gantt users."""
    settings = dict(DINGTALK_ROBOT)
    settings["recipient_user_ids"] = recipients
    return DingTalkRobotClient(settings)


def deliver_report(job_id: str, *, report: dict[str, Any]) -> dict[str, Any]:
    """Send only the AI report to the configured report recipients."""
    client = _new_client(DINGTALK_REPORT_RECIPIENT_USER_IDS)
    if not client.recipients:
        raise DingTalkRobotError("DingTalk report recipients are not configured.")
    report_id = str(report.get("report_id") or "")
    markdown = str(report.get("markdown") or "")
    period = str(report.get("period") or "")
    if not report_id or not markdown or period not in {"weekly", "monthly"}:
        raise ValueError("Publication report result is invalid.")

    prepared: list[dict[str, Any]] = []
    for recipient in client.recipients:
        prepared.append(engine.create_dingtalk_delivery_log(
            job_id=job_id,
            recipient_user_id=recipient,
            delivery_type="REPORT",
            # The job ID remains stable when a worker is recovered; a newly
            # generated report ID must not turn the same intended message into
            # a second delivery row.
            artifact_key=job_id,
        ))
    for record in prepared:
        _send_record(client, record, report_title=_report_title(period), report_markdown=markdown)
    return _delivery_summary(job_id)


def deliver_gantt(job_id: str, *, gantt: dict[str, Any]) -> dict[str, Any]:
    """Send only the persisted F7 PNG artifacts to the configured Gantt recipients."""
    client = _new_client(DINGTALK_GANTT_RECIPIENT_USER_IDS)
    if not client.recipients:
        raise DingTalkRobotError("DingTalk Gantt recipients are not configured.")
    prepared: list[dict[str, Any]] = []
    for chart in gantt.get("charts") or []:
        chart_id = str(chart.get("chartId") or "")
        if not chart_id:
            raise ValueError("Gantt publication result is invalid.")
        for recipient in client.recipients:
            prepared.append(engine.create_dingtalk_delivery_log(
                job_id=job_id,
                recipient_user_id=recipient,
                delivery_type="GANTT",
                artifact_key=chart_id,
            ))
    for record in prepared:
        _send_record(client, record, report_title="", report_markdown="")
    return _delivery_summary(job_id)


def retry_delivery(source_job_id: str) -> dict[str, Any]:
    """Retry only explicitly FAILED rows; uncertain in-flight sends deliberately require review."""
    source = engine.get_api_job(source_job_id)
    if source is None or source["job_type"] not in {"REPORT_PUSH", "GANTT_PUSH"} or source["status"] != "SUCCEEDED":
        raise ValueError("Source delivery is not available for retry.")
    report = None
    report_id = str(source.get("report_id") or "")
    if source["job_type"] == "REPORT_PUSH":
        report = engine.fetch_ai_report_run(report_id)
        if report is None or not report.get("report_markdown"):
            raise ValueError("Source report delivery is unavailable.")
        recipients = DINGTALK_REPORT_RECIPIENT_USER_IDS
    else:
        recipients = DINGTALK_GANTT_RECIPIENT_USER_IDS
    client = _new_client(recipients)
    failed = [row for row in engine.fetch_dingtalk_delivery_logs(source_job_id) if row["status"] == "FAILED"]
    for record in failed:
        if record["recipient_user_id"] not in client.recipients:
            engine.mark_dingtalk_delivery_failed(
                record["delivery_id"], "Recipient is no longer configured for DingTalk delivery."
            )
            continue
        record = dict(record)
        record["status"] = "PENDING"
        _send_record(
            client,
            record,
            report_title=_report_title(str(report["period"])) if report else "",
            report_markdown=str(report["report_markdown"]) if report else "",
        )
    return {
        "sourceJobId": source_job_id,
        "reportId": report_id,
        "delivery": _delivery_summary(source_job_id),
    }
