# -*- coding: utf-8 -*-
"""Pipeline 快照读写：sync_runs、projects/milestones/costs/persons/issues/risks、指令与宜搭原始归档"""
import json
from datetime import datetime

from . import core

PIPELINE_PROJECT_COLUMNS = (
    "sync_id", "project_code", "source_f1_instance_id", "source_f5_instance_id",
    "project_name", "english_name", "dosage_form", "treatment_area", "project_type",
    "project_status", "status_source", "formulation_stage", "api_stage", "pipeline_type",
    "owner_name", "owner_user_id", "owner_department_name", "department_name",
    "team_member_names", "team_member_user_ids_json", "team_size", "project_started_at",
    "approved_budget_yuan", "actual_usage_yuan", "budget_usage_rate", "overspend_yuan",
    "health", "health_reason", "latest_update_period", "latest_stage_update",
    "latest_next_milestone", "latest_corrective_action", "source_f1_modified_at",
    "source_f2_modified_at", "source_f5_modified_at",
)
PIPELINE_PERSON_COLUMNS = (
    "sync_id", "user_id", "user_name", "department_name", "department_path", "lookup_status",
)
PIPELINE_MILESTONE_COLUMNS = (
    "sync_id", "project_code", "milestone_code", "milestone_name", "target_date",
    "is_completed", "is_current", "stage_domain",
)
PIPELINE_ANNUAL_COST_COLUMNS = (
    "sync_id", "year", "annual_budget_yuan", "actual_usage_yuan", "usage_rate", "variance_yuan",
)
PIPELINE_ISSUE_COLUMNS = (
    "sync_id", "source_instance_id", "project_code", "project_name", "issue_type",
    "priority_order", "description", "reported_at", "planned_close_at", "closed_at", "department_name",
    "owner_name", "status", "outcome", "source_modified_at",
)
PIPELINE_RISK_COLUMNS = (
    "sync_id", "source_instance_id", "project_code", "project_name", "risk_type",
    "risk_level", "description", "reported_at", "planned_close_at", "closed_at",
    "department_name", "owner_name", "status", "outcome", "source_modified_at",
)
YIDA_RAW_COLUMNS = (
    "sync_id", "form_key", "form_uuid", "source_instance_id",
    "source_created_at", "source_modified_at", "source_version", "fetched_at",
    "raw_hash", "raw_json",
)


def _insert_rows(cur, table, columns, rows):
    """Insert read-model rows inside the caller-owned transaction."""
    if not rows:
        return
    placeholders = ",".join(["%s"] * len(columns))
    sql = f"INSERT INTO `{table}` (`{'`,`'.join(columns)}`) VALUES ({placeholders})"
    cur.executemany(
        sql,
        [[core._to_native(row.get(column)) for column in columns] for row in rows],
    )


