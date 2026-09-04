"""Minimal DingTalk enterprise-robot client for Markdown, PNG, XLSX and ZIP messages."""
from __future__ import annotations

import json
import re
from typing import Any, Mapping
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4


TOKEN_PATH = "/oauth2/accessToken"
OTO_MESSAGE_PATH = "/robot/oToMessages/batchSend"
MEDIA_UPLOAD_URL = "https://oapi.dingtalk.com/media/upload"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
ZIP_SIGNATURE = b"PK\x03\x04"

# DingTalk's ``sampleFile`` whitelists fileType values; only these two are used.
_FILE_SPECS = {
    "xlsx": (
        ZIP_SIGNATURE,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "F7 export artifact is not a valid XLSX file.",
    ),
    "zip": (ZIP_SIGNATURE, "application/zip", "Gantt file artifact is not a valid ZIP file."),
}


class DingTalkRobotError(RuntimeError):
    """Raised without embedding credentials or remote response content."""


class DingTalkRobotClient:
    """Use the enterprise robot APIs without persisting credentials or media locally."""

    def __init__(self, settings: Mapping[str, Any]):
        self.settings = dict(settings)
        self._access_token: str | None = None
        required = ("app_key", "app_secret", "robot_code")
        if any(not str(self.settings.get(key) or "").strip() for key in required):
            raise DingTalkRobotError("DingTalk robot credentials are not configured.")
        recipients = tuple(str(value).strip() for value in self.settings.get("recipient_user_ids", ()) if str(value).strip())
        self.recipients = recipients
        self.api_base = str(self.settings.get("api_base") or "https://api.dingtalk.com/v1.0").rstrip("/")

    @staticmethod
    def _read_json(response) -> dict[str, Any]:
        try:
            payload = json.loads(response.read().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DingTalkRobotError("DingTalk API returned an invalid response.") from exc
        if not isinstance(payload, dict):
            raise DingTalkRobotError("DingTalk API returned an invalid response.")
        if payload.get("errcode") not in (None, 0):
            raise DingTalkRobotError("DingTalk API rejected the request.")
        return payload

    @staticmethod
    def _http_error(operation: str, error: HTTPError) -> DingTalkRobotError:
        """Expose a bounded provider code without retaining remote response content."""
        provider_code = None
        try:
            payload = json.loads(error.read().decode("utf-8"))
            candidate = payload.get("code") or payload.get("errcode") if isinstance(payload, dict) else None
            if isinstance(candidate, (str, int)) and re.fullmatch(r"[A-Za-z0-9._-]{1,200}", str(candidate)):
                provider_code = str(candidate)
        except (UnicodeDecodeError, json.JSONDecodeError, OSError):
            pass
        detail = f"HTTP {error.code}"
        if provider_code:
            detail += f", code {provider_code}"
        return DingTalkRobotError(f"DingTalk {operation} request rejected ({detail}).")

    def _get_access_token(self) -> str:
        if self._access_token:
            return self._access_token
        request = Request(
            self.api_base + TOKEN_PATH,
            data=json.dumps({
                "appKey": self.settings["app_key"],
                "appSecret": self.settings["app_secret"],
            }).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=20) as response:
                payload = self._read_json(response)
        except DingTalkRobotError:
            raise
        except HTTPError as exc:
            raise self._http_error("access token", exc) from exc
        except Exception as exc:
            raise DingTalkRobotError("DingTalk access token request failed.") from exc
        token = payload.get("accessToken")
        if not isinstance(token, str) or not token:
            raise DingTalkRobotError("DingTalk access token response is invalid.")
        self._access_token = token
        return token

    def _post_message(
        self, msg_key: str, msg_param: dict[str, Any], recipients: tuple[str, ...] | None = None
    ) -> str:
        target_users = recipients or self.recipients
        if not target_users:
            raise DingTalkRobotError("DingTalk message recipients are not configured.")
        request = Request(
            self.api_base + OTO_MESSAGE_PATH,
            data=json.dumps({
                "robotCode": self.settings["robot_code"],
                "userIds": list(target_users),
                "msgKey": msg_key,
                "msgParam": json.dumps(msg_param, ensure_ascii=False, separators=(",", ":")),
            }, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-acs-dingtalk-access-token": self._get_access_token(),
            },
        )
        try:
            with urlopen(request, timeout=30) as response:
                payload = self._read_json(response)
        except DingTalkRobotError:
            raise
        except HTTPError as exc:
            raise self._http_error("message delivery", exc) from exc
        except Exception as exc:
            raise DingTalkRobotError("DingTalk message delivery failed.") from exc
        if payload.get("invalidStaffIdList"):
            raise DingTalkRobotError("DingTalk message recipient was rejected.")
        if payload.get("flowControlledStaffIdList"):
            raise DingTalkRobotError("DingTalk message recipient was rate limited.")
        process_key = payload.get("processQueryKey")
        if not isinstance(process_key, str) or not process_key:
            raise DingTalkRobotError("DingTalk message response is invalid.")
        return process_key

    def send_markdown(self, title: str, markdown: str, *, recipients: tuple[str, ...] | None = None) -> str:
        """Send the complete audited report without silently changing its content."""
        if not title.strip() or not markdown.strip():
            raise DingTalkRobotError("DingTalk Markdown message must not be empty.")
        return self._post_message("sampleMarkdown", {"title": title, "text": markdown}, recipients)

    def _upload_png(self, file_name: str, image_png: bytes) -> str:
        if not image_png.startswith(PNG_SIGNATURE):
            raise DingTalkRobotError("Gantt artifact is not a PNG image.")
        boundary = f"----pm-dingtalk-{uuid4().hex}"
        body = b"".join((
            f"--{boundary}\r\n".encode("ascii"),
            f'Content-Disposition: form-data; name="media"; filename="{file_name}"\r\n'.encode("utf-8"),
            b"Content-Type: image/png\r\n\r\n",
            image_png,
            f"\r\n--{boundary}--\r\n".encode("ascii"),
        ))
        query = urlencode({"access_token": self._get_access_token(), "type": "image"})
        request = Request(
            f"{MEDIA_UPLOAD_URL}?{query}",
            data=body,
            method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urlopen(request, timeout=60) as response:
                payload = self._read_json(response)
        except DingTalkRobotError:
            raise
        except HTTPError as exc:
            raise self._http_error("image upload", exc) from exc
        except Exception as exc:
            raise DingTalkRobotError("DingTalk image upload failed.") from exc
        media_id = payload.get("media_id") or payload.get("mediaId")
        if not isinstance(media_id, str) or not media_id:
            raise DingTalkRobotError("DingTalk image upload response is invalid.")
        return media_id

    def send_png(
        self, file_name: str, image_png: bytes, *, recipients: tuple[str, ...] | None = None
    ) -> str:
        """Upload a generated PNG directly from memory, then send it to configured users."""
        return self._post_message(
            "sampleImageMsg", {"photoURL": self._upload_png(file_name, image_png)}, recipients
        )

    def _upload_file(self, file_name: str, file_bytes: bytes, *, content_type: str, signature: bytes, error: str) -> str:
        """Upload one file from memory; no temporary file is retained locally."""
        if not file_name.strip() or not isinstance(file_bytes, bytes) or not file_bytes.startswith(signature):
            raise DingTalkRobotError(error)
        boundary = f"----pm-dingtalk-{uuid4().hex}"
        body = b"".join((
            f"--{boundary}\r\n".encode("ascii"),
            f'Content-Disposition: form-data; name="media"; filename="{file_name}"\r\n'.encode("utf-8"),
            f"Content-Type: {content_type}\r\n\r\n".encode("ascii"),
            file_bytes,
            f"\r\n--{boundary}--\r\n".encode("ascii"),
        ))
        query = urlencode({"access_token": self._get_access_token(), "type": "file"})
        request = Request(
            f"{MEDIA_UPLOAD_URL}?{query}",
            data=body,
            method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urlopen(request, timeout=60) as response:
                payload = self._read_json(response)
        except DingTalkRobotError:
            raise
        except HTTPError as exc:
            raise self._http_error("file upload", exc) from exc
        except Exception as exc:
            raise DingTalkRobotError("DingTalk file upload failed.") from exc
        media_id = payload.get("media_id") or payload.get("mediaId")
        if not isinstance(media_id, str) or not media_id:
            raise DingTalkRobotError("DingTalk file upload response is invalid.")
        return media_id

    def send_file(
        self,
        file_name: str,
        file_bytes: bytes,
        *,
        recipients: tuple[str, ...] | None = None,
        file_type: str = "xlsx",
    ) -> str:
        """Upload and send one XLSX or ZIP file as a documented ``sampleFile`` message."""
        spec = _FILE_SPECS.get(file_type)
        if spec is None:
            raise DingTalkRobotError("DingTalk file message type is not supported.")
        signature, content_type, error = spec
        media_id = self._upload_file(
            file_name, file_bytes, content_type=content_type, signature=signature, error=error
        )
        return self._post_message(
            "sampleFile",
            {"mediaId": media_id, "fileName": file_name, "fileType": file_type},
            recipients,
        )
