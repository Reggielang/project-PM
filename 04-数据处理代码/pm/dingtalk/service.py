"""Auditable delivery of persisted PM reports and F7 Gantt/report artifacts to DingTalk users."""
from __future__ import annotations

import hashlib
import logging
from collections import Counter
from io import BytesIO
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile

from config import DINGTALK_ROBOT
from db import engine
from dingtalk.recipients import RecipientRoutes, resolve_recipient_routes
from dingtalk.robot import DingTalkRobotClient, DingTalkRobotError
from errors import JobInputError

LOGGER = logging.getLogger(__name__)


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


def _gantt_html_zip(project_name: str, html_bytes: bytes) -> bytes:
    """Bundle the interactive HTML page for DingTalk's whitelisted file types.

    ``sampleFile`` accepts only xlsx/pdf/zip/rar/doc/docx, so the self-contained
    page is zipped; recipients extract it and open the HTML directly.
    """
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr(f"{project_name}-甘特图.html", html_bytes)
    return buffer.getvalue()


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
            html_blob = artifact.get("html_blob")
            if not isinstance(html_blob, bytes) or hashlib.sha256(html_blob).hexdigest() != artifact.get("html_sha256"):
                raise DingTalkRobotError("Gantt chart artifact integrity check failed.")
            process_key = client.send_file(
                f"{artifact['project_name']}-甘特图.zip",
                _gantt_html_zip(artifact["project_name"], html_blob),
                recipients=recipient,
                file_type="zip",
            )
        elif record["delivery_type"] == "F7_EXPORT":
            artifact = engine.fetch_f7_export_artifact(record["artifact_key"])
            if artifact is None:
                raise DingTalkRobotError("F7 export artifact is unavailable.")
            xlsx_blob = artifact.get("xlsx_blob")
            if not isinstance(xlsx_blob, bytes) or hashlib.sha256(xlsx_blob).hexdigest() != artifact.get("xlsx_sha256"):
                raise DingTalkRobotError("F7 export artifact integrity check failed.")
            process_key = client.send_file(
                str(artifact.get("file_name") or "F7-export.xlsx"),
                xlsx_blob,
                recipients=recipient,
            )
        elif record["delivery_type"] == "F7_EXPORT_NOTICE":
            process_key = client.send_markdown(report_title, report_markdown, recipients=recipient)
        else:
            raise DingTalkRobotError("Unsupported DingTalk delivery type.")
    except DingTalkRobotError as exc:
        LOGGER.warning(
            "dingtalk_delivery_failed delivery_id=%s delivery_type=%s reason=%s",
            record["delivery_id"], record["delivery_type"], exc,
        )
        engine.mark_dingtalk_delivery_failed(record["delivery_id"], str(exc))
    except Exception:
        # Do not preserve provider payloads, network details, or credentials in the audit table.
        LOGGER.warning(
            "dingtalk_delivery_failed delivery_id=%s delivery_type=%s reason=unexpected_error",
            record["delivery_id"], record["delivery_type"],
        )
        engine.mark_dingtalk_delivery_failed(record["delivery_id"], "DingTalk delivery failed.")
    else:
        engine.mark_dingtalk_delivery_sent(record["delivery_id"], process_key)


def _new_client(recipients: tuple[str, ...]) -> DingTalkRobotClient:
    """Create a robot client; each audited row supplies its own recipient at send time."""
    settings = dict(DINGTALK_ROBOT)
    settings["recipient_user_ids"] = recipients
    return DingTalkRobotClient(settings)


def deliver_report(job_id: str, *, report: dict[str, Any]) -> dict[str, Any]:
    """Send a weekly or monthly AI report to its independent YiDa audience."""
    report_id = str(report.get("report_id") or "")
    markdown = str(report.get("markdown") or "")
    period = str(report.get("period") or "")
    if not report_id or not markdown or period not in {"weekly", "monthly"}:
        raise ValueError("Publication report result is invalid.")
    routes = resolve_recipient_routes()
    recipients = (
        routes.monthly_report_recipient_user_ids
        if period == "monthly"
        else routes.report_recipient_user_ids
    )
    client = _new_client(recipients)
    if not client.recipients:
        raise DingTalkRobotError("DingTalk report recipients are not configured in YiDa.")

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
    """Send each F7 interactive HTML Gantt file only to its project's YiDa recipients."""
    routes = resolve_recipient_routes()
    client = _new_client(())
    prepared: list[dict[str, Any]] = []
    skipped_projects: list[str] = []
    for chart in gantt.get("charts") or []:
        chart_id = str(chart.get("chartId") or "")
        project_name = str(chart.get("projectName") or "").strip()
        if not chart_id or not project_name:
            raise ValueError("Gantt publication result is invalid.")
        recipients = routes.gantt_recipient_user_ids_by_project.get(project_name, ())
        if not recipients:
            LOGGER.info("dingtalk_gantt_skipped chart_id=%s project=%s reason=no_recipient_route", chart_id, project_name)
            if project_name not in skipped_projects:
                skipped_projects.append(project_name)
            continue
        for recipient in recipients:
            prepared.append(engine.create_dingtalk_delivery_log(
                job_id=job_id,
                recipient_user_id=recipient,
                delivery_type="GANTT",
                artifact_key=chart_id,
            ))
    for record in prepared:
        _send_record(client, record, report_title="", report_markdown="")
    summary = _delivery_summary(job_id)
    if summary["status"] == "EMPTY":
        # Charts were generated but nothing reached anyone: the requested
        # project(s) have no configured '甘特图' recipient route. Fail loudly so
        # this stops recording a job_succeeded with an empty delivery. In
        # all-project mode any project that did resolve a route produced a
        # delivery row, so this only triggers when nobody was reachable at all.
        detail = "、".join(skipped_projects) if skipped_projects else "（无可推送的甘特图）"
        raise JobInputError(
            f"甘特图已生成但未送达：项目「{detail}」在钉钉推送名单中没有配置"
            "「甘特图」类型的收件人。请在“后台推送人ID”表单为该项目添加甘特图收件人后重试。"
        )
    return summary