def save_pipeline_snapshot(
    *, sync_id, source_rows, projects, milestones, quality, persons=None, issues=None, risks=None,
    raw_rows=None, annual_costs=None,
):
    """Publish one pipeline snapshot atomically after all detail rows are stored.

    A run becomes visible to the page only after the project and milestone rows
    have both been inserted.  If any insert fails, rollback leaves the prior
    published snapshot intact.
    """
    if not sync_id:
        raise ValueError("Pipeline sync_id is required.")
    if not projects:
        raise ValueError("Pipeline snapshot requires at least one project.")
    if len(milestones) != len(projects) * 7:
        raise ValueError("Pipeline snapshot must contain seven milestones per project.")

    # The refresh service normally adds this field, but the persistence layer
    # owns the batch boundary.  Rebind every directory row here so a caller
    # cannot accidentally insert a NULL sync_id or mix people between runs.
    person_rows = [{**row, "sync_id": sync_id} for row in (persons or [])]
    issue_rows = [{**row, "sync_id": sync_id} for row in (issues or [])]
    risk_rows = [{**row, "sync_id": sync_id} for row in (risks or [])]
    raw_snapshot_rows = [{**row, "sync_id": sync_id} for row in (raw_rows or [])]
    if raw_rows is not None:
        expected_raw_rows = sum(
            int(source_rows.get(key, 0))
            for key in ("F1", "F2", "F3", "F4", "F5", "F8", "F9")
        )
        if len(raw_snapshot_rows) != expected_raw_rows:
            raise ValueError(
                f"Raw YiDa archive row count mismatch: expected {expected_raw_rows}, got {len(raw_snapshot_rows)}."
            )
    source_read_at = next(
        (row.get("fetched_at") for row in raw_snapshot_rows if row.get("fetched_at")),
        datetime.now().replace(microsecond=0),
    )

    conn = core.get_conn()
    try:
        conn.begin()
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO `pipeline_sync_runs`
                (`sync_id`, `status`, `f1_row_count`, `f2_row_count`, `f3_row_count`, `f4_row_count`, `f5_row_count`, `f8_row_count`, `f9_row_count`,
                 `project_count`, `milestone_count`, `quality_json`, `source_read_at`)
                VALUES (%s, 'BUILDING', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    sync_id, int(source_rows.get("F1", 0)), int(source_rows.get("F2", 0)),
                    int(source_rows.get("F3", 0)), int(source_rows.get("F4", 0)),
                    int(source_rows.get("F5", 0)),
                    int(source_rows.get("F8", 0)), int(source_rows.get("F9", 0)),
                    len(projects), len(milestones),
                    json.dumps(quality, ensure_ascii=False, separators=(",", ":")),
                    source_read_at,
                ],
            )
            _insert_rows(cur, "yida_raw_snapshots", YIDA_RAW_COLUMNS, raw_snapshot_rows)
            _insert_rows(cur, "pipeline_project_snapshots", PIPELINE_PROJECT_COLUMNS, projects)
            _insert_rows(cur, "pipeline_milestone_snapshots", PIPELINE_MILESTONE_COLUMNS, milestones)
            _insert_rows(cur, "pipeline_cost_year_snapshots", PIPELINE_ANNUAL_COST_COLUMNS,
                         [{**row, "sync_id": sync_id} for row in (annual_costs or [])])
            _insert_rows(cur, "pipeline_person_snapshots", PIPELINE_PERSON_COLUMNS, person_rows)
            _insert_rows(cur, "pipeline_issue_snapshots", PIPELINE_ISSUE_COLUMNS, issue_rows)
            _insert_rows(cur, "pipeline_risk_snapshots", PIPELINE_RISK_COLUMNS, risk_rows)
            cur.execute(
                """
                UPDATE `pipeline_sync_runs`
                SET `status`='PUBLISHED', `published_at`=CURRENT_TIMESTAMP
                WHERE `sync_id`=%s AND `status`='BUILDING'
                """,
                [sync_id],
            )
            if cur.rowcount != 1:
                raise RuntimeError("Pipeline snapshot publication failed.")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetch_latest_pipeline_snapshot():
    """Return the latest complete pipeline snapshot, or None before first refresh."""
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT * FROM `pipeline_sync_runs`
                WHERE `status`='PUBLISHED'
                ORDER BY `published_at` DESC, `sync_id` DESC LIMIT 1
                """
            )
            run = cur.fetchone()
            if run is None:
                return None
            cur.execute(
                """
                SELECT * FROM `pipeline_project_snapshots`
                WHERE `sync_id`=%s ORDER BY `project_code`
                """,
                [run["sync_id"]],
            )
            projects = cur.fetchall()
            cur.execute(
                """
                SELECT * FROM `pipeline_milestone_snapshots`
                WHERE `sync_id`=%s ORDER BY `project_code`, `stage_domain`, `milestone_code`
                """,
                [run["sync_id"]],
            )
            milestones = cur.fetchall()
            # This table was added after the first pipeline release.  A page
            # request must remain usable during a rolling deployment where the
            # API image is newer than the one-off init-db container.
            cur.execute("SHOW TABLES LIKE 'pipeline_cost_year_snapshots'")
            has_annual_cost_snapshots = cur.fetchone() is not None
            annual_costs = []
            if has_annual_cost_snapshots:
                cur.execute(
                    """
                    SELECT * FROM `pipeline_cost_year_snapshots`
                    WHERE `sync_id`=%s ORDER BY `year`
                    """,
                    [run["sync_id"]],
                )
                annual_costs = cur.fetchall()
            cur.execute(
                """
                SELECT * FROM `pipeline_person_snapshots`
                WHERE `sync_id`=%s ORDER BY `user_id`
                """,
                [run["sync_id"]],
            )
            persons = cur.fetchall()
            # An API rollout can briefly precede the scheduled init-db run.
            # Keep the established project views usable until the additive F8/F9
            # tables have been created, then include them on the next request.
            cur.execute("SHOW TABLES LIKE 'pipeline_issue_snapshots'")
            has_issue_snapshots = cur.fetchone() is not None
            cur.execute("SHOW TABLES LIKE 'pipeline_risk_snapshots'")
            has_risk_snapshots = cur.fetchone() is not None
            issues = []
            risks = []
            if has_issue_snapshots:
                cur.execute(
                    """
                    SELECT * FROM `pipeline_issue_snapshots`
                    WHERE `sync_id`=%s ORDER BY `reported_at` DESC, `source_instance_id`
                    """,
                    [run["sync_id"]],
                )
                issues = cur.fetchall()
            if has_risk_snapshots:
                cur.execute(
                    """
                    SELECT * FROM `pipeline_risk_snapshots`
                    WHERE `sync_id`=%s ORDER BY `reported_at` DESC, `source_instance_id`
                    """,
                    [run["sync_id"]],
                )
                risks = cur.fetchall()
            return {
                "run": run,
                "projects": projects,
                "milestones": milestones,
                "annual_costs": annual_costs,
                "persons": persons,
                "issues": issues,
                "risks": risks,
            }
    finally:
        conn.close()


def create_pipeline_directive(record):
    """Persist one authenticated management instruction for the dashboard."""
    required = ("id", "author_user_id", "content")
    missing = [key for key in required if not str(record.get(key) or "").strip()]
    if missing:
        raise ValueError(f"Pipeline directive missing fields: {', '.join(missing)}")
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO `pipeline_directives`
                (`id`, `sync_id`, `author_user_id`, `author_name`, `content`, `created_at`)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                [
                    record["id"], record.get("sync_id"), record["author_user_id"],
                    record.get("author_name"), record["content"],
                    record.get("created_at") or datetime.now().replace(microsecond=0),
                ],
            )
            return cur.rowcount
    finally:
        conn.close()


def fetch_pipeline_directives(limit=20):
    """Return a bounded newest-first list of saved management instructions."""
    try:
        limit = max(1, min(int(limit), 100))
    except (TypeError, ValueError):
        limit = 20
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT `id`, `sync_id`, `author_user_id`, `author_name`, `content`, `created_at`
                FROM `pipeline_directives`
                ORDER BY `created_at` DESC, `id` DESC LIMIT %s
                """,
                [limit],
            )
            return cur.fetchall()
    finally:
        conn.close()


def fetch_yida_raw_snapshots(sync_id, form_key=None):
    """Read server-side raw YiDa records for audit or rebuilding a read model."""
    if not sync_id:
        raise ValueError("YiDa raw archive sync_id is required.")
    if form_key is not None and not str(form_key).strip():
        raise ValueError("YiDa raw archive form_key cannot be blank.")
    conn = core.get_conn()
    try:
        with conn.cursor() as cur:
            sql = (
                "SELECT * FROM `yida_raw_snapshots` WHERE `sync_id`=%s"
            )
            params = [sync_id]
            if form_key is not None:
                sql += " AND `form_key`=%s"
                params.append(str(form_key).strip())
            sql += " ORDER BY `form_key`, `backup_id`"
            cur.execute(sql, params)
            return cur.fetchall()
    finally:
        conn.close()
