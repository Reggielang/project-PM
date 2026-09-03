"""Read report, Gantt, and F7-export audiences from the YiDa recipient form."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from etl import build_client


PUSH_RECIPIENT_FORM_UUID = "FORM-83D030CFDE59496E92E0A916E2B5CF37NK7L"
RECIPIENT_FIELD_ID = "employeeField_mt6o071d"
RECIPIENT_USER_ID_FIELD_ID = RECIPIENT_FIELD_ID + "_id"
PROJECT_FIELD_ID = "selectField_mt6s9n3w"
DELIVERY_TYPE_FIELD_ID = "radioField_mt6s9n3x"
REPORT_DELIVERY_TYPE = "AI-week-report"
MONTHLY_REPORT_DELIVERY_TYPE = "AI-month-report"
GANTT_DELIVERY_TYPE = "甘特图"
F7_EXPORT_DELIVERY_TYPE = "导出F7"
DASHBOARD_ACCESS_TYPE = "dashboard"


@dataclass(frozen=True)
class RecipientRoutes:
    """The resolved audiences used by one delivery task; values are DingTalk user IDs."""

    report_recipient_user_ids: tuple[str, ...]
    gantt_recipient_user_ids_by_project: dict[str, tuple[str, ...]]
    f7_export_recipient_user_ids_by_project: dict[str, tuple[str, ...]] = field(
        default_factory=dict
    )
    monthly_report_recipient_user_ids: tuple[str, ...] = ()


def _value(value: Any) -> str:
    """Normalize YiDa SelectField/RadioField values without relying on display labels."""
    if isinstance(value, dict):
        value = value.get("value")
    return str(value or "").strip()


def _user_ids(value: Any) -> tuple[str, ...]:
    """Extract opaque DingTalk user IDs from the YiDa EmployeeField representation."""
    values = value if isinstance(value, list) else [value]
    output: list[str] = []
    for item in values:
        if isinstance(item, dict):
            item = item.get("userId") or item.get("userid") or item.get("id")
        user_id = str(item or "").strip()
        if user_id and user_id not in output:
            output.append(user_id)
    return tuple(output)


def _append_unique(current: tuple[str, ...], added: tuple[str, ...]) -> tuple[str, ...]:
    """Keep form row order while preventing duplicate delivery rows for one user."""
    return tuple((*current, *(user_id for user_id in added if user_id not in current)))


def resolve_dashboard_user_ids(client: Any | None = None) -> tuple[str, ...]:
    """Read the people allowed to open the dashboard from the shared YiDa form."""
    allowed: tuple[str, ...] = ()
    for instance in (client or build_client()).fetch_all(PUSH_RECIPIENT_FORM_UUID):
        data = instance.get("data") or {}
        if _value(data.get(DELIVERY_TYPE_FIELD_ID)).casefold() != DASHBOARD_ACCESS_TYPE.casefold():
            continue
        # Dashboard access is intentionally person-scoped in phase one.  The
        # project field is ignored so one row grants access to the cockpit.
        allowed = _append_unique(allowed, _user_ids(data.get(RECIPIENT_USER_ID_FIELD_ID)))
    return allowed


def resolve_recipient_routes(client: Any | None = None) -> RecipientRoutes:
    """Load the current recipient form for report, Gantt, and F7 export routes."""
    report_recipients: tuple[str, ...] = ()
    monthly_report_recipients: tuple[str, ...] = ()
    gantt_recipients: dict[str, tuple[str, ...]] = {}
    f7_export_recipients: dict[str, tuple[str, ...]] = {}
    for instance in (client or build_client()).fetch_all(PUSH_RECIPIENT_FORM_UUID):
        data = instance.get("data") or {}
        # YiDa EmployeeField stores display text in the base field and the
        # actual DingTalk staff IDs in the paired ``_id`` field. Sending the
        # display text would be accepted by neither the robot API nor audit.
        recipients = _user_ids(data.get(RECIPIENT_USER_ID_FIELD_ID))
        delivery_type = _value(data.get(DELIVERY_TYPE_FIELD_ID))
        if delivery_type == REPORT_DELIVERY_TYPE:
            report_recipients = _append_unique(report_recipients, recipients)
        elif delivery_type == MONTHLY_REPORT_DELIVERY_TYPE:
            monthly_report_recipients = _append_unique(monthly_report_recipients, recipients)
        elif delivery_type in {GANTT_DELIVERY_TYPE, F7_EXPORT_DELIVERY_TYPE}:
            project_code = _value(data.get(PROJECT_FIELD_ID))
            if project_code:
                target = (
                    gantt_recipients
                    if delivery_type == GANTT_DELIVERY_TYPE
                    else f7_export_recipients
                )
                target[project_code] = _append_unique(
                    target.get(project_code, ()), recipients
                )
    return RecipientRoutes(
        report_recipient_user_ids=report_recipients,
        gantt_recipient_user_ids_by_project=gantt_recipients,
        f7_export_recipient_user_ids_by_project=f7_export_recipients,
        monthly_report_recipient_user_ids=monthly_report_recipients,
    )
