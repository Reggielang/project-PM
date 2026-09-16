# -*- coding: utf-8 -*-
"""AI 分析：服务端代调私有化大模型并向看板返回结论。

前端不接触模型地址——模型服务没有 CORS 头，浏览器直连发不出去。

结论缓存在 board_shared_state，键由「页签 + 截止月 + 可见范围」算出，
**不含数据本身**：底单改了、编辑了一行，进页面读到的仍是上次那份结论，
只有点「重新分析」（refresh=true）才会真的调模型。早先的键是 prompt 摘要，
任何一处数据变动都会换一个键，等于每次进页面都重算一遍。

可见范围一律由服务端认定，前端送什么都不参与键的计算——否则改个参数
就能读到别人范围内的结论。
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

import config
from ai import client as ai_client
from api.deps import board_identity, require_grant
from db import engine


router = APIRouter()
LOGGER = logging.getLogger(__name__)

# board_shared_state.k 是 VARCHAR(64)，所以摘要截到 32 位十六进制（128 bit，够用）。
CACHE_PREFIX = "ai-"
# 看板的 prompt 是固定模板 + 一段口径数据，正常不到 2KB；上限只是防滥用。
MAX_PROMPT_CHARS = 8000


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    prompt: str = Field(min_length=1, max_length=MAX_PROMPT_CHARS)
    refresh: bool = False
    # 看板哪个页签、看到哪个月——缓存键就靠这两个加上服务端认定的可见范围。
    page: str | None = Field(default=None, max_length=32)
    as_of: str | None = Field(default=None, alias="asOf", max_length=16)


def _cache_key(page: str | None, as_of: str | None, prompt: str, identity) -> str:
    """键里只有「页签 + 截止月 + 可见范围」，不含数据——数据改了不换键，
    所以切页面读到的是上次那份结论，只有「重新分析」才会重算。"""
    if page:
        seed = "\n".join([
            config.AI_MODEL,
            page,
            as_of or "",
            identity.scope or "",
            identity.department or "",
            identity.person or "",
        ])
    else:
        # 没带页签的调用（早期前端、手工调试）退回按 prompt 摘要缓存。
        seed = config.AI_MODEL + "\n" + prompt
    return CACHE_PREFIX + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]


def _cached(key: str) -> dict | None:
    payload = engine.fetch_shared_state(key)
    if isinstance(payload, dict):
        content = payload.get("content")
        if isinstance(content, str) and content.strip():
            return payload
    return None


@router.get("/api/ai/analysis")
def cached_analysis(request: Request, page: str, asOf: str = ""):  # noqa: N803 - 前端按看板字段名传参
    """只读上次的结论，**任何情况下都不调模型**。

    看板每次 render 都会走 aiBox，切页面、改筛选都算一次。这个接口让面板
    默认拿缓存显示，把「要不要花钱重算」这个决定留给用户点「重新分析」。
    """
    principal, grant = require_grant(request)
    key = _cache_key(page, asOf, "", board_identity(principal, grant))
    cached = _cached(key)
    if not cached:
        return {"content": None, "at": None}
    return {"content": cached["content"], "at": cached.get("at")}


@router.post("/api/ai/analyze")
def analyze(request: Request, body: AnalyzeRequest):
    """任何有查看权限的人都能用；只读操作，不写业务数据。"""
    principal, grant = require_grant(request)

    if not config.ai_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="服务端未配置 AI 服务。",
        )

    key = _cache_key(body.page, body.as_of, body.prompt, board_identity(principal, grant))
    if not body.refresh:
        cached = _cached(key)
        if cached:
            return {"content": cached["content"], "cached": True, "at": cached.get("at")}

    try:
        content = ai_client.chat(body.prompt)
    except ai_client.AIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    analyzed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        engine.save_shared_state(
            key, {"content": content, "by": principal.user_id, "at": analyzed_at}, updated_by="ai"
        )
    except Exception as exc:  # noqa: BLE001 - 缓存写失败不该让这次分析作废
        LOGGER.warning("ai_cache_write_failed key=%s error_type=%s", key, type(exc).__name__)

    LOGGER.info("ai_analyzed key=%s page=%s prompt_chars=%d", key, body.page or "-", len(body.prompt))
    return {"content": content, "cached": False, "at": analyzed_at}
