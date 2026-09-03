"""Streaming contract tests for the existing OpenAI-compatible KIMI client."""
import io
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


if __name__ == "__main__":
    unittest.main()
