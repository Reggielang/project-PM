# -*- coding: utf-8 -*-
"""把底单数据与桥接层注入 V6 看板。

V6 的 2154 行业务代码一个字不动。服务端只做两件事：替换
``window.__DATA__=`` 这一行的赋值内容，并在它前面插入桥接脚本。
桥接必须排在看板脚本之前——看板顶层有同步读取 localStorage 的初始化代码。
"""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any


STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
TEMPLATE_PATH = STATIC_DIR / "board.html"
# 桥接层按功能拆成 5 个文件。**core 必须第一个**：它建 window.__PMB__，
# 其余四个都从上面取共享状态。谁先跑由 core 里的 INIT_ORDER 决定，不是这里的顺序。
BRIDGE_SCRIPTS = (
    "bridge-core.js",
    "bridge-ai.js",
    "bridge-import.js",
    "bridge-projects.js",
    "bridge-ui.js",
    "bridge-log.js",
    "bridge-grid.js",
    "bridge-it-overview.js",
    "bridge-it.js",
    "bridge-engineering.js",
    "bridge-staff-efficiency.js",
)
DATA_MARKER = "window.__DATA__="
SCRIPT_OPEN = "<script>"

_segments: tuple[str, str] | None = None


def _json_default(value: Any):
    """数据库可能回传 Decimal/日期，转成看板认识的 JSON 标量。"""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def _script_safe(payload: str) -> str:
    """防止任意文本字段提前闭合 <script>。"""
    return payload.replace("<", "\\u003c").replace(">", "\\u003e")


def _dumps(value: Any) -> str:
    return _script_safe(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=_json_default)
    )


def load_segments(force: bool = False) -> tuple[str, str]:
    """切出数据脚本之前与之后的两段模板。"""
    global _segments
    if _segments is not None and not force:
        return _segments
    html = TEMPLATE_PATH.read_text(encoding="utf-8")
    marker_at = html.find(DATA_MARKER)
    if marker_at < 0:
        raise RuntimeError(f"看板模板缺少 {DATA_MARKER} 注入点：{TEMPLATE_PATH}")
    script_open_at = html.rfind(SCRIPT_OPEN, 0, marker_at)
    if script_open_at < 0:
        raise RuntimeError("未找到数据所在的 <script> 标签，无法插入桥接层。")
    line_end = html.find("\n", marker_at)
    if line_end < 0:
        raise RuntimeError("看板模板的数据赋值没有以换行结束，无法安全注入。")
    _segments = (html[:script_open_at], html[line_end:])
    return _segments


def render_board(data: dict[str, Any], bridge: dict[str, Any]) -> str:
    """生成注入了当前可见数据与桥接层的看板页面。"""
    head, tail = load_segments()
    # 关键指标模块排在桥接层之后：它要用桥接层覆盖过的权限位，而 DOMContentLoaded
    # 监听器按注册顺序执行，必须晚于 bridge-core.js 里跑 INIT_ORDER 的那个监听器。
    scripts = "".join(
        f'<script src="/static/{name}"></script>\n'
        for name in BRIDGE_SCRIPTS + ("km.js", "km-extra.js", "bridge-permissions.js")
    )
    return (
        f"{head}"
        f"<script>window.__BRIDGE__={_dumps(bridge)};</script>\n"
        f"{scripts}"
        f"{SCRIPT_OPEN}\n{DATA_MARKER}{_dumps(data)};"
        f"{tail}"
    )


def read_static(name: str) -> tuple[str, str] | None:
    """返回白名单内的静态资源内容与媒体类型。"""
    allowed = {name: "text/javascript" for name in BRIDGE_SCRIPTS + ("km.js", "km-extra.js", "bridge-permissions.js")}
    media_type = allowed.get(name)
    if media_type is None:
        return None
    return (STATIC_DIR / name).read_text(encoding="utf-8"), media_type
