# -*- coding: utf-8 -*-
"""只交付前端构建资源，不发布源码、清单或工作区文件。"""
from pathlib import Path
import re

UI_DIR = Path(__file__).resolve().parent.parent / "static" / "ui"
MEDIA_TYPES = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
               ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2"}


def read_ui_asset(asset_path: str) -> tuple[bytes, str, str] | None:
    root = UI_DIR.resolve()
    try:
        path = (root / asset_path).resolve()
        if not path.is_relative_to(root) or not path.is_file() or path.suffix not in MEDIA_TYPES:
            return None
    except (ValueError, OSError):
        return None
    cache = ("public, max-age=31536000, immutable" if re.search(r"-[A-Za-z0-9_-]{8,}\.", path.name)
             else "no-store")
    return path.read_bytes(), MEDIA_TYPES[path.suffix], cache
