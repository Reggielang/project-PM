# -*- coding: utf-8 -*-
"""私有化大模型调用（服务端）。

前端不直连模型服务：该服务不返回 CORS 头，浏览器 fetch 会直接被拦；
而且内网地址与凭据不该下发给每个访问者。前端只调 /api/ai/analyze。
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

import config


LOGGER = logging.getLogger(__name__)


class AIError(RuntimeError):
    """调用模型服务失败。消息会被原样展示给用户，不能带内部细节。"""


def _endpoint() -> str:
    """BOARD_AI_URL 写 http://host:port 或 http://host:port/v1 都接受。"""
    base = config.AI_URL
    if not base.endswith("/v1"):
        base += "/v1"
    return base + "/chat/completions"


def chat(prompt: str) -> str:
    if not config.ai_configured():
        raise AIError("服务端未配置 AI 服务（BOARD_AI_URL / BOARD_AI_MODEL）。")

    body = {
        "model": config.AI_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        # 关思考链。DeepSeek-V4.1-Flash 默认是思考模型，同一条分析实测 12.6s、
        # 1700 多个 token 花在思考上；关掉后 2.1s。顶层的 enable_thinking 会被忽略，
        # 必须放进 chat_template_kwargs。
        "chat_template_kwargs": {"thinking": False},
    }
    headers = {"Content-Type": "application/json"}
    if config.AI_KEY:
        headers["Authorization"] = "Bearer " + config.AI_KEY

    request = urllib.request.Request(
        _endpoint(), data=json.dumps(body).encode("utf-8"), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=config.AI_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        LOGGER.error(
            "ai_http_error status=%s body=%s",
            exc.code,
            exc.read().decode("utf-8", "replace")[:300],
        )
        raise AIError(f"模型服务返回 HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        LOGGER.error("ai_unreachable error_type=%s", type(exc).__name__)
        raise AIError("模型服务不可达或超时") from exc
    except json.JSONDecodeError as exc:
        LOGGER.error("ai_bad_json")
        raise AIError("模型服务返回的不是 JSON") from exc

    return _content(payload)


def _content(payload) -> str:
    choices = payload.get("choices") or []
    message = (choices[0].get("message") or {}) if choices else {}
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        # 思考链吃光 max_tokens 时 content 是 null。当成成功返回会让面板渲染出
        # 一个空白结论，或者掉进看板的 JSON.stringify 兜底把整个响应体糊上去。
        LOGGER.error("ai_empty_content usage=%s", json.dumps(payload.get("usage"), ensure_ascii=False))
        raise AIError("模型没有返回正文（可能被 max_tokens 截断）")
    return content.strip()
