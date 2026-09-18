# -*- coding: utf-8 -*-
"""项目管理驾驶舱服务入口。"""
from __future__ import annotations

import logging
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response

import config
from api import routes_ai, routes_auth, routes_board, routes_km, routes_projects, routes_state

# 必须在任何日志发出之前执行：没有这一行，下面所有 LOGGER.info 都被静默丢掉。
logging.basicConfig(
    level=config.BOARD_LOG_LEVEL,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

app = FastAPI(title="PM Board", version="0.1.0", docs_url=None, redoc_url=None)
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


@app.get("/healthz", include_in_schema=False)
def healthz():
    """Liveness endpoint: no upstream dependency."""
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
def readyz():
    """Readiness endpoint: 只校验必需配置，不在探针里打宜搭接口。"""
    if config.BOARD_AUTH_ENABLED and not (
        config.BOARD_SESSION_SECRET and config.APP_KEY and config.APP_SECRET and config.DINGTALK_CORP_ID
    ):
        raise HTTPException(status_code=503, detail="Service is not ready.")
    return {"status": "ready"}


if not config.BOARD_AUTH_ENABLED:
    # 关闭鉴权会让任何访问者拿到全权限身份，生产环境绝不能出现这一行。
    LOGGER.warning("board_auth_disabled 所有访问者将以全权限的本地开发身份运行")

app.include_router(routes_auth.router)
app.include_router(routes_board.router)
app.include_router(routes_state.router)
app.include_router(routes_ai.router)
# V8：关键指标模块（按需拉取 + 到期预警）
app.include_router(routes_km.router)
# 项目主数据的新增与级联删除，权限位与整表导入同级
app.include_router(routes_projects.router)
