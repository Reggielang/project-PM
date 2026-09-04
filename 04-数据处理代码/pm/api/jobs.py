"""Worker business flow: refresh dashboard data before generating reports."""
from __future__ import annotations

from dashboard import service as dashboard_service
from dingtalk import service as dingtalk_service
from gantt import service as gantt_service
from gantt import f7_export_service
from gantt import f7_task_sync
from reporting import service as report_service


def execute_job(job):
    """Execute one claimed job and return its compact result for task polling."""
    job_type = job["job_type"]
    if job_type == "REFRESH":
        return {"refresh": dashboard_service.refresh_dashboard()}
    if job_type == "REPORT":
        # This call is deliberately first: if source refresh fails, the report
        # call is skipped and the worker records the job as FAILED.
        refresh_result = dashboard_service.refresh_dashboard()
        report = report_service.generate_project_report(
            job["period"], dry_run=bool(job["dry_run"])
        )
        return {
            "refresh": refresh_result,
            "reportId": report["report_id"],
            "reportStatus": report["status"],
        }
    if job_type == "GANTT":
        return {
            "gantt": gantt_service.generate_f7_gantt_charts(
                job["job_id"], project_code=job.get("project_code")
            )
        }
    if job_type == "F7_EXPORT":
        return {
            "f7Export": f7_export_service.generate_f7_export(
                job["job_id"], project_code=job.get("project_code")
            )
        }
    if job_type == "F7_EXPORT_PUSH":
        export = f7_export_service.generate_f7_export(
            job["job_id"], project_code=job.get("project_code")
        )
        return {
            "f7Export": export,
            "delivery": dingtalk_service.deliver_f7_export(
                job["job_id"], export=export,
                recipient_user_id=job.get("requested_by_user_id"),
            ),
        }
    if job_type == "F7_TASK_SYNC":
        return {
            "f7TaskSync": f7_task_sync.sync_f7_task_job(
                job["source_instance_id"], job.get("source_event") or "edited"
            )
        }
    if job_type == "F7_TASK_BACKFILL":
        return {"f7TaskBackfill": f7_task_sync.sync_all_current_f7_tasks()}
    if job_type == "REPORT_PUSH":
        # Report delivery owns a distinct audience and never generates F7 charts.
        refresh_result = dashboard_service.refresh_dashboard()
        report = report_service.generate_project_report(
            job["period"], dry_run=bool(job["dry_run"])
        )
        return {
            "refresh": refresh_result,
            "reportId": report["report_id"],
            "reportStatus": report["status"],
            "delivery": dingtalk_service.deliver_report(job["job_id"], report=report),
        }
    if job_type == "GANTT_PUSH":
        # Gantt delivery owns a separate audience and does not call KIMI.
        gantt = gantt_service.generate_f7_gantt_charts(
            job["job_id"], project_code=job.get("project_code")
        )
        return {
            "gantt": gantt,
            "delivery": dingtalk_service.deliver_gantt(job["job_id"], gantt=gantt),
        }
    if job_type == "GANTT_EXPORT_PUSH":
        # A DingTalk command: build one project's chart and send it only to the
        # sender, never to the configured Gantt broadcast audience.
        gantt = gantt_service.generate_f7_gantt_charts(
            job["job_id"], project_code=job.get("project_code")
        )
        return {
            "gantt": gantt,
            "delivery": dingtalk_service.deliver_gantt_export(
                job["job_id"], gantt=gantt,
                recipient_user_id=job.get("requested_by_user_id"),
            ),
        }
    if job_type == "DINGTALK_RETRY":
        return dingtalk_service.retry_delivery(job["source_job_id"])
    raise ValueError(f"Unsupported job type: {job_type}")
