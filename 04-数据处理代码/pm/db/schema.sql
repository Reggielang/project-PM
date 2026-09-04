-- Dashboard derived tables. All database columns use stable ASCII names.
SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `kpi_overview` (
  `id` INT NOT NULL DEFAULT 1,
  `project_total` INT NULL,
  `stage_completion_rate` DECIMAL(10,4) NULL,
  `formulation_project_count` INT NULL,
  `formulation_completed_project_count` INT NULL,
  `cost_risk_project_count` INT NULL,
  `alert_total` INT NULL,
  `lag_project_ratio` DECIMAL(10,4) NULL,
  `avg_lag_days` DECIMAL(10,2) NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v1_stage_dist` (
  `project_stage` VARCHAR(50) NOT NULL,
  `project_count` INT NOT NULL,
  PRIMARY KEY (`project_stage`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v1_raw_stage_dist` (
  `raw_material_stage` VARCHAR(100) NOT NULL,
  `project_count` INT NOT NULL,
  PRIMARY KEY (`raw_material_stage`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v1_type_dist` (
  `project_type` VARCHAR(50) NOT NULL,
  `project_count` INT NOT NULL,
  PRIMARY KEY (`project_type`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v1_category_top10` (
  `product_category` VARCHAR(100) NOT NULL,
  `project_count` INT NOT NULL,
  PRIMARY KEY (`product_category`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v2_yearly_target` (
  `year` INT NOT NULL,
  `stage` VARCHAR(50) NOT NULL,
  `target_count` INT NULL,
  `completed_count` INT NULL,
  `completion_rate` DECIMAL(10,4) NULL,
  PRIMARY KEY (`year`, `stage`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v2_lag_list` (
  `project_code` VARCHAR(50) NOT NULL,
  `stage` VARCHAR(50) NOT NULL,
  `target_date` DATETIME NULL,
  `deviation_days` INT NULL,
  `risk_level` VARCHAR(10) NULL,
  `rag` VARCHAR(5) NULL,
  PRIMARY KEY (`project_code`, `stage`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v2_s_curve` (
  `date` DATE NOT NULL,
  `planned_cumulative_milestones` INT NULL,
  `actual_cumulative_milestones` INT NULL,
  PRIMARY KEY (`date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v2_heatmap` (
  `project_code` VARCHAR(50) NOT NULL,
  `stage` VARCHAR(50) NOT NULL,
  `deviation_days` INT NULL,
  `rag` VARCHAR(5) NULL,
  PRIMARY KEY (`project_code`, `stage`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v2_roll_forecast` (
  `project_code` VARCHAR(50) NOT NULL,
  `approval_target_date` DATETIME NULL,
  `estimated_approval_date` DATETIME NULL,
  `estimated_delay_days` INT NULL,
  PRIMARY KEY (`project_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v3_dept` (
  `department` VARCHAR(2000) NOT NULL,
  `project_count` INT NULL,
  `unique_owner_count` INT NULL,
  `projects_per_owner` DECIMAL(10,4) NULL,
  `saturation` VARCHAR(10) NULL,
  PRIMARY KEY (`department`(200))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v3_project_team` (
  `project_code` VARCHAR(50) NOT NULL,
  `team_size` INT NULL,
  PRIMARY KEY (`project_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v4_cost` (
  `project_code` VARCHAR(50) NOT NULL,
  `project_stage` VARCHAR(50) NULL,
  `stage_domain` VARCHAR(30) NULL,
  `approved_budget` DECIMAL(20,4) NULL,
  `cumulative_actual_usage` DECIMAL(20,4) NULL,
  `budget_usage_rate` DECIMAL(10,4) NULL,
  `cost_risk` VARCHAR(10) NULL,
  `overspend_amount` DECIMAL(20,4) NULL,
  PRIMARY KEY (`project_code`),
  KEY `idx_risk` (`cost_risk`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v4_cost_yearly` (
  `year` INT NOT NULL,
  `annual_budget` DECIMAL(20,4) NULL,
  `cumulative_actual_usage` DECIMAL(20,4) NULL,
  PRIMARY KEY (`year`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `v_alert` (
  `project_code` VARCHAR(50) NOT NULL,
  `alert_type` VARCHAR(50) NOT NULL,
  `severity` VARCHAR(5) NULL,
  `alert_message` VARCHAR(500) NULL,
  `generated_at` DATETIME NULL,
  PRIMARY KEY (`project_code`, `alert_type`),
  KEY `idx_level` (`severity`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Immutable display snapshots for the interactive R&D pipeline dashboard.
-- YiDa remains the source of truth, and the dashboard reads only the latest
-- completely published snapshot so a failed refresh never shows partial data.
CREATE TABLE IF NOT EXISTS `pipeline_sync_runs` (
  `sync_id` CHAR(36) NOT NULL,
  `status` VARCHAR(20) NOT NULL,
  `f1_row_count` INT NOT NULL,
  `f2_row_count` INT NOT NULL,
  `f3_row_count` INT NOT NULL,
  `f4_row_count` INT NOT NULL DEFAULT 0,
  `f5_row_count` INT NOT NULL,
  `f8_row_count` INT NOT NULL DEFAULT 0,
  `f9_row_count` INT NOT NULL DEFAULT 0,
  `project_count` INT NOT NULL,
  `milestone_count` INT NOT NULL,
  `quality_json` LONGTEXT NOT NULL,
  `source_read_at` DATETIME NOT NULL,
  `published_at` DATETIME NULL,
  PRIMARY KEY (`sync_id`),
  KEY `idx_pipeline_sync_status_published` (`status`, `published_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `pipeline_project_snapshots` (
  `sync_id` CHAR(36) NOT NULL,
  `project_code` VARCHAR(100) NOT NULL,
  `source_f1_instance_id` VARCHAR(200) NULL,
  `source_f5_instance_id` VARCHAR(200) NULL,
  `project_name` VARCHAR(500) NOT NULL,
  `english_name` VARCHAR(500) NULL,
  `dosage_form` VARCHAR(200) NULL,
  `treatment_area` VARCHAR(500) NULL,
  `project_type` VARCHAR(100) NOT NULL,
  `project_status` VARCHAR(200) NOT NULL,
  `status_source` VARCHAR(100) NOT NULL,
  `formulation_stage` VARCHAR(200) NULL,
  `api_stage` VARCHAR(200) NULL,
  `pipeline_type` VARCHAR(100) NULL,
  `owner_name` VARCHAR(200) NULL,
  `owner_user_id` VARCHAR(200) NULL,
  `owner_department_name` VARCHAR(200) NULL,
  `department_name` VARCHAR(1000) NULL,
  `team_member_names` TEXT NULL,
  `team_member_user_ids_json` TEXT NULL,
  `team_size` INT NULL,
  `project_started_at` DATETIME NULL,
  `approved_budget_yuan` DECIMAL(20,4) NULL,
  `actual_usage_yuan` DECIMAL(20,4) NULL,
  `budget_usage_rate` DECIMAL(12,4) NULL,
  `overspend_yuan` DECIMAL(20,4) NULL,
  `health` VARCHAR(20) NOT NULL,
  `health_reason` VARCHAR(500) NOT NULL,
  `latest_update_period` VARCHAR(100) NULL,
  `latest_stage_update` TEXT NULL,
  `latest_next_milestone` TEXT NULL,
  `latest_corrective_action` TEXT NULL,
  `source_f1_modified_at` DATETIME NULL,
  `source_f2_modified_at` DATETIME NULL,
  `source_f5_modified_at` DATETIME NULL,
  PRIMARY KEY (`sync_id`, `project_code`),
  KEY `idx_pipeline_project_status` (`sync_id`, `project_status`),
  KEY `idx_pipeline_project_type` (`sync_id`, `project_type`),
  KEY `idx_pipeline_project_health` (`sync_id`, `health`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `pipeline_person_snapshots` (
  `sync_id` CHAR(36) NOT NULL,
  `user_id` VARCHAR(200) NOT NULL,
  `user_name` VARCHAR(200) NULL,
  `department_name` VARCHAR(200) NULL,
  `department_path` VARCHAR(2000) NULL,
  `lookup_status` VARCHAR(40) NOT NULL,
  PRIMARY KEY (`sync_id`, `user_id`),
  KEY `idx_pipeline_person_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Reusable DingTalk directory cache.  Unlike pipeline_person_snapshots this
-- table is not tied to a dashboard refresh, so a refresh never needs to call
-- DingTalk synchronously.
CREATE TABLE IF NOT EXISTS `dingtalk_person_directory` (
  `user_id` VARCHAR(200) NOT NULL,
  `user_name` VARCHAR(200) NULL,
  `department_name` VARCHAR(200) NULL,
  `department_path` VARCHAR(2000) NULL,
  `lookup_status` VARCHAR(40) NOT NULL,
  `last_synced_at` DATETIME NOT NULL,
  PRIMARY KEY (`user_id`),
  KEY `idx_dingtalk_directory_synced` (`last_synced_at`),
  KEY `idx_dingtalk_directory_department` (`department_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `pipeline_milestone_snapshots` (
  `sync_id` CHAR(36) NOT NULL,
  `project_code` VARCHAR(100) NOT NULL,
  `milestone_code` VARCHAR(50) NOT NULL,
  `milestone_name` VARCHAR(100) NOT NULL,
  `target_date` DATETIME NULL,
  `is_completed` TINYINT(1) NOT NULL DEFAULT 0,
  `is_current` TINYINT(1) NOT NULL DEFAULT 0,
  `stage_domain` VARCHAR(30) NOT NULL DEFAULT '制剂',
  PRIMARY KEY (`sync_id`, `project_code`, `milestone_code`),
  KEY `idx_pipeline_milestone_project` (`sync_id`, `project_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `pipeline_cost_year_snapshots` (
  `sync_id` CHAR(36) NOT NULL,
  `year` INT NOT NULL,
  `annual_budget_yuan` DECIMAL(20,4) NOT NULL DEFAULT 0,
  `actual_usage_yuan` DECIMAL(20,4) NOT NULL DEFAULT 0,
  `usage_rate` DECIMAL(12,4) NULL,
  `variance_yuan` DECIMAL(20,4) NOT NULL DEFAULT 0,
  PRIMARY KEY (`sync_id`, `year`),
  KEY `idx_pipeline_cost_year_sync` (`sync_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `pipeline_directives` (
  `id` CHAR(36) NOT NULL,
  `sync_id` CHAR(36) NULL,
  `author_user_id` VARCHAR(200) NOT NULL,
  `author_name` VARCHAR(200) NULL,
  `content` TEXT NOT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_pipeline_directive_created` (`created_at`),
  KEY `idx_pipeline_directive_sync` (`sync_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- F8/F9 are independently maintained follow-up records.  They share the
-- pipeline sync id so every dashboard page reads one consistent source batch.
CREATE TABLE IF NOT EXISTS `pipeline_issue_snapshots` (
  `sync_id` CHAR(36) NOT NULL,
  `source_instance_id` VARCHAR(200) NOT NULL,
  `project_code` VARCHAR(100) NULL,
  `project_name` VARCHAR(500) NULL,
  `issue_type` VARCHAR(200) NULL,
  `priority_order` DECIMAL(12,4) NULL,
  `description` TEXT NULL,
  `reported_at` DATETIME NULL,
  `planned_close_at` DATETIME NULL,
  `closed_at` DATETIME NULL,
  `department_name` VARCHAR(1000) NULL,
  `owner_name` VARCHAR(500) NULL,
  `status` VARCHAR(200) NULL,
  `outcome` TEXT NULL,
  `source_modified_at` DATETIME NULL,
  PRIMARY KEY (`sync_id`, `source_instance_id`),
  KEY `idx_pipeline_issue_status` (`sync_id`, `status`),
  KEY `idx_pipeline_issue_project` (`sync_id`, `project_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `pipeline_risk_snapshots` (
  `sync_id` CHAR(36) NOT NULL,
  `source_instance_id` VARCHAR(200) NOT NULL,
  `project_code` VARCHAR(100) NULL,
  `project_name` VARCHAR(500) NULL,
  `risk_type` VARCHAR(200) NULL,
  `risk_level` VARCHAR(100) NULL,
  `description` TEXT NULL,
  `reported_at` DATETIME NULL,
  `planned_close_at` DATETIME NULL,
  `closed_at` DATETIME NULL,
  `department_name` VARCHAR(1000) NULL,
  `owner_name` VARCHAR(500) NULL,
  `status` VARCHAR(200) NULL,
  `outcome` TEXT NULL,
  `source_modified_at` DATETIME NULL,
  PRIMARY KEY (`sync_id`, `source_instance_id`),
  KEY `idx_pipeline_risk_status` (`sync_id`, `status`),
  KEY `idx_pipeline_risk_project` (`sync_id`, `project_code`),
  KEY `idx_pipeline_risk_level` (`sync_id`, `risk_level`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Full, immutable YiDa source records for audit and future re-calculation.
-- The normalized pipeline tables intentionally keep only display-oriented fields.
CREATE TABLE IF NOT EXISTS `yida_raw_snapshots` (
  `backup_id` BIGINT NOT NULL AUTO_INCREMENT,
  `sync_id` CHAR(36) NOT NULL,
  `form_key` VARCHAR(20) NOT NULL,
  `form_uuid` VARCHAR(100) NOT NULL,
  `source_instance_id` VARCHAR(200) NULL,
  `source_created_at` VARCHAR(100) NULL,
  `source_modified_at` VARCHAR(100) NULL,
  `source_version` VARCHAR(100) NULL,
  `fetched_at` DATETIME NOT NULL,
  `raw_hash` CHAR(64) NOT NULL,
  `raw_json` LONGTEXT NOT NULL,
  PRIMARY KEY (`backup_id`),
  KEY `idx_yida_raw_sync_form` (`sync_id`, `form_key`),
  KEY `idx_yida_raw_instance` (`form_key`, `source_instance_id`),
  KEY `idx_yida_raw_hash` (`raw_hash`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `ai_report_runs` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `report_id` CHAR(36) NOT NULL,
  `period` VARCHAR(10) NOT NULL,
  `status` VARCHAR(20) NOT NULL,
  `data_as_of` VARCHAR(40) NOT NULL,
  `model_name` VARCHAR(255) NULL,
  `snapshot_json` LONGTEXT NOT NULL,
  `report_json` LONGTEXT NOT NULL,
  -- 独立保存最终推送正文，查询审计记录时无需再解析 report_json。
  `report_markdown` LONGTEXT NULL,
  `error_message` VARCHAR(500) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_report_id` (`report_id`),
  KEY `idx_period_created` (`period`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Pipeline AI 对话独立审计；不保存完整事实包和模型原始响应。
CREATE TABLE IF NOT EXISTS `ai_chat_runs` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `chat_id` CHAR(36) NOT NULL,
  `conversation_id` CHAR(36) NULL,
  `sync_id` CHAR(36) NOT NULL,
  `data_as_of` VARCHAR(40) NOT NULL,
  `question` TEXT NOT NULL,
  `scope_json` TEXT NOT NULL,
  `user_id` VARCHAR(128) NOT NULL,
  `user_name` VARCHAR(255) NULL,
  `permission_type` VARCHAR(64) NOT NULL,
  `answer_markdown` LONGTEXT NULL,
  `status` VARCHAR(20) NOT NULL,
  `model_name` VARCHAR(255) NULL,
  `input_chars` INT NOT NULL,
  `output_chars` INT NOT NULL DEFAULT 0,
  `error_type` VARCHAR(100) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `completed_at` DATETIME NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_ai_chat_id` (`chat_id`),
  KEY `idx_ai_chat_user_created` (`user_id`, `created_at`),
  KEY `idx_ai_chat_sync_created` (`sync_id`, `created_at`),
  KEY `idx_ai_chat_status_created` (`status`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Persistent API task queue. A worker claims QUEUED jobs atomically, so an API
-- process restart cannot discard a request that has already been accepted.
CREATE TABLE IF NOT EXISTS `api_jobs` (
  `job_id` CHAR(36) NOT NULL,
  `job_type` VARCHAR(20) NOT NULL,
  `status` VARCHAR(20) NOT NULL,
  `period` VARCHAR(10) NULL,
  `dry_run` TINYINT(1) NOT NULL DEFAULT 0,
  `project_code` VARCHAR(100) NULL,
  `source_job_id` CHAR(36) NULL,
  `source_instance_id` VARCHAR(200) NULL,
  `source_event` VARCHAR(20) NULL,
  `requested_by_user_id` VARCHAR(200) NULL,
  `idempotency_key` VARCHAR(100) NULL,
  `worker_id` VARCHAR(100) NULL,
  `report_id` CHAR(36) NULL,
  `result_json` LONGTEXT NULL,
  `error_message` VARCHAR(500) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `started_at` DATETIME NULL,
  `completed_at` DATETIME NULL,
  PRIMARY KEY (`job_id`),
  UNIQUE KEY `uq_job_type_idempotency` (`job_type`, `idempotency_key`),
  KEY `idx_job_status_created` (`status`, `created_at`),
  KEY `idx_job_report_id` (`report_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Immutable Gantt artifacts generated from F7 tasks: the static PNG (kept for
-- the image download route) and the interactive self-contained HTML page that
-- GANTT_PUSH delivers. Both are stored with the job and source-form identity
-- so Docker rebuilds cannot lose them.
CREATE TABLE IF NOT EXISTS `gantt_chart_artifacts` (
  `chart_id` CHAR(36) NOT NULL,
  `job_id` CHAR(36) NOT NULL,
  `project_name` VARCHAR(500) NOT NULL,
  `task_count` INT NOT NULL,
  `source_form_uuid` VARCHAR(100) NOT NULL,
  `image_png` LONGBLOB NOT NULL,
  `image_sha256` CHAR(64) NOT NULL,
  `html_blob` LONGBLOB NULL,
  `html_sha256` CHAR(64) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`chart_id`),
  KEY `idx_gantt_job_created` (`job_id`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Immutable F7 business-template Excel artifacts generated for one project.
-- The file stays in MySQL so a worker/container restart cannot lose it.
CREATE TABLE IF NOT EXISTS `f7_export_artifacts` (
  `export_id` CHAR(36) NOT NULL,
  `job_id` CHAR(36) NOT NULL,
  `project_code` VARCHAR(100) NOT NULL,
  `source_instance_id` VARCHAR(100) NOT NULL,
  `file_name` VARCHAR(255) NOT NULL,
  `task_count` INT NOT NULL,
  `skipped_row_count` INT NOT NULL,
  `xlsx_blob` LONGBLOB NOT NULL,
  `xlsx_sha256` CHAR(64) NOT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`export_id`),
  UNIQUE KEY `uq_f7_export_job` (`job_id`),
  KEY `idx_f7_export_project_created` (`project_code`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Delivery audit rows retain only outbound metadata and never duplicate the
-- report body or image bytes that are already retained in their source tables.
CREATE TABLE IF NOT EXISTS `dingtalk_delivery_logs` (
  `delivery_id` CHAR(36) NOT NULL,
  `job_id` CHAR(36) NOT NULL,
  `recipient_user_id` VARCHAR(100) NOT NULL,
  `delivery_type` VARCHAR(20) NOT NULL,
  `artifact_key` VARCHAR(100) NOT NULL,
  `status` VARCHAR(20) NOT NULL,
  `attempt_count` INT NOT NULL DEFAULT 0,
  `process_query_key` VARCHAR(500) NULL,
  `error_message` VARCHAR(500) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `sent_at` DATETIME NULL,
  PRIMARY KEY (`delivery_id`),
  UNIQUE KEY `uq_delivery_artifact` (`job_id`, `recipient_user_id`, `delivery_type`, `artifact_key`),
  KEY `idx_delivery_job_status` (`job_id`, `status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
