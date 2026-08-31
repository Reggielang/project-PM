"""Synchronize editable F7 task instances into the independent F8 form."""
from __future__ import annotations

import os
import time
from contextlib import contextmanager
from typing import Any, Mapping

from gantt.f7 import (
    F7_FORM_UUID,
    LEGACY_F7_FORM_UUID,
    _FLAT_F7_FIELDS,
    normalize_f7_form_data,
    normalize_f7_instance,
)
from yida.client import YidaClient, YidaError
from db import engine


F8_FORM_UUID = "FORM-41003C02F136422FA1D230482F32F36AZJ4F"
F8_FIELDS = {
    "sync_time": "dateField_mt70g1ft",
    "status": "selectField_mt70g1fs",
    "task_key": "textField_mt70g1fr",
    # The released F8 form retains one business-facing task field only.
    "work_content": "textField_mt6znzzo",
    "project_type": "selectField_mt6znzzm",
    "project_name": "selectField_mt6znzzl",
}
F8_ACTIVE_STATUS = os.environ.get("PM_F8_ACTIVE_STATUS", "有效")
F8_INACTIVE_STATUS = os.environ.get("PM_F8_INACTIVE_STATUS", "已失效")
_SYNC_LOCK_NAME = "pm_f7_f8_sync"


def _task_key(task: Mapping[str, Any]) -> str:
    """Build a stable key that survives text edits and row reordering."""
    row_identity = str(
        task.get("source_row_id") or task.get("source_row_number") or 0
    ).strip()
    return "{}|{}|{}".format(
        str(task.get("source_instance_id") or "").strip(),
        str(task.get("source_table_id") or "").strip(),
        row_identity,
    )


def _row_task_key(row: Mapping[str, Any]) -> str:
    data = row.get("data") or {}
    field_id = F8_FIELDS["task_key"]
    value = data.get(field_id)
    if value in (None, ""):
        value = data.get(field_id + "_value")
    return str(value or "").strip()


def _work_content(task: Mapping[str, Any]) -> str:
    """Build F2's single, project-scoped work-content dropdown value.

    The context makes duplicate task names unambiguous without adding a second
    F2 dropdown: new F7 rows become ``M1｜1.1｜项目调研`` while legacy rows
    retain their available stage context, such as ``工艺开发｜处方工艺确认``.
    """
    values = (
        task.get("milestone") or task.get("task_group"),
        task.get("sequence"),
        task.get("task_name"),
    )
    parts: list[str] = []
    for value in values:
        text = str(value or "").strip()
        if text and text not in parts:
            parts.append(text)
    return "｜".join(parts)


def _f8_data(task: Mapping[str, Any], *, sync_time_ms: int, status: str) -> dict[str, Any]:
    """Create the exact F8 payload for F2's one work-content selection."""
    data = {
        F8_FIELDS["sync_time"]: sync_time_ms,
        F8_FIELDS["status"]: status,
        F8_FIELDS["task_key"]: _task_key(task),
        F8_FIELDS["work_content"]: _work_content(task),
    }
    for role in ("project_type", "project_name"):
        value = task.get(role)
        if value not in (None, ""):
            data[F8_FIELDS[role]] = str(value)
    return data


def _client_from_config() -> YidaClient:
    from config import APP_KEY, APP_SECRET, APP_TYPE, SYSTEM_TOKEN, TOKEN_FILE, USER_ID

    return YidaClient(
        APP_KEY,
        APP_SECRET,
        APP_TYPE,
        SYSTEM_TOKEN,
        USER_ID,
        token_file=TOKEN_FILE,
    )


def _write(client: Any, inst_id: str, data: Mapping[str, Any]) -> None:
    status, body = client.put(F8_FORM_UUID, inst_id, dict(data))
    if status not in (200, 201, 202):
        raise YidaError(f"F8 update failed [{status}] {str(body)[:200]}")


def _f8_rows(client: Any) -> dict[str, dict[str, Any]]:
    rows_by_key: dict[str, dict[str, Any]] = {}
    for row in client.fetch_all(F8_FORM_UUID):
        key = _row_task_key(row)
        if key and key not in rows_by_key:
            rows_by_key[key] = row
    return rows_by_key


def _row_status(row: Mapping[str, Any]) -> str:
    """Read F8 status from either the ordinary or YiDa value-suffixed field."""
    data = row.get("data") or {}
    field_id = F8_FIELDS["status"]
    value = data.get(field_id)
    if value in (None, ""):
        value = data.get(field_id + "_value")
    return str(value or "").strip()


def _row_payload_matches(row: Mapping[str, Any], desired: Mapping[str, Any]) -> bool:
    """Compare writable F8 fields while ignoring the audit timestamp."""
    data = row.get("data") or {}
    for field_id, expected in desired.items():
        if field_id == F8_FIELDS["sync_time"]:
            continue
        actual = data.get(field_id)
        if actual in (None, ""):
            actual = data.get(field_id + "_value")
        if str(actual or "").strip() != str(expected or "").strip():
            return False
    return True


