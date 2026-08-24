"""Authenticated FastAPI interface for dashboard refresh and AI report jobs."""
from __future__ import annotations

import json
import hashlib
import logging
import time
from datetime import datetime
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from api.auth import require_api_key
from db import engine

app = FastAPI(title="PM Dashboard API", version="1.0.0", docs_url=None, redoc_url=None)
LOGGER = logging.getLogger(__name__)


class ReportRequest(BaseModel):
    """Only the requested report period and preview flag are caller-controlled."""

    model_config = ConfigDict(populate_by_name=True)

    period: str = Field(pattern="^(weekly|monthly)$")
    dry_run: bool = Field(default=False, alias="dryRun")


class GanttRequest(BaseModel):
    """Optional project filter for an F7 Gantt generation job."""

    model_config = ConfigDict(populate_by_name=True)

    project_code: str | None = Field(default=None, alias="projectCode", min_length=1, max_length=100)


class JobAccepted(BaseModel):
    """Response returned immediately after a durable queue write."""

    job_id: str = Field(serialization_alias="jobId")
    status: str


def _validate_idempotency_key(idempotency_key: str | None):
    """Keep database keys bounded and ignore whitespace-only retry identifiers."""
    if idempotency_key is None:
        return None
    key = idempotency_key.strip()
    if not key:
        return None
    if len(key) > 100:
        raise HTTPException(status_code=422, detail="Idempotency-Key is too long.")
    return key


def _normalize_project_code(project_code: str | None):
    """Require a nonblank F7 linked-project code when the caller supplies a filter."""
    if project_code is None:
        return None
    code = project_code.strip()
    if not code:
        raise HTTPException(status_code=422, detail="projectCode must not be blank.")
    return code


def _to_iso(value):
    """Convert database timestamps while preserving null values in HTTP responses."""
    return value.isoformat() if isinstance(value, datetime) else value


def _gantt_job(job_id: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Return one Gantt job and its worker result only after successful rendering."""
    job = engine.get_api_job(job_id)
    if job is None or job["job_type"] not in {"GANTT", "GANTT_PUSH"}:
        raise HTTPException(status_code=404, detail="Gantt chart job not found.")
    if job["status"] != "SUCCEEDED":
        return job, None
    try:
        result = json.loads(job["result_json"]) ["gantt"]
    except (KeyError, TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=500, detail="Gantt chart job result is invalid.")
    if not isinstance(result, dict):
        raise HTTPException(status_code=500, detail="Gantt chart job result is invalid.")
    return job, result


def _delivery_summary(job_id: str) -> dict[str, int | str]:
    """Return a safe aggregate without exposing recipient IDs or provider correlation keys."""
    records = engine.fetch_dingtalk_delivery_logs(job_id)
    counts = {name: sum(row["status"] == name for row in records) for name in ("SENT", "FAILED", "SENDING")}
    total = len(records)
    if total == 0:
        delivery_status = "EMPTY"
    elif counts["SENT"] == total:
        delivery_status = "SENT"
    elif counts["SENT"]:
        delivery_status = "PARTIAL"
    elif counts["SENDING"]:
        delivery_status = "UNKNOWN"
    else:
        delivery_status = "FAILED"
    return {
        "status": delivery_status,
        "total": total,
        "sent": counts["SENT"],
        "failed": counts["FAILED"],
        "unknown": counts["SENDING"],
    }


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    """Return a correlation ID without logging credentials or request content."""
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    started = time.perf_counter()
    response: Response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    LOGGER.info(
        "request_complete request_id=%s method=%s path=%s status=%s duration_ms=%d",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        (time.perf_counter() - started) * 1000,
    )
    return response


@app.get("/healthz")
def healthz():
    """Liveness endpoint: no database or authentication dependency."""
    return {"status": "ok"}


@app.get("/readyz")
def readyz():
    """Readiness endpoint: verify API configuration and MySQL connectivity."""
    from config import API_KEY

    if not API_KEY:
        raise HTTPException(status_code=503, detail="Service is not ready.")
    try:
        conn = engine.get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        finally:
            conn.close()
    except Exception:
        raise HTTPException(status_code=503, detail="Service is not ready.")
    return {"status": "ready"}


@app.post(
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


@app.post(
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


@app.post(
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


@app.post(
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


@app.post(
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


@app.get("/api/v1/jobs/{job_id}", dependencies=[Depends(require_api_key)])
def get_job(job_id: str):
    """Poll a job without exposing internal failure details or raw task metadata."""
    job = engine.get_api_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return {
        "jobId": job["job_id"],
        "jobType": job["job_type"],
        "status": job["status"],
        "period": job["period"],
        "dryRun": bool(job["dry_run"]),
        "reportId": job["report_id"],
        "projectCode": job.get("project_code"),
        "sourceJobId": job.get("source_job_id"),
        "createdAt": _to_iso(job["created_at"]),
        "startedAt": _to_iso(job["started_at"]),
        "completedAt": _to_iso(job["completed_at"]),
    }


@app.post(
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


@app.get("/api/v1/dingtalk/deliveries/{job_id}", dependencies=[Depends(require_api_key)])
def get_dingtalk_delivery(job_id: str):
    """Return one delivery job and safe aggregate status without exposing recipients or message keys."""
    job = engine.get_api_job(job_id)
    if job is None or job["job_type"] not in {"REPORT_PUSH", "GANTT_PUSH", "DINGTALK_RETRY"}:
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


@app.get("/api/v1/gantt-charts/{job_id}", dependencies=[Depends(require_api_key)])
def get_gantt_chart_job(job_id: str):
    """Return a Gantt job state and safe image links without exposing server paths."""
    job, result = _gantt_job(job_id)
    response = {
        "jobId": job["job_id"],
        "status": job["status"],
        "projectCode": job.get("project_code"),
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


@app.get("/api/v1/gantt-charts/{job_id}/images/{chart_id}", dependencies=[Depends(require_api_key)])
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


@app.get("/api/v1/reports/{report_id}", dependencies=[Depends(require_api_key)])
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
