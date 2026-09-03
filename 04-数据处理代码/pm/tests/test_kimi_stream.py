"""Streaming contract tests for the existing OpenAI-compatible KIMI client."""
import json
import unittest
from unittest.mock import patch

from reporting.kimi import KimiClient, KimiOutputLimitError


class _StreamingResponse:
    def __init__(self, lines):
        self._lines = lines

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def __iter__(self):
        return iter(self._lines)


class KimiStreamingTests(unittest.TestCase):
    def setUp(self):
        self.settings = {
            "base_url": "http://kimi.internal/v1",
            "model": "internal-kimi",
            "api_key": "test-key",
            "stream_timeout_seconds": 60,
            "max_tokens": 512,
        }

    def test_stream_messages_parses_delta_lines_and_done_marker(self):
        response = _StreamingResponse([
            b': keepalive\n',
            'data: {"choices":[{"delta":{"content":"当前有"}}]}\n\n'.encode("utf-8"),
            'data: {"choices":[{"delta":{"content":"2 项风险。"}}]}\n\n'.encode("utf-8"),
            b'data: [DONE]\n\n',
        ])
        with patch("reporting.kimi.urlopen", return_value=response) as opener:
            chunks = list(KimiClient(self.settings).stream_messages([
                {"role": "user", "content": "请分析风险"},
            ], max_output_chars=100))

        self.assertEqual(chunks, ["当前有", "2 项风险。"])
        request = opener.call_args.args[0]
        self.assertEqual(request.full_url, "http://kimi.internal/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        self.assertIn(b'"stream": true', request.data)

    def test_stream_messages_stops_at_configured_output_limit(self):
        response = _StreamingResponse([
            b'data: {"choices":[{"delta":{"content":"12345"}}]}\n',
            b'data: {"choices":[{"delta":{"content":"67890"}}]}\n',
        ])
        with patch("reporting.kimi.urlopen", return_value=response):
            with self.assertRaises(KimiOutputLimitError):
                list(KimiClient(self.settings).stream_messages([
                    {"role": "user", "content": "请分析风险"},
                ], max_output_chars=8))


    def test_complete_with_tools_sends_tools_and_returns_tool_call_message(self):
        response = _StreamingResponse([])
        response.read = lambda: json.dumps({
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [{
                        "id": "call_001",
                        "type": "function",
                        "function": {
                            "name": "rank_projects",
                            "arguments": '{"metric":"team_size"}',
                        },
                    }],
                },
            }],
        }).encode("utf-8")
        tools = [{
            "type": "function",
            "function": {
                "name": "rank_projects",
                "description": "Rank projects by one allowed metric.",
                "parameters": {"type": "object", "properties": {}},
            },
        }]
        messages = [{"role": "user", "content": "Which project has the largest team?"}]

        with patch("reporting.kimi.urlopen", return_value=response) as opener:
            message = KimiClient(self.settings).complete_with_tools(messages, tools=tools)

        self.assertEqual(message["role"], "assistant")
        self.assertIsNone(message["content"])
        self.assertEqual(message["tool_calls"][0]["function"]["name"], "rank_projects")
        request_body = json.loads(opener.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(request_body["messages"], messages)
        self.assertEqual(request_body["tools"], tools)
        self.assertEqual(request_body["tool_choice"], "auto")
        self.assertFalse(request_body["chat_template_kwargs"]["thinking"])
        self.assertEqual(request_body["max_tokens"], 512)
        self.assertNotIn("stream", request_body)

    def test_stream_messages_keeps_tool_call_history_with_null_content(self):
        response = _StreamingResponse([
            b'data: {"choices":[{"delta":{"content":"answer"}}]}\n',
            b'data: [DONE]\n',
        ])
        messages = [
            {"role": "user", "content": "Which project has the largest team?"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": "call_001",
                    "type": "function",
                    "function": {"name": "rank_projects", "arguments": "{}"},
                }],
            },
            {"role": "tool", "tool_call_id": "call_001", "content": "[]"},
        ]

        with patch("reporting.kimi.urlopen", return_value=response) as opener:
            chunks = list(KimiClient(self.settings).stream_messages(messages, max_output_chars=100))

        self.assertEqual(chunks, ["answer"])
        request_body = json.loads(opener.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(request_body["messages"], messages)


if __name__ == "__main__":
    unittest.main()
