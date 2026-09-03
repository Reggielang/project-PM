# -*- coding: utf-8 -*-
"""公司数据库访问（MySQL）：连接、建表、upsert
未配置 MYSQL 时（config.mysql_configured()=False）所有函数给出明确报错提示，不影响 dump 模式
"""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pandas as pd

from config import MYSQL, mysql_configured
from db.columns import DB_COLUMN_MAP

SCHEMA_SQL = Path(__file__).parent / "schema.sql"
DASHBOARD_TABLES = (
    "kpi_overview", "v1_stage_dist", "v1_raw_stage_dist", "v2_yearly_target", "v2_lag_list",
    "v3_dept", "v4_cost", "v4_cost_yearly", "v_alert",
)
DASHBOARD_SNAPSHOT_TABLES = (
    "kpi_overview", "v1_stage_dist", "v1_raw_stage_dist", "v1_type_dist", "v1_category_top10",
    "v2_yearly_target", "v2_lag_list", "v2_s_curve", "v2_heatmap",
    "v2_roll_forecast", "v3_dept", "v3_project_team", "v4_cost",
    "v4_cost_yearly", "v_alert",
)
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
DINGTALK_DIRECTORY_COLUMNS = (
    "user_id", "user_name", "department_name", "department_path", "lookup_status", "last_synced_at",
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


def _migrate_column_names(cur):
    """Rename legacy Chinese columns in-place without losing table data."""
    migrated = 0
    for table, mapping in DB_COLUMN_MAP.items():
        cur.execute(f"SHOW COLUMNS FROM `{table}`")
        existing = {row["Field"] for row in cur.fetchall()}
        for old_name, new_name in mapping.items():
            if old_name == new_name or old_name not in existing:
                continue
            if new_name in existing:
                raise RuntimeError(
                    f"Cannot migrate {table}.{old_name}: {new_name} already exists"
                )
            cur.execute(
                f"ALTER TABLE `{table}` RENAME COLUMN `{old_name}` TO `{new_name}`"
            )
            existing.remove(old_name)
            existing.add(new_name)
            migrated += 1
    return migrated


def _ensure_ai_report_columns(cur):
    """补齐 AI 审计表的新增字段，且不改写任何历史报告数据。"""
    cur.execute("SHOW COLUMNS FROM `ai_report_runs`")
    existing = {row["Field"] for row in cur.fetchall()}
    migrated = 0
    if "report_markdown" not in existing:
        # CREATE TABLE IF NOT EXISTS 不会为已存在的表增加列，因此显式做可重复执行的加列迁移。
        cur.execute(
            "ALTER TABLE `ai_report_runs` "
            "ADD COLUMN `report_markdown` LONGTEXT NULL AFTER `report_json`"
        )
        migrated += 1
    return migrated


def _ensure_dashboard_columns(cur):
    """Add stage-domain fields without rewriting existing derived metrics."""
    required = {
        "kpi_overview": {
            "formulation_project_count": "INT NULL AFTER `stage_completion_rate`",
            "formulation_completed_project_count": "INT NULL AFTER `formulation_project_count`",
        },
        "v4_cost": {
            "stage_domain": "VARCHAR(30) NULL AFTER `project_stage`",
        },
    }
    migrated = 0
    for table, columns in required.items():
        cur.execute(f"SHOW COLUMNS FROM `{table}`")
        existing = {row["Field"] for row in cur.fetchall()}
        for column, definition in columns.items():
            if column not in existing:
                cur.execute(f"ALTER TABLE `{table}` ADD COLUMN `{column}` {definition}")
                migrated += 1
    return migrated


def _ensure_pipeline_columns(cur):
    """Add newer read-model columns without rewriting historic snapshots."""
    required = {
        "pipeline_sync_runs": {
            "f4_row_count": "INT NOT NULL DEFAULT 0 AFTER `f3_row_count`",
            "f8_row_count": "INT NOT NULL DEFAULT 0 AFTER `f5_row_count`",
            "f9_row_count": "INT NOT NULL DEFAULT 0 AFTER `f8_row_count`",
        },
        "pipeline_project_snapshots": {
            "owner_user_id": "VARCHAR(200) NULL AFTER `owner_name`",
            "owner_department_name": "VARCHAR(200) NULL AFTER `owner_user_id`",
            "team_member_user_ids_json": "TEXT NULL AFTER `team_member_names`",
        },
        "pipeline_issue_snapshots": {
            "priority_order": "DECIMAL(12,4) NULL AFTER `issue_type`",
        },
        "pipeline_milestone_snapshots": {
            "stage_domain": "VARCHAR(30) NOT NULL DEFAULT '制剂' AFTER `is_current`",
        },
    }
    migrated = 0
    for table, columns in required.items():
        cur.execute(f"SHOW COLUMNS FROM `{table}`")
        existing = {row["Field"] for row in cur.fetchall()}
        for column, definition in columns.items():
            if column not in existing:
                cur.execute(f"ALTER TABLE `{table}` ADD COLUMN `{column}` {definition}")
                migrated += 1
    return migrated


def _ensure_api_job_columns(cur):
    """Add backward-compatible queue metadata after the first API deployment."""
    cur.execute("SHOW COLUMNS FROM `api_jobs`")
    existing = {row["Field"] for row in cur.fetchall()}
    migrated = 0
    if "project_code" not in existing:
        cur.execute(
            "ALTER TABLE `api_jobs` ADD COLUMN `project_code` VARCHAR(100) NULL "
            "AFTER `dry_run`"
        )
        migrated += 1
    if "worker_id" not in existing:
        cur.execute(
            "ALTER TABLE `api_jobs` ADD COLUMN `worker_id` VARCHAR(100) NULL "
            "AFTER `idempotency_key`"
        )
        migrated += 1
    if "source_job_id" not in existing:
        cur.execute(
            "ALTER TABLE `api_jobs` ADD COLUMN `source_job_id` CHAR(36) NULL "
            "AFTER `project_code`"
        )
        migrated += 1
    if "source_instance_id" not in existing:
        cur.execute(
            "ALTER TABLE `api_jobs` ADD COLUMN `source_instance_id` VARCHAR(200) NULL "
            "AFTER `source_job_id`"
        )
        migrated += 1
    if "source_event" not in existing:
        cur.execute(
            "ALTER TABLE `api_jobs` ADD COLUMN `source_event` VARCHAR(20) NULL "
            "AFTER `source_instance_id`"
        )
        migrated += 1
    if "requested_by_user_id" not in existing:
        cur.execute(
            "ALTER TABLE `api_jobs` ADD COLUMN `requested_by_user_id` VARCHAR(200) NULL "
            "AFTER `source_event`"
        )
        migrated += 1
    return migrated


def get_conn():
    if not mysql_configured():
        raise RuntimeError(
            "MySQL 未配置：请设置环境变量 PM_MYSQL_HOST/USER/PASS/DB（或修改 config.MYSQL）")
    try:
        import pymysql
    except ImportError:
        raise RuntimeError("缺少依赖 pymysql，请先 pip install pymysql")
    return pymysql.connect(**MYSQL, autocommit=True, cursorclass=pymysql.cursors.DictCursor)


def _schema_statements(schema_text):
    """Split this DDL-only schema after removing full-line SQL comments.

    ``schema.sql`` uses only ordinary CREATE TABLE statements.  Removing its
    full-line ``--`` comments before splitting prevents a prose semicolon in a
    comment from becoming a standalone statement sent to MySQL.
    """
    executable_text = "\n".join(
        line for line in schema_text.splitlines()
        if not line.lstrip().startswith("--")
    )
    return [
        statement.strip()
        for statement in executable_text.split(";")
        if statement.strip()
    ]


def init_db(verbose=True):
    """执行 db/schema.sql（CREATE TABLE IF NOT EXISTS，幂等）"""
    conn = get_conn()
    try:
        # PyMySQL 默认不允许在一次 execute 中发送多条语句；按分号拆分后
        # 逐条执行，避免依赖 CLIENT.MULTI_STATEMENTS 连接选项。
        statements = _schema_statements(SCHEMA_SQL.read_text(encoding="utf-8"))
        with conn.cursor() as cur:
            for statement in statements:
                cur.execute(statement)
            # 先确保新库建表，再对历史库执行无损的列名和审计字段迁移。
            migrated = (
                _migrate_column_names(cur)
                + _ensure_ai_report_columns(cur)
                + _ensure_api_job_columns(cur)
                + _ensure_dashboard_columns(cur)
                + _ensure_pipeline_columns(cur)
            )
    finally:
        conn.close()
    if verbose:
        print(f"[init-db] 表结构就绪（{len(statements)} 条语句，迁移列 {migrated} 个）")


def _to_native(v):
    """pandas/numpy 值 → MySQL 可绑定类型；NaN/NaT → NULL"""
    if v is None:
        return None
    if pd.isna(v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    if hasattr(v, "item"):  # numpy 标量
        return v.item()
    return v


def upsert_many(table, rows):
    """rows: [{col: val, ...}] → INSERT ... ON DUPLICATE KEY UPDATE（表主键冲突时更新）"""
    if not rows:
        return 0
    cols = list(rows[0].keys())
    placeholders = ",".join(["%s"] * len(cols))
    update = ",".join([f"`{c}`=VALUES(`{c}`)" for c in cols])
    sql = f"INSERT INTO `{table}` (`{'`,`'.join(cols)}`) VALUES ({placeholders}) " \
          f"ON DUPLICATE KEY UPDATE {update}"
    conn = get_conn()
    n = 0
    with conn.cursor() as cur:
        for row in rows:
            n += cur.execute(sql, [_to_native(row[c]) for c in cols])
    conn.close()
    return n


def upsert_person_directory(rows):
    """Upsert reusable DingTalk directory rows keyed only by ``user_id``."""
    if not rows:
        return 0
    normalized = []
    synced_at = datetime.now().replace(microsecond=0)
    for row in rows:
        user_id = str(row.get("user_id") or "").strip()
        if not user_id:
            continue
        normalized.append({
            "user_id": user_id,
            "user_name": row.get("user_name"),
            "department_name": row.get("department_name"),
            "department_path": row.get("department_path"),
            "lookup_status": row.get("lookup_status") or "LOOKUP_FAILED",
            "last_synced_at": row.get("last_synced_at") or synced_at,
        })
    if not normalized:
        return 0
    cols = list(DINGTALK_DIRECTORY_COLUMNS)
    placeholders = ",".join(["%s"] * len(cols))
    # A transient lookup failure must not erase the last known department.
    # Successful and explicit no-lab results replace the department fields;
    # other statuses only advance status/timestamp and retain old values.
    update = ",".join([
        "`user_name`=VALUES(`user_name`)",
        "`department_name`=IF(VALUES(`lookup_status`) IN ('OK','NO_LAB_DEPARTMENT'), "
        "VALUES(`department_name`), `department_name`)",
        "`department_path`=IF(VALUES(`lookup_status`) IN ('OK','NO_LAB_DEPARTMENT'), "
        "VALUES(`department_path`), `department_path`)",
        "`lookup_status`=VALUES(`lookup_status`)",
        "`last_synced_at`=VALUES(`last_synced_at`)",
    ])
    sql = (
        "INSERT INTO `dingtalk_person_directory` "
        f"(`{'`,`'.join(cols)}`) VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {update}"
    )
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.executemany(
                sql,
                [[_to_native(row[column]) for column in cols] for row in normalized],
            )
            return len(normalized)
    finally:
        conn.close()


def fetch_person_directory(user_ids=None):
    """Read cached directory rows, optionally restricted to a userid set."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if user_ids is None:
                cur.execute(
                    "SELECT * FROM `dingtalk_person_directory` ORDER BY `user_id`"
                )
            else:
                ids = [str(value).strip() for value in user_ids if str(value).strip()]
                if not ids:
                    return []
                placeholders = ",".join(["%s"] * len(ids))
                cur.execute(
                    "SELECT * FROM `dingtalk_person_directory` "
                    f"WHERE `user_id` IN ({placeholders}) ORDER BY `user_id`",
                    ids,
                )
            return cur.fetchall()
    finally:
        conn.close()


def _fetch_dashboard_tables(table_names, allowed_names):
    names = tuple(table_names)
    unknown = set(names) - set(allowed_names)
    if unknown:
        raise ValueError(f"Unsupported dashboard tables: {sorted(unknown)}")
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            result = {}
            for name in names:
                cur.execute(f"SELECT * FROM `{name}`")
                result[name] = cur.fetchall()
            return result
    finally:
        conn.close()


def fetch_dashboard_tables(table_names=DASHBOARD_TABLES):
    """只读 AI 报告所需的指标白名单，避免把明细或敏感数据发送到模型。"""
    return _fetch_dashboard_tables(table_names, DASHBOARD_TABLES)


def fetch_dashboard_snapshot_tables():
    """读取驾驶舱所需的 14 张已计算指标表，不读取宜达原始表单明细。"""
    return _fetch_dashboard_tables(DASHBOARD_SNAPSHOT_TABLES, DASHBOARD_SNAPSHOT_TABLES)


def _insert_rows(cur, table, columns, rows):
    """Insert read-model rows inside the caller-owned transaction."""
    if not rows:
        return
    placeholders = ",".join(["%s"] * len(columns))
    sql = f"INSERT INTO `{table}` (`{'`,`'.join(columns)}`) VALUES ({placeholders})"
    cur.executemany(
        sql,
        [[_to_native(row.get(column)) for column in columns] for row in rows],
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

    conn = get_conn()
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
    conn = get_conn()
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
    conn = get_conn()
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
    conn = get_conn()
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
    conn = get_conn()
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


def save_ai_report_run(record):
    """保存报告快照、结构化结果和可直接推送的 Markdown 正文，供审计与重放。"""
    sql = """
        INSERT INTO `ai_report_runs`
        (`report_id`, `period`, `status`, `data_as_of`, `model_name`,
         `snapshot_json`, `report_json`, `report_markdown`, `error_message`)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    values = [
        record["report_id"], record["period"], record["status"],
        record["data_as_of"], record.get("model_name"), record["snapshot_json"],
        record["report_json"], record["report_markdown"], record.get("error_message"),
    ]
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, values)
            return cur.lastrowid
    finally:
        conn.close()


def create_ai_chat_run(record):
    """Create one bounded Pipeline AI audit row before a model stream begins."""
    sql = """
        INSERT INTO `ai_chat_runs`
        (`chat_id`, `conversation_id`, `sync_id`, `data_as_of`, `question`, `scope_json`,
         `user_id`, `user_name`, `permission_type`, `answer_markdown`, `status`,
         `model_name`, `input_chars`, `output_chars`, `error_type`)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, 'STREAMING', %s, %s, 0, NULL)
    """
    values = [
        record["chat_id"], record.get("conversation_id"), record["sync_id"],
        record["data_as_of"], record["question"], record["scope_json"],
        record["user_id"], record.get("user_name"), record.get("permission_type", "dashboard"),
        record.get("model_name"), int(record.get("input_chars") or 0),
    ]
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, values)
            return cur.lastrowid
    finally:
        conn.close()