def deliver_gantt_export(
    job_id: str, *, gantt: dict[str, Any], recipient_user_id: str | None
) -> dict[str, Any]:
    """Send one commanded project's interactive HTML Gantt only to the sender.

    Unlike ``deliver_gantt`` (which fans a batch out to the configured audience),
    this replies to the person who issued the DingTalk command, mirroring the F7
    export command. The chart is delivered as a zip wrapping the HTML page.
    """
    recipient = str(recipient_user_id or "").strip()
    if not recipient:
        raise ValueError("Gantt export delivery result is invalid.")
    client = _new_client(())
    prepared: list[dict[str, Any]] = []
    for chart in gantt.get("charts") or []:
        chart_id = str(chart.get("chartId") or "")
        project_name = str(chart.get("projectName") or "").strip()
        if not chart_id or not project_name:
            raise ValueError("Gantt export result is invalid.")
        prepared.append(engine.create_dingtalk_delivery_log(
            job_id=job_id,
            recipient_user_id=recipient,
            delivery_type="GANTT",
            artifact_key=chart_id,
        ))
    for record in prepared:
        _send_record(client, record, report_title="", report_markdown="")
    return _delivery_summary(job_id)


def deliver_gantt_export_failure(job_id: str, *, recipient_user_id: str | None) -> dict[str, Any]:
    """Tell the command sender that a queued Gantt export could not complete."""
    recipient = str(recipient_user_id or "").strip()
    if not recipient:
        raise ValueError("Gantt export failure recipient is missing.")
    client = _new_client(())
    record = engine.create_dingtalk_delivery_log(
        job_id=job_id,
        recipient_user_id=recipient,
        delivery_type="F7_EXPORT_NOTICE",
        artifact_key=job_id,
    )
    _send_record(
        client,
        record,
        report_title="甘特图导出未完成",
        report_markdown=(
            "甘特图导出未完成。\n"
            "请确认“关联项目”与 F7 表单中已保存的值完全一致，且该项目已保存任务进度数据；"
            "如仍失败，请将任务编号提供给管理员。\n"
            f"任务编号：{job_id}"
        ),
    )
    return _delivery_summary(job_id)


def deliver_f7_export(
    job_id: str, *, export: dict[str, Any], recipient_user_id: str | None
) -> dict[str, Any]:
    """Send one persisted F7 workbook only to the command sender."""
    recipient = str(recipient_user_id or "").strip()
    artifact_id = str(export.get("artifactId") or "").strip()
    project_code = str(export.get("projectCode") or "").strip()
    if not recipient or not artifact_id or not project_code:
        raise ValueError("F7 export delivery result is invalid.")
    client = _new_client(())
    record = engine.create_dingtalk_delivery_log(
        job_id=job_id,
        recipient_user_id=recipient,
        delivery_type="F7_EXPORT",
        artifact_key=artifact_id,
    )
    _send_record(client, record, report_title="", report_markdown="")
    return _delivery_summary(job_id)


def deliver_f7_export_failure(job_id: str, *, recipient_user_id: str | None) -> dict[str, Any]:
    """Tell the command sender that a queued F7 export could not complete."""
    recipient = str(recipient_user_id or "").strip()
    if not recipient:
        raise ValueError("F7 export failure recipient is missing.")
    client = _new_client(())
    record = engine.create_dingtalk_delivery_log(
        job_id=job_id,
        recipient_user_id=recipient,
        delivery_type="F7_EXPORT_NOTICE",
        artifact_key=job_id,
    )
    _send_record(
        client,
        record,
        report_title="F7导出未完成",
        report_markdown=(
            "F7 导出未完成。\n"
            "请确认“关联项目”与 F7 表单中已保存的值完全一致，且该项目已保存任务子表数据；"
            "如仍失败，请将任务编号提供给管理员。\n"
            f"任务编号：{job_id}"
        ),
    )
    return _delivery_summary(job_id)


def retry_delivery(source_job_id: str) -> dict[str, Any]:
    """Retry only explicitly FAILED rows; uncertain in-flight sends deliberately require review."""
    source = engine.get_api_job(source_job_id)
    if source is None or source["job_type"] not in {"REPORT_PUSH", "GANTT_PUSH"} or source["status"] != "SUCCEEDED":
        raise ValueError("Source delivery is not available for retry.")
    routes = resolve_recipient_routes()
    client = _new_client(())
    report = None
    report_id = str(source.get("report_id") or "")
    if source["job_type"] == "REPORT_PUSH":
        report = engine.fetch_ai_report_run(report_id)
        if report is None or not report.get("report_markdown"):
            raise ValueError("Source report delivery is unavailable.")
    failed = [row for row in engine.fetch_dingtalk_delivery_logs(source_job_id) if row["status"] == "FAILED"]
    for record in failed:
        if source["job_type"] == "REPORT_PUSH":
            recipients = (
                routes.monthly_report_recipient_user_ids
                if str(report.get("period") or "") == "monthly"
                else routes.report_recipient_user_ids
            )
        else:
            artifact = engine.fetch_gantt_chart_artifact(record["artifact_key"])
            project_name = str((artifact or {}).get("project_name") or "").strip()
            recipients = routes.gantt_recipient_user_ids_by_project.get(project_name, ())
        if record["recipient_user_id"] not in recipients:
            engine.mark_dingtalk_delivery_failed(
                record["delivery_id"], "Recipient is no longer configured for this YiDa delivery route."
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
