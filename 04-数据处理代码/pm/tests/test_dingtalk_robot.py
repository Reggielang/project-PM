"""Contract tests for DingTalk enterprise robot outbound calls."""
import json
import unittest
from io import BytesIO
from urllib.error import HTTPError
from unittest.mock import patch

from dingtalk.robot import DingTalkRobotClient, DingTalkRobotError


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

    @patch("dingtalk.robot.urlopen")
    def test_surfaces_safe_provider_code_when_message_request_is_rejected(self, urlopen):
        """Keep the actionable provider code but never retain its response message."""
        urlopen.side_effect = [
            _Response({"accessToken": "access-token"}),
            HTTPError(
                "https://api.dingtalk.com/v1.0/robot/oToMessages/batchSend",
                400,
                "Bad Request",
                {},
                BytesIO(json.dumps({
                    "code": "invalidParameter.robotCode.notExsit",
                    "message": "robot does not exist",
                }).encode("utf-8")),
            ),
        ]
        client = DingTalkRobotClient({
            "app_key": "app-key",
            "app_secret": "app-secret",
            "robot_code": "robot-code",
            "recipient_user_ids": ("user-001",),
        })

        with self.assertRaisesRegex(
            DingTalkRobotError,
            r"HTTP 400, code invalidParameter\.robotCode\.notExsit",
        ) as raised:
            client.send_markdown("test", "message")

        self.assertNotIn("robot does not exist", str(raised.exception))

    @patch("dingtalk.robot.urlopen")
    def test_does_not_mark_a_provider_rejected_recipient_as_sent(self, urlopen):
        """A 200 response can still contain an invalid-recipient list."""
        urlopen.side_effect = [
            _Response({"accessToken": "access-token"}),
            _Response({"processQueryKey": "message-key", "invalidStaffIdList": ["hidden-user-id"]}),
        ]
        client = DingTalkRobotClient({
            "app_key": "app-key",
            "app_secret": "app-secret",
            "robot_code": "robot-code",
            "recipient_user_ids": ("user-001",),
        })

        with self.assertRaisesRegex(DingTalkRobotError, "message recipient was rejected"):
            client.send_markdown("test", "message")

    @patch("dingtalk.robot.urlopen")
    def test_sends_xlsx_as_sample_file_after_upload(self, urlopen):
        urlopen.side_effect = [
            _Response({"accessToken": "access-token"}),
            _Response({"media_id": "@xlsx-media-id"}),
            _Response({"processQueryKey": "file-message"}),
        ]
        client = DingTalkRobotClient({
            "app_key": "app-key",
            "app_secret": "app-secret",
            "robot_code": "robot-code",
            "recipient_user_ids": ("user-001",),
        })

        xlsx_bytes = b"PK" + bytes([3, 4]) + b"xlsx"
        result = client.send_file("F7-AC051.xlsx", xlsx_bytes)

        self.assertEqual(result, "file-message")
        upload_request = urlopen.call_args_list[1].args[0]
        self.assertIn(xlsx_bytes, upload_request.data)
        self.assertIn(b'type=file', upload_request.full_url.encode("ascii"))
        send_body = json.loads(urlopen.call_args_list[2].args[0].data.decode("utf-8"))
        self.assertEqual(send_body["msgKey"], "sampleFile")
        self.assertEqual(json.loads(send_body["msgParam"]), {
            "mediaId": "@xlsx-media-id",
            "fileName": "F7-AC051.xlsx",
            "fileType": "xlsx",
        })

    @patch("dingtalk.robot.urlopen")
    def test_sends_gantt_zip_as_sample_file_after_upload(self, urlopen):
        urlopen.side_effect = [
            _Response({"accessToken": "access-token"}),
            _Response({"media_id": "@zip-media-id"}),
            _Response({"processQueryKey": "file-message"}),
        ]
        client = DingTalkRobotClient({
            "app_key": "app-key",
            "app_secret": "app-secret",
            "robot_code": "robot-code",
            "recipient_user_ids": ("user-001",),
        })

        zip_bytes = b"PK" + bytes([3, 4]) + b"zipped-gantt"
        result = client.send_file("PA280-A-甘特图.zip", zip_bytes, recipients=("user-001",), file_type="zip")

        self.assertEqual(result, "file-message")
        upload_request = urlopen.call_args_list[1].args[0]
        self.assertIn(zip_bytes, upload_request.data)
        self.assertIn(b"application/zip", upload_request.data)
        self.assertIn(b'type=file', upload_request.full_url.encode("ascii"))
        send_body = json.loads(urlopen.call_args_list[2].args[0].data.decode("utf-8"))
        self.assertEqual(send_body["msgKey"], "sampleFile")
        self.assertEqual(json.loads(send_body["msgParam"]), {
            "mediaId": "@zip-media-id",
            "fileName": "PA280-A-甘特图.zip",
            "fileType": "zip",
        })

    def test_rejects_a_file_type_outside_the_dingtalk_whitelist(self):
        """DingTalk's sampleFile only whitelists xlsx/pdf/zip/rar/doc/docx; html is not among them."""
        client = DingTalkRobotClient({
            "app_key": "app-key",
            "app_secret": "app-secret",
            "robot_code": "robot-code",
            "recipient_user_ids": ("user-001",),
        })

        with self.assertRaisesRegex(DingTalkRobotError, "not supported"):
            client.send_file("chart.html", b"<!doctype html>", file_type="html")