def finish_ai_chat_run(
    chat_id, *, status, answer_markdown, output_chars, error_type=None
):
    """Finalize one AI audit row with a bounded outcome classification only."""
    if status not in {"OK", "FALLBACK", "ABORTED", "FAILED"}:
        raise ValueError("AI chat audit status is invalid.")
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `ai_chat_runs`
                SET `status`=%s, `answer_markdown`=%s, `output_chars`=%s,
                    `error_type`=%s, `completed_at`=CURRENT_TIMESTAMP
                WHERE `chat_id`=%s AND `status`='STREAMING'
                """,
                [status, answer_markdown, int(output_chars), error_type, chat_id],
            )
            return cur.rowcount == 1
    finally:
        conn.close()


def create_api_job(
    *, job_type, period=None, dry_run=False, project_code=None, source_job_id=None,
    source_instance_id=None, source_event=None, requested_by_user_id=None,
    idempotency_key=None
):
    """Create a durable job, returning an existing one for a retried request key."""
    job_id = str(uuid4())
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    """
                    INSERT INTO `api_jobs`
                    (`job_id`, `job_type`, `status`, `period`, `dry_run`, `project_code`, `source_job_id`,
                     `source_instance_id`, `source_event`, `requested_by_user_id`, `idempotency_key`)
                    VALUES (%s, %s, 'QUEUED', %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    [job_id, job_type, period, int(dry_run), project_code, source_job_id,
                     source_instance_id, source_event, requested_by_user_id, idempotency_key],
                )
                return {"job_id": job_id, "status": "QUEUED"}, True
            except Exception as exc:
                # A duplicate idempotency key is the only expected insert error.
                # Re-raise all other database failures unchanged for observability.
                try:
                    import pymysql
                except ImportError:
                    raise exc
                if not idempotency_key or not isinstance(exc, pymysql.err.IntegrityError):
                    raise
                cur.execute(
                    """
                    SELECT `job_id`, `status` FROM `api_jobs`
                    WHERE `job_type`=%s AND `idempotency_key`=%s
                    """,
                    [job_type, idempotency_key],
                )
                existing = cur.fetchone()
                if existing is None:
                    raise
                return existing, False
    finally:
        conn.close()


