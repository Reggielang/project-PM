"""Pipeline AI streaming, directive, and static asset routes."""
from __future__ import annotations

import json
import logging
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse

from api.deps import AI_CHAT_LIMITER, _require_dashboard_api_principal, _sse_event
from api.schemas import PipelineAiChatRequest, PipelineDirectiveRequest
from db import engine
from pipeline.ai_agent import PipelineSnapshotAgent
from pipeline.ai_chat import fallback_ai_answer
from pipeline.ai_context import AiChatInputError, build_ai_run_context, validate_ai_chat_request
from pipeline.payload import build_pipeline_payload
from pipeline.web import read_pipeline_static
from reporting.kimi import KimiOutputLimitError, KimiRequestError
import config

router = APIRouter()
LOGGER = logging.getLogger(__name__)


@router.post("/pipeline/ai/stream", include_in_schema=False)
def pipeline_ai_stream(payload: PipelineAiChatRequest, request: Request):
    """Stream a bounded, read-only analysis of one immutable Pipeline snapshot."""
    principal = _require_dashboard_api_principal(request)
    try:
        validated = validate_ai_chat_request(
            payload.question,
            [item.model_dump() for item in payload.history],
        )
    except AiChatInputError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    try:
        snapshot = engine.fetch_latest_pipeline_snapshot()
    except Exception as exc:
        LOGGER.error("pipeline_ai_snapshot_unavailable error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Dashboard snapshot is unavailable.") from exc
    served_at = datetime.now().astimezone().isoformat()
    try:
        display_payload = build_pipeline_payload(snapshot, served_at)
        context = build_ai_run_context(display_payload, project_code=payload.project_code)
    except AiChatInputError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    agent = PipelineSnapshotAgent(display_payload, project_code=context["projectCode"])
    if not AI_CHAT_LIMITER.acquire(principal.user_id):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="当前 AI 对话请求较多，请等待已有回答完成后再试。",
        )

    chat_id = str(uuid4())
    input_chars = len(validated["question"]) + sum(
        len(item["content"]) for item in validated["history"]
    )
    audit_created = False
    try:
        engine.create_ai_chat_run({
            "chat_id": chat_id,
            "conversation_id": payload.conversation_id,
            "sync_id": context["snapshot"]["syncId"],
            "data_as_of": context["snapshot"]["dataAsOf"],
            "question": validated["question"],
            "scope_json": json.dumps(
                {"projectCode": context["projectCode"], "sourceForms": context["sourceForms"]},
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            "user_id": principal.user_id,
            "user_name": principal.display_name,
            "permission_type": "dashboard",
            "model_name": config.KIMI.get("model") or None,
            "input_chars": input_chars,
        })
        audit_created = True
    except Exception as exc:
        # A model answer remains read-only; do not expose database details or question text in logs.
        LOGGER.error("pipeline_ai_audit_create_failed error_type=%s", type(exc).__name__)

    def event_stream():
        answer_parts: list[str] = []
        outcome = "OK"
        error_type = None
        try:
            yield _sse_event("meta", {
                "chatId": chat_id,
                "syncId": context["snapshot"]["syncId"],
                "dataAsOf": context["snapshot"]["dataAsOf"],
            })
            yield _sse_event("facts", {
                "cards": context["cards"],
                "limitations": context["limitations"],
            })
            try:
                for event in agent.stream_events(
                    question=validated["question"],
                    history=validated["history"],
                    max_output_chars=config.AI_CHAT_MAX_OUTPUT_CHARS,
                ):
                    if event.get("type") == "tool":
                        yield _sse_event("tool", {"name": event["name"], "round": event["round"]})
                        continue
                    answer_parts.append(event["text"])
                    yield _sse_event("delta", {"text": event["text"]})
            except KimiOutputLimitError:
                outcome = "FAILED"
                error_type = "OUTPUT_LIMIT"
                yield _sse_event("error", {
                    "code": "OUTPUT_LIMIT",
                    "message": "本次回答已达到安全输出上限，请缩小问题范围后重试。",
                })
                return
            except KimiRequestError:
                outcome = "FALLBACK"
                error_type = "KIMI_UNAVAILABLE"
                fallback = fallback_ai_answer(context)
                answer_parts.append(fallback)
                yield _sse_event("delta", {"text": fallback})
            yield _sse_event("done", {
                "chatId": chat_id,
                "status": outcome.lower(),
                "outputChars": sum(len(part) for part in answer_parts),
            })
        except GeneratorExit:
            outcome = "ABORTED"
            error_type = "CLIENT_DISCONNECTED"
            raise
        except Exception as exc:
            outcome = "FAILED"
            error_type = "INTERNAL_ERROR"
            LOGGER.error("pipeline_ai_stream_failed error_type=%s", type(exc).__name__)
            yield _sse_event("error", {
                "code": "AI_RESPONSE_UNAVAILABLE",
                "message": "本次回答暂不可用，请稍后重试。",
            })
        finally:
            if audit_created:
                answer = "".join(answer_parts)[:config.AI_CHAT_MAX_OUTPUT_CHARS]
                try:
                    engine.finish_ai_chat_run(
                        chat_id,
                        status=outcome,
                        answer_markdown=answer or None,
                        output_chars=len(answer),
                        error_type=error_type,
                    )
                except Exception as exc:
                    LOGGER.error("pipeline_ai_audit_finish_failed error_type=%s", type(exc).__name__)
            AI_CHAT_LIMITER.release(principal.user_id)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store, no-transform",
            "X-Accel-Buffering": "no",
            "Referrer-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/api/v1/pipeline/directives", include_in_schema=False)
def create_pipeline_directive(payload: PipelineDirectiveRequest, request: Request):
    """Save an authenticated dashboard instruction without writing back to YiDa."""
    principal = _require_dashboard_api_principal(request)
    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="批示内容不能为空。")
    try:
        snapshot = engine.fetch_latest_pipeline_snapshot()
        record = {
            "id": str(uuid4()),
            "sync_id": (snapshot or {}).get("run", {}).get("sync_id"),
            "author_user_id": principal.user_id,
            "author_name": principal.display_name,
            "content": content,
            "created_at": datetime.now().replace(microsecond=0),
        }
        engine.create_pipeline_directive(record)
    except Exception as exc:
        LOGGER.error("pipeline_directive_create_failed error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="批示暂时无法保存，请稍后重试。") from exc
    return {"id": record["id"], "syncId": record["sync_id"], "authorName": record["author_name"], "content": content, "createdAt": record["created_at"]}


@router.get("/api/v1/pipeline/directives", include_in_schema=False)
def list_pipeline_directives(request: Request):
    """Read the newest bounded dashboard instructions for authorized viewers."""
    _require_dashboard_api_principal(request)
    try:
        rows = engine.fetch_pipeline_directives(50)
    except Exception as exc:
        LOGGER.error("pipeline_directive_list_failed error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="批示暂时无法读取，请稍后重试。") from exc
    return [{
        "id": row.get("id"), "syncId": row.get("sync_id"),
        "authorUserId": row.get("author_user_id"), "authorName": row.get("author_name"),
        "content": row.get("content"), "createdAt": row.get("created_at"),
    } for row in rows]


@router.get("/pipeline/static/{file_name}", include_in_schema=False)
def pipeline_static_asset(file_name: str):
    """Serve one whitelisted Pipeline asset; the page itself stays uncached."""
    asset = read_pipeline_static(file_name)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Static asset not found.")
    content, media_type = asset
    return Response(
        content=content,
        media_type=f"{media_type}; charset=utf-8",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
