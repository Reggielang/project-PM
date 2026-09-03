"""Small OpenAI-compatible client for validated KIMI project-report insights."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from config import KIMI, kimi_configured


class KimiRequestError(RuntimeError):
    """Raised when the configured KIMI service cannot produce a usable reply."""


class KimiOutputLimitError(KimiRequestError):
    """Raised after the configured browser-visible stream output limit is reached."""


class ReportValidationError(ValueError):
    """Raised when model output does not satisfy the report-output contract."""


class UnknownProjectCodeError(ReportValidationError):
    """Raised for a risk item that cannot be tied to the current snapshot."""

    def __init__(self, codes: list[str]):
        self.codes = codes
        super().__init__("risk_analysis contains an unknown project code")


LOGGER = logging.getLogger(__name__)


_SEVERITIES = {"HIGH", "MEDIUM", "LOW"}
_PRIORITIES = {"P0", "P1", "P2"}
_SEVERITY_ALIASES = {"红": "HIGH", "高": "HIGH", "黄": "MEDIUM", "中": "MEDIUM", "绿": "LOW", "低": "LOW"}
_PRIORITY_ALIASES = {"高": "P0", "中": "P1", "低": "P2"}
# Natural-language sections may expand; this high ceiling only protects audit storage.
_MODEL_PROSE_MAX = 2000
_MODEL_METADATA_MAX = 200
PROMPT_FILE = Path(__file__).resolve().parent / "prompts" / "project_report_system.md"
# 进度源数据缺失时，不能让模型把推测写成结论；这里刻意只匹配少数结论性短语，
# 不再像旧逻辑那样因出现“进度”或“滞后”两个词就删除整段建议。
_UNSUPPORTED_PROGRESS_CLAIM_RE = re.compile(
    r"(?:进度(?:正常|可控|良好|达成|完成)|(?:无|没有)(?:进度)?滞后|按计划(?:推进|执行|完成))"
)


def _strip_code_fence(content: str) -> str:
    """兼容模型偶尔使用的 Markdown 代码块，后续始终按 JSON 解析。"""
    if not isinstance(content, str):
        raise ReportValidationError("model output has no final content")
    text = content.strip()
    if not text.startswith("```"):
        return text
    first_line_end = text.find("\n")
    if first_line_end == -1:
        raise ReportValidationError("model output is not JSON")
    text = text[first_line_end + 1 :]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def _text(value: Any, field: str, maximum: int) -> str:
    """规范化单段模型文本，并限制单字段大小以保护推送消息与审计存储。"""
    if not isinstance(value, str):
        raise ReportValidationError(f"{field} must be a string")
    text = value.replace("\r", " ").replace("\n", " ").strip()
    if not text:
        raise ReportValidationError(f"{field} has invalid length: empty text")
    if len(text) > maximum:
        raise ReportValidationError(
            f"{field} exceeds max length {maximum} (actual {len(text)})"
        )
    return text


def _model_text(
    value: Any, field: str, maximum: int, *, progress_available: bool = True
) -> str | None:
    """Return model prose, excluding only specific unsupported progress conclusions."""
    text = _text(value, field, maximum)
    if not progress_available and _UNSUPPORTED_PROGRESS_CLAIM_RE.search(text):
        return None
    return text


def _list(value: Any, field: str) -> list[Any]:
    """保留完整模型列表，并兼容空列表被模型序列化为空字符串/null。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return []
    if not isinstance(value, list):
        raise ReportValidationError(f"{field} must be a list")
    return value


def _project_codes(value: Any, allowed_codes: set[str]) -> list[str]:
    """只接受快照中已有的项目代码，防止模型虚构项目归属。"""
    if isinstance(value, str):
        codes = [code.strip() for code in re.split(r"[，、,;/]", value) if code.strip()]
    else:
        codes = _list(value, "risk_analysis[].project_codes")
    if not codes:
        raise ReportValidationError("risk_analysis[].project_codes must contain at least one code")
    if any(not isinstance(code, str) for code in codes):
        raise ReportValidationError("risk_analysis[].project_codes must contain only strings")
    unknown_codes = [code for code in codes if code not in allowed_codes]
    if unknown_codes:
        raise UnknownProjectCodeError(unknown_codes)
    return codes


