"""Worker business flow: refresh dashboard data before generating reports."""
from __future__ import annotations

from dashboard import service as dashboard_service
from gantt import service as gantt_service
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
    raise ValueError(f"Unsupported job type: {job_type}")
