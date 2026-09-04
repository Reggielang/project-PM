"""HTML page routes for the dashboard and the Pipeline cockpit."""
from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import HTMLResponse

from api.deps import (
    DASHBOARD_PERMISSION_CHECKER,
    _auth_error_status,
    _dashboard_principal,
)
from dashboard.auth import DashboardAuthError, dashboard_auth_enabled
from dashboard.web import render_dashboard_page
from db import engine
from pipeline.web import (
    render_pipeline_auth_page,
    render_pipeline_denied_page,
    render_pipeline_page,
)
import config

router = APIRouter()
LOGGER = logging.getLogger(__name__)


def _dashboard_response_headers() -> dict[str, str]:
    return {
        "Cache-Control": "no-store",
        "Content-Type": "text/html; charset=utf-8",
        "Referrer-Policy": "same-origin",
        "X-Content-Type-Options": "nosniff",
    }


@router.get("/dashboard/iframe-test", response_class=HTMLResponse, include_in_schema=False)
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


@router.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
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


@router.get("/pipeline", response_class=HTMLResponse, include_in_schema=False)
def pipeline_page(request: Request):
    """Render only after the current DingTalk user has the ``dashboard`` type."""
    principal = _dashboard_principal(request)
    if principal is None:
        return HTMLResponse(
            content=render_pipeline_auth_page(config.DINGTALK_SSO_APP_KEY, config.DINGTALK_CORP_ID),
            status_code=status.HTTP_200_OK,
            headers=_dashboard_response_headers(),
        )
    if dashboard_auth_enabled():
        try:
            allowed = DASHBOARD_PERMISSION_CHECKER.has_permission(principal)
        except DashboardAuthError as exc:
            raise HTTPException(status_code=_auth_error_status(exc.code), detail=str(exc)) from exc
        if not allowed:
            return HTMLResponse(
                content=render_pipeline_denied_page(principal.display_name),
                status_code=status.HTTP_403_FORBIDDEN,
                headers=_dashboard_response_headers(),
            )
    served_at = datetime.now().astimezone().isoformat()
    try:
        snapshot = engine.fetch_latest_pipeline_snapshot()
    except Exception as exc:
        LOGGER.error("pipeline_page_data_unavailable error_type=%s", type(exc).__name__)
        snapshot = None
    return HTMLResponse(
        content=render_pipeline_page(snapshot, served_at, principal),
        headers=_dashboard_response_headers(),
    )