def _inactive_data(sync_time_ms: int, inactive_status: str) -> dict[str, Any]:
    """Hide a retired task from F2's project-only lookup.

    F2 can filter its dynamic option source by linked project, but YiDa does
    not expose the F8 status field as a usable relation filter.  Retired rows
    therefore keep their audit status/key while clearing the two business
    fields that feed the F2 option list.
    """
    return {
        F8_FIELDS["sync_time"]: sync_time_ms,
        F8_FIELDS["status"]: inactive_status,
        F8_FIELDS["project_name"]: "",
        F8_FIELDS["work_content"]: "",
    }


@contextmanager
def _mysql_sync_lock():
    """Serialize scheduled and manually triggered F7-to-F8 reconciliations."""
    conn = engine.get_conn()
    acquired = False
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT GET_LOCK(%s, 0) AS acquired",
                [_SYNC_LOCK_NAME],
            )
            result = cur.fetchone() or {}
            acquired = int(result.get("acquired", 0)) == 1
        if not acquired:
            raise RuntimeError("F7-to-F8 synchronization is already running")
        yield
    finally:
        if acquired:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)", [_SYNC_LOCK_NAME])
            finally:
                conn.close()
        else:
            conn.close()


def _normalize_current_f7_record(
    client: Any,
    schema_items: list[Mapping[str, Any]],
    record: Mapping[str, Any],
) -> dict[str, Any]:
    """Normalize one released flat F7 instance from the list or detail response."""
    source_id = str(record.get("inst_id") or "").strip()
    if not source_id:
        raise ValueError("Current F7 list contains an instance without an ID")
    if record.get("instance_value"):
        return normalize_f7_instance(schema_items, {
            "formInstanceId": source_id,
            "instanceValue": record.get("instance_value"),
        })
    form_data = record.get("data")
    if isinstance(form_data, Mapping):
        return normalize_f7_form_data(schema_items, form_data, source_id)
    response = client.fetch_inst(F7_FORM_UUID, source_id)
    return normalize_f7_form_data(
        schema_items, response.get("formData") or {}, source_id
    )


def _sync_all_current_f7_tasks(
    client: Any | None = None,
    *,
    now_ms: int | None = None,
    active_status: str = F8_ACTIVE_STATUS,
    inactive_status: str = F8_INACTIVE_STATUS,
) -> dict[str, Any]:
    """Materialize every released F7 task, then retire only old F8 task keys.

    The retirement phase intentionally runs after every current F7 task has
    been written.  A failed upsert therefore leaves the previous F8 selection
    data available instead of prematurely hiding it from F2.
    """
    yida = client or _client_from_config()
    sync_time_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    schema_items = yida.fetch_definition(F7_FORM_UUID).get("result") or []
    if _FLAT_F7_FIELDS["project_code"] not in {
        str(item.get("fieldId") or "") for item in schema_items
    }:
        raise ValueError("Released F7 flat-form contract is unavailable")
    source_rows = yida.fetch_all(F7_FORM_UUID)
    f8_rows = yida.fetch_all(F8_FORM_UUID)
    existing_by_key: dict[str, dict[str, Any]] = {}
    for row in f8_rows:
        key = _row_task_key(row)
        if key and key not in existing_by_key:
            existing_by_key[key] = row

    tasks: list[dict[str, Any]] = []
    for record in source_rows:
        normalized = _normalize_current_f7_record(yida, schema_items, record)
        tasks.extend(
            task for task in normalized.get("all_tasks") or []
            if task.get("task_name")
        )
    current_keys = {_task_key(task) for task in tasks}
    created = updated = unchanged = invalidated = 0

    for task in tasks:
        key = _task_key(task)
        data = _f8_data(task, sync_time_ms=sync_time_ms, status=active_status)
        row = existing_by_key.get(key)
        if row is None:
            status, body = yida.create(F8_FORM_UUID, data)
            if status not in (200, 201, 202):
                raise YidaError(f"F8 create failed [{status}] {str(body)[:200]}")
            created += 1
        elif _row_payload_matches(row, data):
            unchanged += 1
        else:
            _write(yida, str(row["inst_id"]), data)
            updated += 1

    # All current rows now exist in F8.  Retire stale legacy keys and any
    # duplicate active rows while retaining the first current task record.
    for row in f8_rows:
        key = _row_task_key(row)
        if not key:
            continue
        canonical = existing_by_key.get(key)
        is_canonical_current = (
            key in current_keys
            and canonical is not None
            and str(canonical.get("inst_id") or "") == str(row.get("inst_id") or "")
        )
        if is_canonical_current:
            continue
        retire_data = _inactive_data(sync_time_ms, inactive_status)
        if (
            _row_status(row) == inactive_status
            and _row_payload_matches(row, retire_data)
        ):
            continue
        _write(yida, str(row["inst_id"]), retire_data)
        invalidated += 1

    return {
        "sourceFormUuid": F7_FORM_UUID,
        "sourceInstanceCount": len(source_rows),
        "taskCount": len(tasks),
        "created": created,
        "updated": updated,
        "unchanged": unchanged,
        "invalidated": invalidated,
    }


