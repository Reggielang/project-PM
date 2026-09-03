"""Validate chat input and build the run context for Pipeline AI conversations."""
from __future__ import annotations

from typing import Any, Mapping, Sequence


MAX_QUESTION_CHARS = 1000
MAX_HISTORY_ROUNDS = 6
MAX_HISTORY_MESSAGES = MAX_HISTORY_ROUNDS * 2
MAX_HISTORY_MESSAGE_CHARS = 2000
MAX_TEXT_CHARS = 500

# 每个快照工具都是这三张宜搭表在当前已发布快照上的只读投影。
AI_SOURCE_FORMS = ("F1 项目清单数据", "F8 问题跟进表数据", "F9 风险预警表数据")

_LIMITATIONS = (
    "项目代码仅按宜搭 F1 项目清单精确匹配。",
    "进度只展示宜搭 F1 计划节点；当前宜搭表单数据没有整体计划与实际日期口径，不能据此判断整体进度风险。",
)


class AiChatInputError(ValueError):
    """Raised when a browser chat request is outside the supported boundary."""


def _text(value: Any, maximum: int = MAX_TEXT_CHARS) -> str | None:
    if value is None:
        return None
    text = str(value).replace("\r", " ").replace("\n", " ").strip()
    return text[:maximum] if text else None


def validate_ai_chat_request(question: str, history: Sequence[Mapping[str, Any]] | None) -> dict[str, Any]:
    """Validate only caller-controlled text before it reaches snapshot/model code."""
    if not isinstance(question, str):
        raise AiChatInputError("问题必须是文本。")
    normalized_question = question.strip()
    if not normalized_question:
        raise AiChatInputError("请输入需要分析的问题。")
    if len(normalized_question) > MAX_QUESTION_CHARS:
        raise AiChatInputError(f"问题不能超过 {MAX_QUESTION_CHARS} 个字符。")
    if history is None:
        history = []
    if not isinstance(history, Sequence) or isinstance(history, (str, bytes)):
        raise AiChatInputError("对话历史格式无效。")
    if len(history) > MAX_HISTORY_MESSAGES:
        raise AiChatInputError(f"对话历史最多保留 {MAX_HISTORY_ROUNDS} 轮。")

    normalized_history = []
    for item in history:
        if not isinstance(item, Mapping):
            raise AiChatInputError("对话历史格式无效。")
        role = item.get("role")
        content = item.get("content")
        if role not in {"user", "assistant"} or not isinstance(content, str):
            raise AiChatInputError("对话历史仅支持用户和助手文本。")
        content = content.strip()
        if not content or len(content) > MAX_HISTORY_MESSAGE_CHARS:
            raise AiChatInputError(f"单条对话历史不能超过 {MAX_HISTORY_MESSAGE_CHARS} 个字符。")
        normalized_history.append({"role": role, "content": content})
    return {"question": normalized_question, "history": normalized_history}


def build_ai_run_context(
    display_payload: Mapping[str, Any], *, project_code: str | None = None
) -> dict[str, Any]:
    """Validate availability and the viewer's project code; keep run-level meta only."""
    if not isinstance(display_payload, Mapping) or not display_payload.get("available"):
        raise AiChatInputError("当前没有已发布的数据快照，请先刷新驾驶舱。")
    requested_code = _text(project_code, 100)
    if project_code is not None and not requested_code:
        raise AiChatInputError("项目代码不能为空。")
    if requested_code:
        known_codes = {
            str(row.get("project_code"))
            for row in display_payload.get("projects") or []
            if row.get("project_code")
        }
        if requested_code not in known_codes:
            raise AiChatInputError("项目代码不在当前 F1 项目清单中。")
    sync = display_payload.get("sync") or {}
    return {
        "snapshot": {
            "syncId": _text(sync.get("id"), 36),
            "dataAsOf": _text(sync.get("publishedAt") or sync.get("sourceReadAt"), 40),
        },
        "projectCode": requested_code,
        "sourceForms": list(AI_SOURCE_FORMS),
        "cards": _facts_cards(display_payload),
        "limitations": list(_LIMITATIONS),
    }


def _facts_cards(display: Mapping[str, Any]) -> list[dict[str, str]]:
    issues = (display.get("issues") or {}).get("summary") or {}
    risks = (display.get("risks") or {}).get("summary") or {}
    cost = display.get("cost") or {}
    return [
        {"label": "项目总数", "value": f"{int(display.get('projectCount') or 0)} 项"},
        {"label": "成本风险项目", "value": f"{int(cost.get('riskProjectCount') or 0)} 项"},
        {"label": "待闭环问题", "value": f"{int(issues.get('open') or 0)} 条"},
        {"label": "高风险事项", "value": f"{int(risks.get('highRisk') or 0)} 条"},
    ]
