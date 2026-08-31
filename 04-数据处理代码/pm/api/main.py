"""Authenticated FastAPI interface for dashboard refresh and AI report jobs."""
from __future__ import annotations

import json
import hashlib
import logging
import time
from datetime import datetime
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from api.auth import require_api_key
from db import engine
from dashboard.snapshot import build_snapshot_rows
from dashboard.web import render_dashboard_page
from gantt.f7_export import _validate_project_code
from pipeline.web import render_pipeline_page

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


class F7ExportRequest(BaseModel):
    """A bot/API export always names one project; there is no all-project request."""

    model_config = ConfigDict(populate_by_name=True)

    project_code: str = Field(alias="projectCode", min_length=1, max_length=100)


class F7TaskSyncRequest(BaseModel):
    """Payload mapped by YiDa form-event automation to the source instance."""

    model_config = ConfigDict(populate_by_name=True)

    form_instance_id: str = Field(alias="formInstanceId", min_length=1, max_length=200)
    event_type: str = Field(
        default="edited",
        alias="eventType",
        pattern="^(create|created|edit|edited|update|updated|delete|deleted|delete_success)$",
    )


class F7TaskBackfillRequest(BaseModel):
    """Explicit confirmation is required before a full F7-to-F8 materialization."""

    confirm: bool = False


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


@app.get("/dashboard/iframe-test", response_class=HTMLResponse, include_in_schema=False)
def dashboard_iframe_test():
    """Small public page used to verify that YiDa can load an iframe URL."""
    return HTMLResponse(
        content="""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PM驾驶舱 iFrame 测试页</title>
  <style>
    :root { color-scheme: light; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; }
    * { box-sizing: border-box; }
    body { margin: 0; min-height: 100vh; color: #172033; background: #f4f7fb; }
    main { max-width: 1120px; margin: 0 auto; padding: 28px 20px 40px; }
    .topbar { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 24px; }
    h1 { margin: 0; font-size: clamp(22px, 4vw, 32px); letter-spacing: -0.02em; }
    .status { display: inline-flex; align-items: center; gap: 8px; padding: 8px 12px; border: 1px solid #b7e4c7; border-radius: 999px; color: #1b6b3a; background: #ecfdf3; font-size: 14px; white-space: nowrap; }
    .dot { width: 8px; height: 8px; border-radius: 50%; background: #24a148; }
    .notice { padding: 16px 18px; border: 1px solid #d9e2f0; border-radius: 12px; background: #fff; color: #52627a; line-height: 1.6; }
    .grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin-top: 18px; }
    .card { padding: 20px; border: 1px solid #e0e7f0; border-radius: 14px; background: #fff; box-shadow: 0 8px 22px rgba(34, 58, 92, .05); }
    .label { color: #65748b; font-size: 14px; }
    .value { margin-top: 10px; color: #1464d2; font-size: 30px; font-weight: 700; }
    .panel { margin-top: 18px; padding: 20px; border: 1px solid #e0e7f0; border-radius: 14px; background: #fff; }
    .panel h2 { margin: 0 0 12px; font-size: 18px; }
    .meta { display: grid; grid-template-columns: minmax(110px, 160px) 1fr; gap: 8px 16px; color: #65748b; font-size: 14px; }
    code { color: #28476f; word-break: break-all; }
    @media (max-width: 760px) { .topbar { align-items: flex-start; flex-direction: column; } .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    @media (max-width: 420px) { main { padding: 20px 14px 28px; } .grid { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <main>
    <div class="topbar" data-iframe-test="true">
      <h1>PM驾驶舱 iFrame 测试页</h1>
      <div class="status"><span class="dot" aria-hidden="true"></span>页面已加载</div>
    </div>
    <div class="notice" role="status">
      如果你能在宜搭 iFrame 组件中看到本页面，说明页面地址、网络访问和嵌入权限已经基本打通。
      下方指标是测试用示例数据，尚未连接真实驾驶舱数据。
    </div>
    <section class="grid" aria-label="示例指标">
      <div class="card"><div class="label">项目总数</div><div class="value">139</div></div>
      <div class="card"><div class="label">阶段完成率</div><div class="value">33.09%</div></div>
      <div class="card"><div class="label">成本风险项目</div><div class="value">14</div></div>
      <div class="card"><div class="label">预警总数</div><div class="value">14</div></div>
    </section>
    <section class="panel" aria-labelledby="details-title">
      <h2 id="details-title">访问信息</h2>
      <div class="meta">
        <span>当前时间</span><code id="now">加载中</code>
        <span>当前地址</span><code id="url">加载中</code>
        <span>嵌入状态</span><code id="frame">加载中</code>
      </div>
    </section>
  </main>
  <script>
    document.getElementById('now').textContent = new Date().toLocaleString('zh-CN');
    document.getElementById('url').textContent = window.location.href;
    document.getElementById('frame').textContent = window.top === window.self ? '直接打开' : '已在 iframe 中';
  </script>
</body>
</html>""",
        headers={
            "Cache-Control": "no-store",
            "Content-Type": "text/html; charset=utf-8",
        },
    )