def get_api_job(job_id):
    """Return one job's safe-to-expose state, or None when the ID is unknown."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT `job_id`, `job_type`, `status`, `period`, `dry_run`, `project_code`, `source_job_id`,
                       `source_instance_id`, `source_event`,
                       `requested_by_user_id`, `report_id`, `result_json`,
                       `created_at`, `started_at`, `completed_at`
                FROM `api_jobs` WHERE `job_id`=%s
                """,
                [job_id],
            )
            return cur.fetchone()
    finally:
        conn.close()


def recover_api_jobs(worker_id):
    """Requeue jobs abandoned by this worker before it was restarted.

    A deployment runs one worker identity. This avoids leaving a task in
    RUNNING after the process was terminated between claiming and finishing it.
    """
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `api_jobs`
                SET `status`='QUEUED', `worker_id`=NULL, `started_at`=NULL
                WHERE `status`='RUNNING' AND `worker_id`=%s
                """,
                [worker_id],
            )
            return cur.rowcount
    finally:
        conn.close()


def claim_next_api_job(worker_id):
    """Atomically change the earliest queued job to RUNNING and return it.

    Simultaneous workers may read the same candidate, but only one conditional
    UPDATE can change its status from QUEUED. The loser retries the selection.
    """
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            while True:
                cur.execute(
                    """
                    SELECT `job_id` FROM `api_jobs`
                    WHERE `status`='QUEUED' ORDER BY `created_at`, `job_id` LIMIT 1
                    """
                )
                candidate = cur.fetchone()
                if candidate is None:
                    return None
                cur.execute(
                    """
                    UPDATE `api_jobs`
                    SET `status`='RUNNING', `worker_id`=%s, `started_at`=CURRENT_TIMESTAMP
                    WHERE `job_id`=%s AND `status`='QUEUED'
                    """,
                    [worker_id, candidate["job_id"]],
                )
                if cur.rowcount != 1:
                    continue
                cur.execute("SELECT * FROM `api_jobs` WHERE `job_id`=%s", [candidate["job_id"]])
                return cur.fetchone()
    finally:
        conn.close()


def finish_api_job(job_id, *, result, report_id=None):
    """Persist a completed worker result after the report audit record is saved."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `api_jobs`
                SET `status`='SUCCEEDED', `report_id`=%s, `result_json`=%s,
                    `error_message`=NULL, `completed_at`=CURRENT_TIMESTAMP
                WHERE `job_id`=%s AND `status`='RUNNING'
                """,
                [report_id, json.dumps(result, ensure_ascii=False, separators=(",", ":")), job_id],
            )
            return cur.rowcount == 1
    finally:
        conn.close()


def fail_api_job(job_id, *, error_message):
    """Record a generic failure without placing operational details in the API."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `api_jobs`
                SET `status`='FAILED', `error_message`=%s, `completed_at`=CURRENT_TIMESTAMP
                WHERE `job_id`=%s AND `status`='RUNNING'
                """,
                [error_message[:500], job_id],
            )
            return cur.rowcount == 1
    finally:
        conn.close()


def fetch_ai_report_run(report_id):
    """Read an audit report for the API without selecting the raw input snapshot."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT `report_id`, `period`, `status`, `data_as_of`, `model_name`,
                       `report_json`, `report_markdown`, `created_at`
                FROM `ai_report_runs` WHERE `report_id`=%s
                """,
                [report_id],
            )
            return cur.fetchone()
    finally:
        conn.close()


def save_gantt_chart_artifact(
    *, chart_id, job_id, project_name, task_count, source_form_uuid, image_png
):
    """Persist the immutable PNG bytes with a checksum for later authenticated download."""
    if not isinstance(image_png, bytes) or not image_png:
        raise ValueError("Gantt chart image must be non-empty PNG bytes.")
    sql = """
        INSERT INTO `gantt_chart_artifacts`
        (`chart_id`, `job_id`, `project_name`, `task_count`, `source_form_uuid`,
         `image_png`, `image_sha256`)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE `chart_id`=`chart_id`
    """
    values = [
        chart_id,
        job_id,
        project_name,
        task_count,
        source_form_uuid,
        image_png,
        hashlib.sha256(image_png).hexdigest(),
    ]
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, values)
            return cur.lastrowid
    finally:
        conn.close()


def save_f7_export_artifact(
    *, export_id, job_id, project_code, source_instance_id, file_name,
    task_count, skipped_row_count, xlsx_blob
):
    """Persist one generated F7 Excel file with a checksum for delivery and audit."""
    if not isinstance(xlsx_blob, bytes) or not xlsx_blob.startswith(b"PK\x03\x04"):
        raise ValueError("F7 export must be non-empty XLSX bytes.")
    sql = """
        INSERT INTO `f7_export_artifacts`
        (`export_id`, `job_id`, `project_code`, `source_instance_id`, `file_name`,
         `task_count`, `skipped_row_count`, `xlsx_blob`, `xlsx_sha256`)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE `export_id`=`export_id`
    """
    values = [
        export_id, job_id, project_code, source_instance_id, file_name,
        task_count, skipped_row_count, xlsx_blob, hashlib.sha256(xlsx_blob).hexdigest(),
    ]
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, values)
            return cur.lastrowid
    finally:
        conn.close()


def fetch_f7_export_artifact(export_id):
    """Read one persisted F7 Excel artifact for an authenticated delivery route."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT `export_id`, `job_id`, `project_code`, `source_instance_id`,
                       `file_name`, `task_count`, `skipped_row_count`, `xlsx_blob`, `xlsx_sha256`
                FROM `f7_export_artifacts` WHERE `export_id`=%s
                """,
                [export_id],
            )
            return cur.fetchone()
    finally:
        conn.close()


def delete_f7_export_artifacts(job_id):
    """Remove an export artifact if its worker job failed before completion."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `f7_export_artifacts` WHERE `job_id`=%s", [job_id])
            return cur.rowcount
    finally:
        conn.close()


