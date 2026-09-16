# -*- coding: utf-8 -*-
"""AI 分析：服务端代调私有化大模型并向看板返回结论。

前端不接触模型地址——模型服务没有 CORS 头，浏览器直连发不出去。
结论按 prompt 摘要缓存在 board_shared_state：同一份数据、同一个可见范围
（prompt 由看板按当前可见数据生成，因此摘要天然带上范围）只算一次，
第一个人等 2 秒，后面的人直接命中。
"""
from __future__ import annotations

import hashlib
import logging

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

import config
from ai import client as ai_client
from api.deps import require_grant
from db import engine


router = APIRouter()
LOGGER = logging.getLogger(__name__)

# board_shared_state.k 是 VARCHAR(64)，所以摘要截到 32 位十六进制（128 bit，够用）。
CACHE_PREFIX = "ai-"
# 看板的 prompt 是固定模板 + 一段口径数据，正常不到 2KB；上限只是防滥用。
MAX_PROMPT_CHARS = 8000


class AnalyzeRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=MAX_PROMPT_CHARS)
    refresh: bool = False


def _cache_key(prompt: str) -> str:
    digest = hashlib.sha256(
        (config.AI_MODEL + "\n" + prompt).encode("utf-8")
    ).hexdigest()
    return CACHE_PREFIX + digest[:32]


def _cached(key: str) -> str | None:
    payload = engine.fetch_shared_state(key)
    if isinstance(payload, dict):
        content = payload.get("content")
        if isinstance(content, str) and content.strip():
            return content
    return None


@router.post("/api/ai/analyze")
def analyze(request: Request, body: AnalyzeRequest):
    """任何有查看权限的人都能用；只读操作，不写业务数据。"""
    principal, _grant = require_grant(request)

    if not config.ai_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="服务端未配置 AI 服务。",
        )

    key = _cache_key(body.prompt)
    if not body.refresh:
        cached = _cached(key)
        if cached:
            return {"content": cached, "cached": True}

    try:
        content = ai_client.chat(body.prompt)
    except ai_client.AIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    try:
        engine.save_shared_state(
            key, {"content": content, "by": principal.user_id}, updated_by="ai"
        )
    except Exception as exc:  # noqa: BLE001 - 缓存写失败不该让这次分析作废
        LOGGER.warning("ai_cache_write_failed key=%s error_type=%s", key, type(exc).__name__)

    LOGGER.info("ai_analyzed key=%s prompt_chars=%d", key, len(body.prompt))
    return {"content": content, "cached": False}
