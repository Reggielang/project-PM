# -*- coding: utf-8 -*-
"""项目管理驾驶舱服务入口。"""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response

import config
from api import routes_rd
from api import routes_center, routes_ai, routes_auth, routes_board, routes_km, routes_km_attachments, routes_km_extra, routes_permissions, routes_projects, routes_reminder, routes_roster, routes_state
from auth.permissions import ROLE_TO_BOARD_ROLE
from db import engine
from db.engine import DatabaseNotConfigured

# 必须在任何日志发出之前执行：没有这一行，下面所有 LOGGER.info 都被静默丢掉。
logging.basicConfig(
    level=config.BOARD_LOG_LEVEL,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

LOGGER = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """启动时把建表与补列跑一遍。``ensure_schema`` 本身是幂等的。

    以前这件事只有 ``scripts/load_board_data.py`` 会做，那是个一次性初装脚本——
    等于新加的列没有任何自动上线路径，代码先于列部署上去，SELECT 到不存在的列会让
    整个看板 503。2026-09-20 加 ``board_action_log.ip`` 时就撞上了。

    数据库没配或暂时连不上时只告警不阻断：让进程起来，/healthz 能应答，
    受影响的接口各自报 503，比整个服务起不来好排查。
    """
    try:
        engine.ensure_schema()
    except DatabaseNotConfigured:
        LOGGER.warning("board_schema_skipped reason=mysql_not_configured")
    except Exception as exc:
        LOGGER.error("board_schema_failed error_type=%s", type(exc).__name__)
    yield


app = FastAPI(title="PM Board", version="0.1.0", docs_url=None, redoc_url=None,
              lifespan=lifespan)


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
    """Readiness endpoint: 核对 SSO 配置及授权库，不请求宜搭。"""
    if config.BOARD_AUTH_ENABLED and not (
        config.BOARD_SESSION_SECRET and config.DINGTALK_SSO_APP_KEY and
        config.DINGTALK_SSO_APP_SECRET and config.DINGTALK_CORP_ID
    ):
        raise HTTPException(status_code=503, detail="Service is not ready.")
    if config.BOARD_AUTH_ENABLED:
        try:
            with engine.get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) AS n FROM `board_role_policies`")
                    if cur.fetchone()["n"] != len(ROLE_TO_BOARD_ROLE):
                        raise HTTPException(status_code=503, detail="Authorization data is not ready.")
                    cur.execute(
                        "SELECT COUNT(*) AS total, COUNT(p.`role`) AS configured "
                        "FROM `board_access_grants` g LEFT JOIN `board_role_policies` p "
                        "ON p.`role` = g.`role`"
                    )
                    counts = cur.fetchone()
                    if counts["total"] == 0 or counts["total"] != counts["configured"]:
                        raise HTTPException(status_code=503, detail="Authorization data is not ready.")
        except HTTPException:
            raise
        except Exception as exc:
            LOGGER.error("board_readiness_failed error_type=%s", type(exc).__name__)
            raise HTTPException(status_code=503, detail="Service is not ready.") from exc
    return {"status": "ready"}


if not config.BOARD_AUTH_ENABLED:
    # 关闭鉴权会让任何访问者拿到全权限身份，生产环境绝不能出现这一行。
    LOGGER.warning("board_auth_disabled 所有访问者将以全权限的本地开发身份运行")

app.include_router(routes_auth.router)
app.include_router(routes_center.router)
app.include_router(routes_board.router)
app.include_router(routes_rd.router)
app.include_router(routes_permissions.router)
app.include_router(routes_state.router)
app.include_router(routes_ai.router)
# V8：关键指标模块（按需拉取 + 到期预警）
app.include_router(routes_km.router)
app.include_router(routes_km_extra.router)
app.include_router(routes_km_attachments.router)
# 项目主数据的新增与级联删除，权限位与整表导入同级
app.include_router(routes_projects.router)
app.include_router(routes_roster.router)
app.include_router(routes_reminder.router)
