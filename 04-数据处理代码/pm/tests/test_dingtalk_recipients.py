"""Tests for resolving DingTalk recipients from the YiDa push-recipient form."""
import unittest


class _FakeYidaClient:
    def fetch_all(self, form_uuid):
        self.form_uuid = form_uuid
        return [
            {
                "data": {
                    "employeeField_mt6o071d": ["display-user-1", "display-user-2"],
                    "employeeField_mt6o071d_id": ["report-user-1", "report-user-2", "report-user-1"],
                    "radioField_mt6s9n3x": "AI-week-report",
                    "selectField_mt6s9n3w": None,
                }
            },
            {
                "data": {
                    "employeeField_mt6o071d": ["display-chart-user-1", "display-chart-user-2"],
                    "employeeField_mt6o071d_id": ["chart-user-1", "chart-user-2"],
                    "radioField_mt6s9n3x": "甘特图",
                    "selectField_mt6s9n3w": "AC051",
                }
            },
            {
                "data": {
                    "employeeField_mt6o071d": ["display-monthly-user"],
                    "employeeField_mt6o071d_id": ["monthly-user"],
                    "radioField_mt6s9n3x": "AI-month-report",
                    "selectField_mt6s9n3w": None,
                }
            },
            {
                "data": {
                    "employeeField_mt6o071d": ["display-export-user"],
                    "employeeField_mt6o071d_id": ["export-user"],
                    "radioField_mt6s9n3x": "导出F7",
                    "selectField_mt6s9n3w": "AC051",
                }
            },
            {
                "data": {
                    "employeeField_mt6o071d": ["display-ignored-user"],
                    "employeeField_mt6o071d_id": ["ignored-user"],
                    "radioField_mt6s9n3x": "甘特图",
                    "selectField_mt6s9n3w": None,
                }
            },
            {
                "data": {
                    "employeeField_mt6o071d": ["display-dashboard-user"],
                    "employeeField_mt6o071d_id": ["dashboard-user"],
                    "radioField_mt6s9n3x": "dashboard",
                    "selectField_mt6s9n3w": None,
                }
            },
        ]


class DingTalkRecipientTests(unittest.TestCase):
    """Report and project-bound chart audiences are independent YiDa routes."""

    def test_resolves_report_and_project_bound_gantt_recipients(self):
        from dingtalk.recipients import PUSH_RECIPIENT_FORM_UUID, resolve_recipient_routes

        client = _FakeYidaClient()
        routes = resolve_recipient_routes(client=client)

        self.assertEqual(client.form_uuid, PUSH_RECIPIENT_FORM_UUID)
        self.assertEqual(routes.report_recipient_user_ids, ("report-user-1", "report-user-2"))
        self.assertEqual(routes.monthly_report_recipient_user_ids, ("monthly-user",))
        self.assertEqual(
            routes.gantt_recipient_user_ids_by_project,
            {"AC051": ("chart-user-1", "chart-user-2")},
        )
        self.assertEqual(
            routes.f7_export_recipient_user_ids_by_project,
            {"AC051": ("export-user",)},
        )

    def test_resolves_dashboard_users_from_the_same_type_field(self):
        from dingtalk.recipients import resolve_dashboard_user_ids

        self.assertEqual(
            resolve_dashboard_user_ids(client=_FakeYidaClient()),
            ("dashboard-user",),
        )
