"""Authenticated FastAPI interface for dashboard refresh and AI report jobs."""
from __future__ import annotations

import logging
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response

from api import routes_auth, routes_jobs, routes_pages, routes_pipeline
from db import engine

app = FastAPI(title="PM Dashboard API", version="1.0.0", docs_url=None, redoc_url=None)
LOGGER = logging.getLogger(__name__)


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


app.include_router(routes_auth.router)
app.include_router(routes_pages.router)
app.include_router(routes_pipeline.router)
app.include_router(routes_jobs.router)
