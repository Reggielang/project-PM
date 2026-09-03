"""Tests for per-person dashboard authentication and dashboard permission."""
import base64
import io
import json
import urllib.error
import unittest
from unittest.mock import patch


class DashboardAuthTests(unittest.TestCase):
    def test_http_error_keeps_only_bounded_provider_code(self):
        from dashboard.auth import DashboardAuthError, _request_json

        upstream_error = urllib.error.HTTPError(
            "https://api.dingtalk.com/v1.0/oauth2/userAccessToken",
            400,
            "Bad Request",
            hdrs=None,
            fp=io.BytesIO(b'{"code":"invalidClientIdOrSecret","message":"secret hidden"}'),
        )
        with patch("dashboard.auth.urllib.request.urlopen", side_effect=upstream_error):
            with self.assertRaises(DashboardAuthError) as context:
                _request_json("POST", "https://api.dingtalk.com/v1.0/oauth2/userAccessToken")

        self.assertEqual(context.exception.code, "DINGTALK_SSO_UPSTREAM")
        self.assertIn("HTTP 400", str(context.exception))
        self.assertIn("invalidClientIdOrSecret", str(context.exception))
        self.assertNotIn("secret hidden", str(context.exception))

    def test_session_round_trip_keeps_only_signed_identity(self):
        from dashboard.auth import DashboardPrincipal, decode_session, encode_session

        principal = DashboardPrincipal(
            user_id="union-001",
            display_name="张三",
            identifiers=("union-001", "open-001"),
        )
        token = encode_session(principal, secret="test-secret", now=1000)

        decoded = decode_session(token, secret="test-secret", now=1001)

        self.assertEqual(decoded.user_id, "union-001")
        self.assertEqual(decoded.display_name, "张三")
        self.assertEqual(decoded.identifiers, ("union-001", "open-001"))

    def test_session_rejects_tampering_and_expiration(self):
        from dashboard.auth import DashboardPrincipal, decode_session, encode_session

        token = encode_session(
            DashboardPrincipal("user-001", "张三", ("user-001",)),
            secret="test-secret",
            now=1000,
            max_age=10,
        )
        encoded, signature = token.split(".", 1)
        payload = json.loads(base64.urlsafe_b64decode(encoded + "=="))
        payload["uid"] = "user-evil"
        tampered_payload = base64.urlsafe_b64encode(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        ).decode().rstrip("=")

        self.assertIsNone(decode_session(tampered_payload + "." + signature, secret="test-secret", now=1001))
        self.assertIsNone(decode_session(token, secret="test-secret", now=1061))
        self.assertIsNone(decode_session("非法.payload", secret="test-secret", now=1001))

    def test_sso_client_exchanges_auth_code_and_extracts_multiple_identity_keys(self):
        from dashboard.auth import DingTalkSSOClient

        calls = []

        def fake_request(method, url, *, body=None, headers=None, timeout=0):
            calls.append((method, url, body, headers))
            if url.endswith("/oauth2/userAccessToken"):
                return {"accessToken": "user-token-001", "expireIn": 7200}
            if url.endswith("/oauth2/accessToken"):
                return {"accessToken": "app-token-001", "expireIn": 7200}
            if "/topapi/user/getbyunionid?" in url:
                return {"errcode": 0, "result": {"userid": "corp-user-001"}}
            return {"unionId": "union-001", "openId": "open-001", "nick": "张三"}

        client = DingTalkSSOClient(
            app_key="app-key",
            app_secret="app-secret",
            corp_id="corp-001",
            request_json=fake_request,
        )
        principal = client.exchange_auth_code("auth-code-001")

        self.assertEqual(principal.user_id, "corp-user-001")
        self.assertEqual(principal.identifiers, ("corp-user-001", "union-001", "open-001"))
        self.assertEqual(calls[0][0], "POST")
        self.assertEqual(calls[0][2]["clientId"], "app-key")
        self.assertEqual(calls[0][2]["code"], "auth-code-001")
        self.assertEqual(calls[1][3]["x-acs-dingtalk-access-token"], "user-token-001")
        self.assertEqual(calls[2][2]["appKey"], "app-key")
        self.assertEqual(calls[3][2]["unionid"], "union-001")

    def test_dashboard_permission_matches_any_canonical_identity(self):
        from dashboard.auth import DashboardPermissionChecker, DashboardPrincipal

        class FakeClient:
            def fetch_all(self, _form_uuid):
                return [{"data": {
                    "employeeField_mt6o071d_id": ["open-001"],
                    "radioField_mt6s9n3x": "dashboard",
                }}]

        checker = DashboardPermissionChecker(client_factory=lambda: FakeClient(), cache_ttl=0)

        self.assertTrue(checker.has_permission(
            DashboardPrincipal("union-001", "张三", ("union-001", "open-001"))
        ))
        self.assertFalse(checker.has_permission(
            DashboardPrincipal("union-002", "李四", ("union-002",))
        ))

    def test_permission_diagnostics_do_not_log_raw_identity(self):
        from dashboard.auth import DashboardPermissionChecker, DashboardPrincipal

        class FakeClient:
            def fetch_all(self, _form_uuid):
                return [{"data": {
                    "employeeField_mt6o071d_id": ["allowed-user"],
                    "radioField_mt6s9n3x": "Dashboard",
                }}]

        checker = DashboardPermissionChecker(client_factory=lambda: FakeClient(), cache_ttl=0)

        with self.assertLogs("dashboard.auth", level="INFO") as captured:
            self.assertFalse(checker.has_permission(DashboardPrincipal("current-user")))

        output = "\n".join(captured.output)
        self.assertIn("dashboard_permission_loaded", output)
        self.assertIn("dashboard_permission_denied", output)
        self.assertNotIn("allowed-user", output)
        self.assertNotIn("current-user", output)

    def test_authorization_url_contains_fixed_redirect_and_state(self):
        from dashboard.auth import build_authorization_url

        with patch.multiple(
            "config",
            DINGTALK_SSO_APP_KEY="app-key",
            DINGTALK_CORP_ID="corp-001",
            DINGTALK_SSO_REDIRECT_URI="https://pm.example.com/auth/dingtalk/callback",
            DINGTALK_SSO_AUTHORIZE_URL="https://login.dingtalk.com/oauth2/auth",
        ):
            url = build_authorization_url("state-001")

        self.assertIn("client_id=app-key", url)
        self.assertIn("redirect_uri=https%3A%2F%2Fpm.example.com%2Fauth%2Fdingtalk%2Fcallback", url)
        self.assertIn("scope=openid+corpid+Contact.User.Read", url)
        self.assertIn("state=state-001", url)


if __name__ == "__main__":
    unittest.main()
