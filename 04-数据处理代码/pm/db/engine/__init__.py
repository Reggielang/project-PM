# -*- coding: utf-8 -*-
"""公司数据库访问层（按领域拆分的包）。

模块划分：core（连接/建表迁移/通用 upsert）、directory（钉钉人员目录）、
dashboard（驾驶舱指标表）、pipeline（Pipeline 快照与指令）、ai_runs（AI 审计）、
jobs（API 任务队列）、artifacts（甘特图/F7 产物）、delivery（钉钉送达日志）。
本 ``__init__`` 统一再导出全部公开接口，调用方保持 ``from db import engine`` 用法不变。
"""
from .core import get_conn, init_db, upsert_many
from .directory import DINGTALK_DIRECTORY_COLUMNS, fetch_person_directory, upsert_person_directory
from .dashboard import (
    DASHBOARD_SNAPSHOT_TABLES,
    DASHBOARD_TABLES,
    fetch_dashboard_snapshot_tables,
    fetch_dashboard_tables,
)
from .ai_runs import create_ai_chat_run, fetch_ai_report_run, finish_ai_chat_run, save_ai_report_run
from .artifacts import (
    delete_f7_export_artifacts,
    delete_gantt_chart_artifacts,
    fetch_f7_export_artifact,
    fetch_gantt_chart_artifact,
    save_f7_export_artifact,
    save_gantt_chart_artifact,
)
from .delivery import (
    begin_dingtalk_delivery,
    create_dingtalk_delivery_log,
    fetch_dingtalk_delivery_logs,
    mark_dingtalk_delivery_failed,
    mark_dingtalk_delivery_sent,
)
from .jobs import (
    claim_next_api_job,
    create_api_job,
    fail_api_job,
    finish_api_job,
    get_api_job,
    recover_api_jobs,
)
from .pipeline import (
    PIPELINE_ANNUAL_COST_COLUMNS,
    PIPELINE_ISSUE_COLUMNS,
    PIPELINE_MILESTONE_COLUMNS,
    PIPELINE_PERSON_COLUMNS,
    PIPELINE_PROJECT_COLUMNS,
    PIPELINE_RISK_COLUMNS,
    YIDA_RAW_COLUMNS,
    create_pipeline_directive,
    fetch_latest_pipeline_snapshot,
    fetch_pipeline_directives,
    fetch_yida_raw_snapshots,
    save_pipeline_snapshot,
)