def load_system_prompt() -> str:
    """Read the complete Markdown prompt so its headings remain human-editable."""
    try:
        prompt = PROMPT_FILE.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError) as exc:
        raise KimiRequestError(f"report system prompt is unavailable: {PROMPT_FILE}") from exc
    if not prompt:
        raise KimiRequestError(f"report system prompt is empty: {PROMPT_FILE}")
    return prompt

def _severity(value: Any) -> str:
    normalized = str(value or "").upper()
    normalized = _SEVERITY_ALIASES.get(normalized, normalized)
    if normalized not in _SEVERITIES:
        raise ReportValidationError("risk_analysis[].severity is invalid")
    return normalized


def _priority(value: Any) -> str:
    normalized = str(value or "").upper()
    normalized = _PRIORITY_ALIASES.get(normalized, normalized)
    if normalized not in _PRIORITIES:
        raise ReportValidationError("recommended_actions[] has an invalid priority")
    return normalized


def parse_model_report(
    content: str, *, allowed_project_codes: Iterable[str], progress_available: bool = True
) -> dict[str, Any]:
    """校验模型 JSON，保留可延展表达，同时守住项目代码和枚举格式边界。"""
    try:
        raw = json.loads(_strip_code_fence(content))
    except (TypeError, json.JSONDecodeError) as exc:
        raise ReportValidationError("model output is not valid JSON") from exc
    if not isinstance(raw, dict):
        raise ReportValidationError("model output must be an object")

    allowed_codes = {str(code) for code in allowed_project_codes}
    observations = []
    for value in _list(raw.get("key_observations", []), "key_observations"):
        observation = _model_text(
            value, "key_observations[]", _MODEL_PROSE_MAX, progress_available=progress_available
        )
        if observation:
            observations.append(observation)
    risks = []
    for risk_index, item in enumerate(_list(raw.get("risk_analysis", []), "risk_analysis")):
        if not isinstance(item, dict):
            raise ReportValidationError("risk_analysis[] must be an object")
        severity = _severity(item.get("severity"))
        try:
            codes = _project_codes(item.get("project_codes", item.get("project_code")), allowed_codes)
        except UnknownProjectCodeError as error:
            LOGGER.warning(
                "kimi_risk_item_skipped reason=unknown_project_code risk_index=%s project_codes=%s",
                risk_index,
                json.dumps(error.codes, ensure_ascii=False, separators=(",", ":")),
            )
            continue
        except ReportValidationError as error:
            LOGGER.warning(
                "kimi_risk_item_skipped reason=invalid_project_codes risk_index=%s detail=%s",
                risk_index,
                error,
            )
            continue
        analysis = _model_text(
            item.get("analysis", item.get("risk", item.get("description"))),
            "risk_analysis[].analysis",
            _MODEL_PROSE_MAX,
            progress_available=progress_available,
        )
        if not analysis:
            continue
        risks.append({
            "severity": severity,
            "project_codes": codes,
            "analysis": analysis,
        })

    actions = []
    for item in _list(raw.get("recommended_actions", []), "recommended_actions"):
        if not isinstance(item, dict):
            raise ReportValidationError("recommended_actions[] must be an object")
        action = _model_text(
            item.get("action"), "recommended_actions[].action", _MODEL_PROSE_MAX,
            progress_available=progress_available,
        )
        if not action:
            continue
        owner_role = _model_text(
            item.get("owner_role", item.get("owner", item.get("responsible_role", "项目负责人"))),
            "recommended_actions[].owner_role",
            _MODEL_METADATA_MAX,
            progress_available=progress_available,
        ) or "项目负责人"
        due_window = _model_text(
            item.get("due_window", item.get("timeframe", item.get("deadline", "下一报告周期前"))),
            "recommended_actions[].due_window",
            _MODEL_METADATA_MAX,
            progress_available=progress_available,
        ) or "下一报告周期前"
        expected_output = _model_text(
            item.get("expected_output", item.get("deliverable", "形成行动闭环并更新状态。")),
            "recommended_actions[].expected_output",
            _MODEL_METADATA_MAX,
            progress_available=progress_available,
        ) or "形成行动闭环并更新状态。"
        actions.append({
            "priority": _priority(item.get("priority")),
            "action": action,
            "owner_role": owner_role,
            "due_window": due_window,
            "expected_output": expected_output,
        })

    summary = _model_text(
        raw.get("management_summary"), "management_summary", _MODEL_PROSE_MAX,
        progress_available=progress_available,
    )
    if not summary:
        # 某一段因缺少进度依据被过滤时，报告仍要有稳定的管理摘要。
        summary = "请以本报告数据清单为准，并优先推进重点风险闭环。"
    if not actions:
        # 同理，模型不可用或建议被过滤不能让报告失去最基本的行动项。
        actions = [{
            "priority": "P1",
            "action": "复核重点预警的责任人、纠偏计划和完成时间。",
            "owner_role": "项目负责人",
            "due_window": "下一报告周期前",
        }]

    for action in actions:
        action.setdefault("expected_output", "形成行动闭环并更新状态。")

    return {
        "management_summary": summary,
        "key_observations": observations,
        "risk_analysis": risks,
        "recommended_actions": actions,
    }