def sync_all_current_f7_tasks(
    client: Any | None = None,
    *,
    now_ms: int | None = None,
    active_status: str = F8_ACTIVE_STATUS,
    inactive_status: str = F8_INACTIVE_STATUS,
) -> dict[str, Any]:
    """Reconcile all current F7 tasks, locking real cross-container runs."""
    if client is not None:
        # Tests and injected clients are already isolated from the production DB.
        return _sync_all_current_f7_tasks(
            client,
            now_ms=now_ms,
            active_status=active_status,
            inactive_status=inactive_status,
        )
    with _mysql_sync_lock():
        return _sync_all_current_f7_tasks(
            None,
            now_ms=now_ms,
            active_status=active_status,
            inactive_status=inactive_status,
        )


def sync_f7_instance(
    client: Any,
    instance_id: str,
    *,
    now_ms: int | None = None,
    active_status: str = F8_ACTIVE_STATUS,
    inactive_status: str = F8_INACTIVE_STATUS,
) -> dict[str, Any]:
    """Upsert the current rows for one F7 instance and invalidate removed rows."""
    source_id = str(instance_id or "").strip()
    if not source_id:
        raise ValueError("F7 instance ID is required")
    sync_time_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    form_uuid = F7_FORM_UUID
    schema_items = client.fetch_definition(form_uuid).get("result") or []
    # Keep old event-flow fixtures and historical instances readable while
    # the released form uses the flat project-code field contract.
    if _FLAT_F7_FIELDS["project_code"] not in {
        str(item.get("fieldId") or "") for item in schema_items
    }:
        form_uuid = LEGACY_F7_FORM_UUID
        schema_items = client.fetch_definition(form_uuid).get("result") or []
    normalized = None
    for record in client.fetch_all(form_uuid):
        if str(record.get("inst_id") or "").strip() != source_id:
            continue
        if record.get("instance_value"):
            normalized = normalize_f7_instance(schema_items, {
                "formInstanceId": source_id,
                "instanceValue": record.get("instance_value"),
            })
        break
    if normalized is None:
        response = client.fetch_inst(form_uuid, source_id)
        normalized = normalize_f7_form_data(
            schema_items, response.get("formData") or {}, source_id
        )
    tasks = [task for task in normalized.get("all_tasks") or [] if task.get("task_name")]
    current_keys = {_task_key(task) for task in tasks}
    existing = _f8_rows(client)
    created = updated = invalidated = 0

    for task in tasks:
        key = _task_key(task)
        data = _f8_data(task, sync_time_ms=sync_time_ms, status=active_status)
        row = existing.get(key)
        if row is None:
            status, body = client.create(F8_FORM_UUID, data)
            if status not in (200, 201, 202):
                raise YidaError(f"F8 create failed [{status}] {str(body)[:200]}")
            created += 1
        else:
            _write(client, str(row["inst_id"]), data)
            updated += 1

    prefix = source_id + "|"
    for key, row in existing.items():
        if key.startswith(prefix) and key not in current_keys:
            data = _inactive_data(sync_time_ms, inactive_status)
            _write(client, str(row["inst_id"]), data)
            invalidated += 1

    return {
        "sourceInstanceId": source_id,
        "taskCount": len(tasks),
        "created": created,
        "updated": updated,
        "invalidated": invalidated,
    }


def deactivate_f7_instance(
    client: Any,
    instance_id: str,
    *,
    now_ms: int | None = None,
    inactive_status: str = F8_INACTIVE_STATUS,
) -> dict[str, Any]:
    """Mark every materialized row from a deleted F7 instance as inactive."""
    source_id = str(instance_id or "").strip()
    if not source_id:
        raise ValueError("F7 instance ID is required")
    sync_time_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    rows = _f8_rows(client)
    count = 0
    prefix = source_id + "|"
    for key, row in rows.items():
        if key.startswith(prefix):
            _write(
                client,
                str(row["inst_id"]),
                _inactive_data(sync_time_ms, inactive_status),
            )
            count += 1
    return {"sourceInstanceId": source_id, "invalidated": count}


def _sync_f7_task_job_unlocked(
    instance_id: str,
    event_type: str = "edited",
    *,
    client: Any,
) -> dict[str, Any]:
    """Apply one legacy event after the caller has acquired the sync lock."""
    event = str(event_type or "edited").strip().lower()
    if event in {"delete", "deleted", "delete_success"}:
        return deactivate_f7_instance(client, instance_id)
    return sync_f7_instance(client, instance_id)


def sync_f7_task_job(
    instance_id: str,
    event_type: str = "edited",
    *,
    client: Any | None = None,
) -> dict[str, Any]:
    """Worker entry point for a F7 create/edit/delete event.

    The endpoint is retained only for already queued legacy jobs.  Production
    runs use the same MySQL advisory lock as the scheduled reconciliation.
    """
    if client is not None:
        return _sync_f7_task_job_unlocked(instance_id, event_type, client=client)
    with _mysql_sync_lock():
        return _sync_f7_task_job_unlocked(
            instance_id, event_type, client=_client_from_config()
        )
