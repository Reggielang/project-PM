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

    def __init__(self, message: str, code: str = "unknown"):
        super().__init__(message)
        # 落台账用的稳定标识（http_500 / unreachable / empty_content …）。
        # message 是中文提示、随时会改，拿它聚合统计不靠谱。
        self.code = code


def _endpoint() -> str:
    """BOARD_AI_URL 写 http://host:port 或 http://host:port/v1 都接受。"""
    base = config.AI_URL
    if not base.endswith("/v1"):
        base += "/v1"
    return base + "/chat/completions"


def _capture_usage(sink: dict | None, payload) -> None:
    """把响应里的 usage 抄给调用方落台账。

    拿不到就留空——不拿字符数估算冒充 token 数，台账上假数比没数更坏。
    """
    if sink is None:
        return
    raw = payload.get("usage") or {}
    for key in ("prompt_tokens", "completion_tokens"):
        value = raw.get(key)
        if isinstance(value, int):
            sink[key] = value


def chat(prompt: str, usage: dict | None = None) -> str:
    if not config.ai_configured():
        raise AIError("服务端未配置 AI 服务（BOARD_AI_URL / BOARD_AI_MODEL）。", "not_configured")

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
        raise AIError(f"模型服务返回 HTTP {exc.code}", f"http_{exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        LOGGER.error("ai_unreachable error_type=%s", type(exc).__name__)
        raise AIError("模型服务不可达或超时", "unreachable") from exc
    except json.JSONDecodeError as exc:
        LOGGER.error("ai_bad_json")
        raise AIError("模型服务返回的不是 JSON", "bad_json") from exc

    # 必须在 _content 之前抄 usage：正文为空时 _content 会抛，但这次调用是真花了
    # token 的，台账得把账记上。
    _capture_usage(usage, payload)
    return _content(payload)


def _content(payload) -> str:
    choices = payload.get("choices") or []
    message = (choices[0].get("message") or {}) if choices else {}
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        # 思考链吃光 max_tokens 时 content 是 null。当成成功返回会让面板渲染出
        # 一个空白结论，或者掉进看板的 JSON.stringify 兜底把整个响应体糊上去。
        LOGGER.error("ai_empty_content usage=%s", json.dumps(payload.get("usage"), ensure_ascii=False))
        raise AIError("模型没有返回正文（可能被 max_tokens 截断）", "empty_content")
    return content.strip()


def stream_chat(messages, usage: dict | None = None):
    """逐块返回模型输出；调用方负责把它转成 SSE 发给浏览器。

    对话答案比面板结论长，等全部生成完再返回要干等十几秒。模型服务支持
    OpenAI 那套 ``stream: true``（实测首块 0.10s），所以这里边读边吐。

    错误分两种：连不上、HTTP 非 200 在第一次 yield 之前抛 AIError，调用方
    还能回一个干净的错误；流中途断了也抛 AIError，但那时已经吐过内容，
    调用方只能把错误当成一条事件补在后面。

    ``usage`` 是出参：模型服务在流末尾补一个 usage 块，这里抄进去给调用方落台账。
    """
    if not config.ai_configured():
        raise AIError("服务端未配置 AI 服务（BOARD_AI_URL / BOARD_AI_MODEL）。", "not_configured")

    body = {
        "model": config.AI_MODEL,
        "messages": list(messages),
        "temperature": 0.3,
        "stream": True,
        # 不加这个，流式响应里一个 token 数都没有，台账只能靠字符数瞎估。
        # 实测本机服务支持：只多回一个 choices 为空的尾块，正文不受影响。
        "stream_options": {"include_usage": True},
        "chat_template_kwargs": {"thinking": False},
    }
    headers = {"Content-Type": "application/json"}
    if config.AI_KEY:
        headers["Authorization"] = "Bearer " + config.AI_KEY

    request = urllib.request.Request(
        _endpoint(), data=json.dumps(body).encode("utf-8"), headers=headers, method="POST"
    )
    try:
        response = urllib.request.urlopen(request, timeout=config.AI_TIMEOUT_SECONDS)
    except urllib.error.HTTPError as exc:
        LOGGER.error(
            "ai_stream_http_error status=%s body=%s",
            exc.code,
            exc.read().decode("utf-8", "replace")[:300],
        )
        raise AIError(f"模型服务返回 HTTP {exc.code}", f"http_{exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        LOGGER.error("ai_stream_unreachable error_type=%s", type(exc).__name__)
        raise AIError("模型服务不可达或超时", "unreachable") from exc

    done = False
    with response:
        try:
            for raw in response:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    done = True
                    break
                try:
                    chunk = json.loads(payload)
                except json.JSONDecodeError:
                    continue      # 心跳或半行，跳过比中断整条回答划算
                choices = chunk.get("choices") or []
                delta = (choices[0].get("delta") or {}) if choices else {}
                text = delta.get("content")
                if text:
                    yield text
                # 带 usage 的尾块 choices 是空的，上面取不到 text，在这里抄走。
                _capture_usage(usage, chunk)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            LOGGER.error("ai_stream_broken error_type=%s", type(exc).__name__)
            raise AIError("模型服务连接中断", "stream_broken") from exc
    # 迭代到 EOF 是「结束」，不等于「完成」：连接被掐断时 for 循环也会正常走完。
    # 没等到 [DONE] 就说明后面还有内容没吐出来，不拦的话半截答案会被当成完整
    # 回答交给用户，台账上还会记成一次成功。
    if not done:
        LOGGER.error("ai_stream_truncated")
        raise AIError("模型服务连接中断", "stream_broken")