def fetch_gantt_chart_artifact(chart_id):
    """Read one persisted Gantt artifact, including bytes, for the authenticated API route."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT `chart_id`, `job_id`, `project_name`, `image_png`, `image_sha256`
                FROM `gantt_chart_artifacts` WHERE `chart_id`=%s
                """,
                [chart_id],
            )
            return cur.fetchone()
    finally:
        conn.close()


def delete_gantt_chart_artifacts(job_id):
    """Remove partial Gantt artifacts when their worker job fails before completion."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `gantt_chart_artifacts` WHERE `job_id`=%s", [job_id])
            return cur.rowcount
    finally:
        conn.close()


def create_dingtalk_delivery_log(*, job_id, recipient_user_id, delivery_type, artifact_key):
    """Create one auditable outbound intent before contacting DingTalk."""
    delivery_id = str(uuid4())
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO `dingtalk_delivery_logs`
                (`delivery_id`, `job_id`, `recipient_user_id`, `delivery_type`, `artifact_key`, `status`)
                VALUES (%s, %s, %s, %s, %s, 'PENDING')
                ON DUPLICATE KEY UPDATE `delivery_id`=`delivery_id`
                """,
                [delivery_id, job_id, recipient_user_id, delivery_type, artifact_key],
            )
            if cur.rowcount == 1:
                return {
                    "delivery_id": delivery_id,
                    "recipient_user_id": recipient_user_id,
                    "delivery_type": delivery_type,
                    "artifact_key": artifact_key,
                    "status": "PENDING",
                }
            cur.execute(
                """
                SELECT `delivery_id`, `recipient_user_id`, `delivery_type`, `artifact_key`, `status`
                FROM `dingtalk_delivery_logs`
                WHERE `job_id`=%s AND `recipient_user_id`=%s AND `delivery_type`=%s AND `artifact_key`=%s
                """,
                [job_id, recipient_user_id, delivery_type, artifact_key],
            )
            return cur.fetchone()
    finally:
        conn.close()


