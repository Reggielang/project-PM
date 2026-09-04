"""API-key protected job queue, Gantt, F7, and delivery read routes."""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status

from api.auth import require_api_key
from api.deps import (
    _delivery_summary,
    _gantt_job,
    _normalize_project_code,
    _to_iso,
    _validate_idempotency_key,
)
from api.schemas import (
    F7ExportRequest,
    F7TaskBackfillRequest,
    F7TaskSyncRequest,
    GanttRequest,
    JobAccepted,
    ReportRequest,
)
from dashboard.snapshot import build_snapshot_rows
from db import engine
from gantt.f7_export import _validate_project_code

router = APIRouter()
LOGGER = logging.getLogger(__name__)


@router.post(
    "/api/v1/dashboard/refresh",
    response_model=JobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
def queue_refresh(idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    """Queue a durable dashboard refresh without executing external calls in HTTP."""
    job, _created = engine.create_api_job(
        job_type="REFRESH", idempotency_key=_validate_idempotency_key(idempotency_key)
    )
    return {"job_id": job["job_id"], "status": job["status"]}


@router.get(
    "/api/v1/dashboard/snapshot/rows",
    dependencies=[Depends(require_api_key)],
)
def get_dashboard_snapshot_rows():
    """Return the latest calculated dashboard tables as one YiDa-sync payload."""
    served_at = datetime.now().astimezone().isoformat()
    try:
        tables = engine.fetch_dashboard_snapshot_tables()
        rows = build_snapshot_rows(tables, served_at)
    except Exception as exc:
        LOGGER.error(
            "dashboard_snapshot_unavailable error_type=%s", type(exc).__name__
        )
        raise HTTPException(
            status_code=503, detail="Dashboard snapshot is unavailable."
        ) from exc
    return {"schemaVersion": 1, "servedAt": served_at, "rows": rows}


@router.post(
    "/api/v1/reports",
    response_model=JobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
def queue_report(
    payload: ReportRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Queue the required refresh-then-report pipeline as a single durable job."""
    job, _created = engine.create_api_job(
        job_type="REPORT",
        period=payload.period,
        dry_run=payload.dry_run,
        idempotency_key=_validate_idempotency_key(idempotency_key),
    )
    return {"job_id": job["job_id"], "status": job["status"]}


@router.post(
    "/api/v1/gantt-charts",
    response_model=JobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
def queue_gantt_chart(
    payload: GanttRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Queue all F7 projects or the optional projectCode; worker persists PNGs in MySQL."""
    job, _created = engine.create_api_job(
        job_type="GANTT",
        project_code=_normalize_project_code(payload.project_code if payload else None),
        idempotency_key=_validate_idempotency_key(idempotency_key),
    )
    return {"job_id": job["job_id"], "status": job["status"]}


@router.post(
    "/api/v1/f7/exports",
    response_model=JobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
def queue_f7_export(
    payload: F7ExportRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Queue one specified F7 project export; all-project export is rejected."""
    try:
        project_code = _validate_project_code(payload.project_code)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    job, _created = engine.create_api_job(
        job_type="F7_EXPORT",
        project_code=project_code,
        idempotency_key=_validate_idempotency_key(idempotency_key),
    )
    return {"job_id": job["job_id"], "status": job["status"]}


@router.post(
    "/api/v1/yida/f7-task-sync",
    status_code=status.HTTP_410_GONE,
    dependencies=[Depends(require_api_key)],
)
def queue_f7_task_sync(payload: F7TaskSyncRequest):
    """Reject the retired YiDa event-flow trigger.

    F7-to-F8 reconciliation is now owned by the standalone ``f7-sync``
    container. Keeping this route as an explicit 410 prevents old YiDa event
    flows from silently creating duplicate writes after deployment.
    """
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="F7 event sync is retired; use the scheduled f7-sync service "
        "or the confirmed backfill endpoint.",
    )


@router.post(
    "/api/v1/yida/f7-task-sync/backfill",
    response_model=JobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
def queue_f7_task_backfill(
    payload: F7TaskBackfillRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Queue the controlled one-time backfill from the released F7 form to F8."""
    if not payload.confirm:
        raise HTTPException(
            status_code=422,
            detail="confirm must be true to start F7 task backfill.",
        )
    job, _created = engine.create_api_job(
        job_type="F7_TASK_BACKFILL",
        idempotency_key=_validate_idempotency_key(idempotency_key),
    )
    return {"job_id": job["job_id"], "status": job["status"]}


@router.post(
    "/api/v1/dingtalk/reports",
    response_model=JobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
def queue_dingtalk_report(
    payload: ReportRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Queue refresh → AI report → configured report-recipient delivery only."""
    job, _created = engine.create_api_job(
        job_type="REPORT_PUSH",
        period=payload.period,
        dry_run=payload.dry_run,
        idempotency_key=_validate_idempotency_key(idempotency_key),
    )
    return {"job_id": job["job_id"], "status": job["status"]}


@router.post(
    "/api/v1/dingtalk/gantt-charts",
    response_model=JobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
def queue_dingtalk_gantt(
    payload: GanttRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Queue F7 rendering and delivery only to configured Gantt recipients."""
    job, _created = engine.create_api_job(
        job_type="GANTT_PUSH",
        project_code=_normalize_project_code(payload.project_code if payload else None),
        idempotency_key=_validate_idempotency_key(idempotency_key),
    )
    return {"job_id": job["job_id"], "status": job["status"]}


@router.get("/api/v1/jobs/{job_id}", dependencies=[Depends(require_api_key)])
def get_job(job_id: str):
    """Poll a job; expose only the vetted, caller-safe failure reason, if any.

    ``error_message`` is written solely by the worker: either the fixed generic
    string for unexpected exceptions or a ``JobInputError`` message that repeats
    only the caller's own input, so returning it leaks no source-system detail.
    """
    job = engine.get_api_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    response = {
        "jobId": job["job_id"],
        "jobType": job["job_type"],
        "status": job["status"],
        "period": job["period"],
        "dryRun": bool(job["dry_run"]),
        "reportId": job["report_id"],
        "projectCode": job.get("project_code"),
        "sourceJobId": job.get("source_job_id"),
        "errorMessage": job.get("error_message"),
        "createdAt": _to_iso(job["created_at"]),
        "startedAt": _to_iso(job["started_at"]),
        "completedAt": _to_iso(job["completed_at"]),
    }
    if job.get("job_type") in {"F7_EXPORT", "F7_EXPORT_PUSH"} and job.get("status") == "SUCCEEDED":
        try:
            export_result = json.loads(job.get("result_json") or "{}").get("f7Export")
        except (TypeError, json.JSONDecodeError):
            export_result = None
        if isinstance(export_result, dict):
            response["f7Export"] = export_result
    return response


@router.get("/api/v1/f7/exports/{job_id}/file", dependencies=[Depends(require_api_key)])
def download_f7_export(job_id: str):
    """Return the persisted Excel only after the requested export job succeeds."""
    job = engine.get_api_job(job_id)
    if job is None or job.get("job_type") != "F7_EXPORT":
        raise HTTPException(status_code=404, detail="F7 export job not found.")
    if job.get("status") != "SUCCEEDED":
        raise HTTPException(status_code=409, detail="F7 export is not ready.")
    try:
        result = json.loads(job.get("result_json") or "{}").get("f7Export")
    except (TypeError, json.JSONDecodeError):
        result = None
    artifact_id = result.get("artifactId") if isinstance(result, dict) else None
    artifact = engine.fetch_f7_export_artifact(artifact_id) if artifact_id else None
    if artifact is None:
        raise HTTPException(status_code=404, detail="F7 export artifact not found.")
    data = artifact.get("xlsx_blob")
    if not isinstance(data, bytes) or hashlib.sha256(data).hexdigest() != artifact.get("xlsx_sha256"):
        raise HTTPException(status_code=500, detail="F7 export artifact integrity check failed.")
    file_name = str(artifact.get("file_name") or "F7-export.xlsx")
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="F7-export.xlsx"; filename*=UTF-8\'\'{quote(file_name, safe="")}'},
    )


@router.post(
    "/api/v1/dingtalk/deliveries/{job_id}/retry",
    response_model=JobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
def retry_dingtalk_delivery(
    job_id: str,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Retry only FAILED rows for one report or Gantt delivery job."""
    source = engine.get_api_job(job_id)
    if source is None or source["job_type"] not in {"REPORT_PUSH", "GANTT_PUSH"}:
        raise HTTPException(status_code=404, detail="DingTalk delivery not found.")
    job, _created = engine.create_api_job(
        job_type="DINGTALK_RETRY",
        source_job_id=job_id,
        idempotency_key=_validate_idempotency_key(idempotency_key),
    )
    return {"job_id": job["job_id"], "status": job["status"]}


@router.get("/api/v1/dingtalk/deliveries/{job_id}", dependencies=[Depends(require_api_key)])
def get_dingtalk_delivery(job_id: str):
    """Return one delivery job and safe aggregate status without exposing recipients or message keys."""
    job = engine.get_api_job(job_id)
    if job is None or job["job_type"] not in {"REPORT_PUSH", "GANTT_PUSH", "F7_EXPORT_PUSH", "DINGTALK_RETRY"}:
        raise HTTPException(status_code=404, detail="DingTalk delivery not found.")
    source_job_id = job["job_id"] if job["job_type"] != "DINGTALK_RETRY" else job.get("source_job_id")
    source = engine.get_api_job(source_job_id) if source_job_id and source_job_id != job["job_id"] else job
    return {
        "jobId": job["job_id"],
        "jobType": job["job_type"],
        "status": job["status"],
        "sourceJobId": source_job_id,
        "reportId": source.get("report_id") if source else None,
        "createdAt": _to_iso(job["created_at"]),
        "startedAt": _to_iso(job["started_at"]),
        "completedAt": _to_iso(job["completed_at"]),
        "delivery": _delivery_summary(source_job_id) if source_job_id else None,
    }


@router.get("/api/v1/gantt-charts/{job_id}", dependencies=[Depends(require_api_key)])
def get_gantt_chart_job(job_id: str):
    """Return a Gantt job state and safe image links without exposing server paths."""
    job, result = _gantt_job(job_id)
    response = {
        "jobId": job["job_id"],
        "status": job["status"],
        "projectCode": job.get("project_code"),
        "errorMessage": job.get("error_message"),
        "createdAt": _to_iso(job["created_at"]),
        "startedAt": _to_iso(job["started_at"]),
        "completedAt": _to_iso(job["completed_at"]),
    }
    if result is None:
        return response
    response.update({
        "sourceFormUuid": result["sourceFormUuid"],
        "chartCount": result["chartCount"],
        "skippedRowCount": result["skippedRowCount"],
        "charts": [
            {
                "chartId": chart["chartId"],
                "projectName": chart["projectName"],
                "taskCount": chart["taskCount"],
                "imageUrl": f"/api/v1/gantt-charts/{job_id}/images/{chart['chartId']}",
            }
            for chart in result["charts"]
        ],
    })
    return response


@router.get("/api/v1/gantt-charts/{job_id}/images/{chart_id}", dependencies=[Depends(require_api_key)])
def get_gantt_chart_image(job_id: str, chart_id: str):
    """Read a completed job's PNG directly from MySQL after ownership validation."""
    job, result = _gantt_job(job_id)
    if result is None:
        raise HTTPException(status_code=409, detail="Gantt chart job is not completed.")
    artifact = engine.fetch_gantt_chart_artifact(chart_id)
    if artifact is None or artifact["job_id"] != job_id:
        raise HTTPException(status_code=404, detail="Gantt chart image not found.")
    if hashlib.sha256(artifact["image_png"]).hexdigest() != artifact["image_sha256"]:
        raise HTTPException(status_code=500, detail="Gantt chart image integrity check failed.")
    return Response(
        content=artifact["image_png"],
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="{chart_id}.png"'},
    )


@router.get("/api/v1/reports/{report_id}", dependencies=[Depends(require_api_key)])
def get_report(report_id: str):
    """Return final report content while keeping the raw source snapshot internal."""
    record = engine.fetch_ai_report_run(report_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    try:
        report = json.loads(record["report_json"])
    except (TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=500, detail="Report record is invalid.")
    return {
        "reportId": record["report_id"],
        "period": record["period"],
        "status": record["status"],
        "dataAsOf": record["data_as_of"],
        "modelName": record["model_name"],
        "createdAt": _to_iso(record["created_at"]),
        "markdown": record["report_markdown"],
        "insights": report.get("insights", {}),
        "dingtalkPayload": report.get("dingtalk_payload", {}),
    }
