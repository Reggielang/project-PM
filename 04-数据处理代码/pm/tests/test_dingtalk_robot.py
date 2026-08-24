"""Contract tests for DingTalk enterprise robot outbound calls."""
import json
import unittest
from unittest.mock import patch

from dingtalk.robot import DingTalkRobotClient


class _Response:
    def __init__(self, payload):
        self.payload = payload

    def read(self):
        return json.dumps(self.payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False


class DingTalkRobotTests(unittest.TestCase):
    """The robot client sends only documented message payloads over HTTPS."""

    @patch("dingtalk.robot.urlopen")
    def test_sends_markdown_then_uploaded_png_to_one_recipient(self, urlopen):
        urlopen.side_effect = [
            _Response({"accessToken": "access-token"}),
            _Response({"processQueryKey": "report-message"}),
            _Response({"media_id": "@media-id"}),
            _Response({"processQueryKey": "chart-message"}),
        ]
        client = DingTalkRobotClient({
            "app_key": "app-key",
            "app_secret": "app-secret",
            "robot_code": "robot-code",
            "recipient_user_ids": ("user-001",),
        })

        report_key = client.send_markdown("项目整体周报", "# 周报")
        chart_key = client.send_png("chart.png", b"\x89PNG\r\n\x1a\nchart")

        self.assertEqual(report_key, "report-message")
        self.assertEqual(chart_key, "chart-message")
        self.assertEqual(urlopen.call_count, 4)
        send_request = urlopen.call_args_list[1].args[0]
        self.assertEqual(send_request.full_url, "https://api.dingtalk.com/v1.0/robot/oToMessages/batchSend")
        send_body = json.loads(send_request.data.decode("utf-8"))
        self.assertEqual(send_body["robotCode"], "robot-code")
        self.assertEqual(send_body["userIds"], ["user-001"])
        self.assertEqual(send_body["msgKey"], "sampleMarkdown")
        self.assertEqual(json.loads(send_body["msgParam"])["text"], "# 周报")
        upload_request = urlopen.call_args_list[2].args[0]
        self.assertTrue(upload_request.full_url.startswith("https://oapi.dingtalk.com/media/upload?"))
        self.assertIn(b"\x89PNG\r\n\x1a\nchart", upload_request.data)
        image_request = urlopen.call_args_list[3].args[0]
        image_body = json.loads(image_request.data.decode("utf-8"))
        self.assertEqual(image_body["msgKey"], "sampleImageMsg")
        self.assertEqual(json.loads(image_body["msgParam"])["photoURL"], "@media-id")
