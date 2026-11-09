# -*- coding: utf-8 -*-
"""从构建产物交付同一React入口，仅注入本入口需要的运行时信息。"""
import json
from pathlib import Path

from data.ui_assets import UI_DIR


def render_ui_entry(kind: str = "board", **values) -> str:
    path = Path(UI_DIR) / "index.html"
    try:
        html = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise RuntimeError("前端构建产物不可用，请使用Linux构建镜像。") from exc
    if '<div id="root"></div>' not in html or '</head>' not in html:
        raise RuntimeError("前端构建产物格式无效，请使用Linux构建镜像。")
    payload = json.dumps({"kind": kind, **values}, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace('<', '\\u003c').replace('>', '\\u003e')
    return html.replace('</head>', f'<script id="pm-entry" type="application/json">{payload}</script></head>', 1)