@app.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
def dashboard_page():
    """Render the iFrame dashboard from derived tables without exposing an API key."""
    served_at = datetime.now().astimezone().isoformat()
    try:
        tables = engine.fetch_dashboard_snapshot_tables()
    except Exception as exc:
        LOGGER.error("dashboard_page_data_unavailable error_type=%s", type(exc).__name__)
        tables = {}
    try:
        pipeline_snapshot = engine.fetch_latest_pipeline_snapshot()
    except Exception as exc:
        LOGGER.error("dashboard_pipeline_data_unavailable error_type=%s", type(exc).__name__)
        pipeline_snapshot = None
    return HTMLResponse(
        content=render_dashboard_page(tables, served_at, pipeline_snapshot),
        headers={
            "Cache-Control": "no-store",
            "Content-Type": "text/html; charset=utf-8",
        },
    )


@app.get("/pipeline", response_class=HTMLResponse, include_in_schema=False)
def pipeline_page():
    """Render the interactive R&D pipeline from the latest complete MySQL snapshot."""
    served_at = datetime.now().astimezone().isoformat()
    try:
        snapshot = engine.fetch_latest_pipeline_snapshot()
    except Exception as exc:
        LOGGER.error("pipeline_page_data_unavailable error_type=%s", type(exc).__name__)
        snapshot = None
    return HTMLResponse(
        content=render_pipeline_page(snapshot, served_at),
        headers={
            "Cache-Control": "no-store",
            "Content-Type": "text/html; charset=utf-8",
            "Referrer-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
        },
    )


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


@app.get(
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


@app.post(
    "/api/v1/yida/f7-task-sync",
    response_model=JobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
def queue_f7_task_sync(payload: F7TaskSyncRequest):
    """Queue one F7 create/edit/delete event for F8 materialization."""
    source_instance_id = payload.form_instance_id.strip()
    if not source_instance_id:
        raise HTTPException(status_code=422, detail="formInstanceId must not be blank.")
    event = payload.event_type.lower()
    if event in {"create", "created"}:
        event = "created"
    elif event in {"edit", "edited", "update", "updated"}:
        event = "edited"
    else:
        event = "deleted"
    job, _created = engine.create_api_job(
        job_type="F7_TASK_SYNC",
        source_instance_id=source_instance_id,
        source_event=event,
        idempotency_key=None,
    )
    return {"job_id": job["job_id"], "status": job["status"]}


@app.post(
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
    response = {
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
    if job.get("job_type") in {"F7_EXPORT", "F7_EXPORT_PUSH"} and job.get("status") == "SUCCEEDED":
        try:
            export_result = json.loads(job.get("result_json") or "{}").get("f7Export")
        except (TypeError, json.JSONDecodeError):
            export_result = None
        if isinstance(export_result, dict):
            response["f7Export"] = export_result
    return response


@app.get("/api/v1/f7/exports/{job_id}/file", dependencies=[Depends(require_api_key)])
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
