-- Dashboard derived tables. All database columns use stable ASCII names.
SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `kpi_overview` (
  `id` INT NOT NULL DEFAULT 1,
  `project_total` INT NULL,
  `stage_completion_rate` DECIMAL(10,4) NULL,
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

-- Immutable PNG artifacts generated from F7 tasks. The image is stored with
-- its job and source-form identity so Docker rebuilds cannot lose it.
CREATE TABLE IF NOT EXISTS `gantt_chart_artifacts` (
  `chart_id` CHAR(36) NOT NULL,
  `job_id` CHAR(36) NOT NULL,
  `project_name` VARCHAR(500) NOT NULL,
  `task_count` INT NOT NULL,
  `source_form_uuid` VARCHAR(100) NOT NULL,
  `image_png` LONGBLOB NOT NULL,
  `image_sha256` CHAR(64) NOT NULL,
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