def begin_dingtalk_delivery(delivery_id):
    """Increment only the selected delivery attempt; report/image bodies stay elsewhere."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `dingtalk_delivery_logs`
                SET `status`='SENDING', `attempt_count`=`attempt_count`+1, `error_message`=NULL
                WHERE `delivery_id`=%s
                """,
                [delivery_id],
            )
            return cur.rowcount == 1
    finally:
        conn.close()


def mark_dingtalk_delivery_sent(delivery_id, process_query_key):
    """Record DingTalk's safe message correlation key after a confirmed response."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `dingtalk_delivery_logs`
                SET `status`='SENT', `process_query_key`=%s, `error_message`=NULL,
                    `sent_at`=CURRENT_TIMESTAMP
                WHERE `delivery_id`=%s
                """,
                [process_query_key[:500], delivery_id],
            )
            return cur.rowcount == 1
    finally:
        conn.close()


def mark_dingtalk_delivery_failed(delivery_id, error_message):
    """Persist a generic delivery outcome without retaining remote response bodies."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE `dingtalk_delivery_logs`
                SET `status`='FAILED', `error_message`=%s
                WHERE `delivery_id`=%s
                """,
                [error_message[:500], delivery_id],
            )
            return cur.rowcount == 1
    finally:
        conn.close()


def fetch_dingtalk_delivery_logs(job_id):
    """Return delivery metadata only; report and image content never leaves source tables here."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT `delivery_id`, `recipient_user_id`, `delivery_type`, `artifact_key`, `status`,
                       `attempt_count`, `process_query_key`, `error_message`, `created_at`, `sent_at`
                FROM `dingtalk_delivery_logs` WHERE `job_id`=%s
                ORDER BY `created_at`, `delivery_id`
                """,
                [job_id],
            )
            return cur.fetchall()
    finally:
        conn.close()