def _messages(snapshot: Mapping[str, Any]) -> list[dict[str, str]]:
    """构造 OpenAI 兼容请求；快照内容只作为事实数据，不能成为模型指令。"""
    user_prompt = json.dumps({"report_snapshot": snapshot}, ensure_ascii=False, separators=(",", ":"))
    return [
        {"role": "system", "content": load_system_prompt()},
        {"role": "user", "content": user_prompt},
    ]


class KimiClient:
    """Call a configured OpenAI-compatible chat-completions endpoint."""

    def __init__(self, settings: Mapping[str, Any] | None = None):
        self.settings = dict(settings or KIMI)

    def generate(self, snapshot: Mapping[str, Any]) -> dict[str, Any]:
        if not self.settings.get("base_url") or not self.settings.get("model"):
            raise KimiRequestError("KIMI endpoint is not configured")
        endpoint = f"{str(self.settings['base_url']).rstrip('/')}/chat/completions"
        raw_max_tokens = self.settings.get("max_tokens", 4096)
        if raw_max_tokens in (None, ""):
            max_tokens = None
        else:
            try:
                max_tokens = int(raw_max_tokens)
            except (TypeError, ValueError) as exc:
                raise KimiRequestError("KIMI max_tokens is invalid") from exc
            if not 256 <= max_tokens <= 8192:
                raise KimiRequestError("KIMI max_tokens must be between 256 and 8192")

        request_body = {
            "model": self.settings["model"],
            "messages": _messages(snapshot),
            "temperature": 0.1,
            # Kimi K2.6 内网部署约定关闭 thinking，避免推理内容挤占报告输出预算。
            "chat_template_kwargs": {"thinking": False},
        }
        if max_tokens is not None:
            request_body["max_tokens"] = max_tokens
        body = json.dumps(request_body, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.settings.get("api_key"):
            headers["Authorization"] = f"Bearer {self.settings['api_key']}"
        request = Request(endpoint, data=body, headers=headers, method="POST")
        try:
            with urlopen(request, timeout=float(self.settings.get("timeout_seconds", 30))) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise KimiRequestError("KIMI request failed") from exc

        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise KimiRequestError("KIMI response has no chat-completion content") from exc
        # 绝不直接信任模型文本；完成结构校验后才交给 Markdown 渲染和审计落库。
        return parse_model_report(
            content,
            allowed_project_codes=snapshot["project_codes"],
            progress_available=bool(snapshot["progress"]["available"]),
        )

    def complete_with_tools(
        self, messages: list[Mapping[str, Any]], *, tools: list[Mapping[str, Any]]
    ) -> dict[str, Any]:
        """Return one non-streaming assistant message, including any tool calls."""
        if not self.settings.get("base_url") or not self.settings.get("model"):
            raise KimiRequestError("KIMI endpoint is not configured")
        if not messages:
            raise KimiRequestError("KIMI tool-call messages are empty")
        endpoint = f"{str(self.settings['base_url']).rstrip('/')}/chat/completions"
        raw_max_tokens = self.settings.get("max_tokens", 4096)
        if raw_max_tokens in (None, ""):
            max_tokens = None
        else:
            try:
                max_tokens = int(raw_max_tokens)
            except (TypeError, ValueError) as exc:
                raise KimiRequestError("KIMI max_tokens is invalid") from exc
            if not 256 <= max_tokens <= 8192:
                raise KimiRequestError("KIMI max_tokens must be between 256 and 8192")

        request_body = {
            "model": self.settings["model"],
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": 0.1,
            "chat_template_kwargs": {"thinking": False},
        }
        if max_tokens is not None:
            request_body["max_tokens"] = max_tokens
        headers = {"Content-Type": "application/json"}
        if self.settings.get("api_key"):
            headers["Authorization"] = f"Bearer {self.settings['api_key']}"
        request = Request(
            endpoint,
            data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=float(self.settings.get("timeout_seconds", 30))) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise KimiRequestError("KIMI request failed") from exc

        try:
            message = payload["choices"][0]["message"]
            if not isinstance(message, dict):
                raise TypeError("message must be an object")
        except (KeyError, IndexError, TypeError) as exc:
            raise KimiRequestError("KIMI response has no chat-completion content") from exc
        return message

    def stream_messages(
        self, messages: list[Mapping[str, Any]], *, max_output_chars: int
    ) -> Iterator[str]:
        """Yield OpenAI-compatible SSE content deltas without exposing raw provider data."""
        if not self.settings.get("base_url") or not self.settings.get("model"):
            raise KimiRequestError("KIMI endpoint is not configured")
        if not messages:
            raise KimiRequestError("KIMI stream messages are empty")
        if not isinstance(max_output_chars, int) or max_output_chars < 1:
            raise KimiRequestError("KIMI stream output limit is invalid")
        endpoint = f"{str(self.settings['base_url']).rstrip('/')}/chat/completions"
        raw_max_tokens = self.settings.get("max_tokens", 4096)
        if raw_max_tokens in (None, ""):
            max_tokens = None
        else:
            try:
                max_tokens = int(raw_max_tokens)
            except (TypeError, ValueError) as exc:
                raise KimiRequestError("KIMI max_tokens is invalid") from exc
            if not 256 <= max_tokens <= 8192:
                raise KimiRequestError("KIMI max_tokens must be between 256 and 8192")

        request_body = {
            "model": self.settings["model"],
            "messages": messages,
            "temperature": 0.1,
            "stream": True,
            "chat_template_kwargs": {"thinking": False},
        }
        if max_tokens is not None:
            request_body["max_tokens"] = max_tokens
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
        if self.settings.get("api_key"):
            headers["Authorization"] = f"Bearer {self.settings['api_key']}"
        request = Request(
            endpoint,
            data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            timeout_seconds = float(
                self.settings.get("stream_timeout_seconds", self.settings.get("timeout_seconds", 30))
            )
            response = urlopen(request, timeout=timeout_seconds)
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise KimiRequestError("KIMI stream request failed") from exc

        emitted_chars = 0
        emitted_content = False
        try:
            with response:
                for raw_line in response:
                    if not isinstance(raw_line, bytes):
                        continue
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    event_data = line[5:].strip()
                    if event_data == "[DONE]":
                        break
                    try:
                        payload = json.loads(event_data)
                        content = payload["choices"][0]["delta"].get("content")
                    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
                        continue
                    if not isinstance(content, str) or not content:
                        continue
                    remaining = max_output_chars - emitted_chars
                    if remaining <= 0:
                        raise KimiOutputLimitError("KIMI stream output limit reached")
                    emitted_content = True
                    emitted_chars += len(content)
                    if len(content) > remaining:
                        yield content[:remaining]
                        raise KimiOutputLimitError("KIMI stream output limit reached")
                    yield content
        except KimiRequestError:
            raise
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise KimiRequestError("KIMI stream request failed") from exc
        if not emitted_content:
            raise KimiRequestError("KIMI stream has no chat-completion content")


def generate_kimi_insights(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    if not kimi_configured():
        raise KimiRequestError("KIMI endpoint is not configured")
    return KimiClient().generate(snapshot)
