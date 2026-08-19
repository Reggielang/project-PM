-- PM 看板派生指标表（手工维护 DDL）
-- 数据流: 宜搭 F1~F6 -> pandas 计算 -> 本库派生表 -> 宜搭大屏数据源直连
-- 列名 = 中文语义，宜搭大屏侧按此配置维度/数值
SET NAMES utf8mb4;

-- 1. 项目主数据（F1 清洗归一版）: ①项目版块 / ②进度版块 / ③人员版块 数据源
CREATE TABLE IF NOT EXISTS `dim_project` (
  `项目代码` VARCHAR(50) NOT NULL,
  `产品名称` VARCHAR(200) NULL,
  `英文名称` VARCHAR(200) NULL,
  `项目类型` VARCHAR(50) NULL,            -- API / 普通制剂
  `产品类别` VARCHAR(50) NULL,
  `项目阶段` VARCHAR(50) NULL,            -- 归一后标准阶段
  `剂型` VARCHAR(200) NULL,
  `规格` VARCHAR(200) NULL,
  `适应症` VARCHAR(500) NULL,
  `立项通过时间` DATETIME NULL,
  `总周期(月)` DECIMAL(8,1) NULL,
  `项目负责科室` VARCHAR(2000) NULL,
  `项目负责人` VARCHAR(500) NULL,
  `团队人数` INT NULL,                    -- F1 团队成员去重计数
  `进度目标-处方工艺` DATETIME NULL,
  `进度目标-非临床研究` DATETIME NULL,
  `进度目标-临床研究` DATETIME NULL,
  `进度目标-工艺验证` DATETIME NULL,
  `进度目标-注册申报` DATETIME NULL,
  `进度目标-发补回复` DATETIME NULL,
  `进度目标-产品获批` DATETIME NULL,
  `立项总预算` DECIMAL(20,4) NULL,
  `年度预算-2025` DECIMAL(20,4) NULL,
  `年度预算-2026` DECIMAL(20,4) NULL,
  `年度预算-2027` DECIMAL(20,4) NULL,
  `年度预算-2028` DECIMAL(20,4) NULL,
  `_modified_time` DATETIME NULL,
  PRIMARY KEY (`项目代码`),
  KEY `idx_stage` (`项目阶段`),
  KEY `idx_dept` (`项目负责科室`(100))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='项目主数据（清洗）';

-- 2. 预算按月使用（F3）: 成本版块堆叠柱状 / 年度对比
CREATE TABLE IF NOT EXISTS `fact_budget_month` (
  `项目代码` VARCHAR(50) NOT NULL,
  `使用月份` DATE NOT NULL,
  `实际使用金额` DECIMAL(20,4) NOT NULL,
  PRIMARY KEY (`项目代码`, `使用月份`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='预算按月使用';

-- 3. 项目成本汇总: ④成本版块 + KPI「超支风险项目数」
-- 口径: 使用率 = SUM(实际使用)/立项总预算; <=120% 无 / 120~150% 低 / >150% 高
CREATE TABLE IF NOT EXISTS `fact_project_cost` (
  `项目代码` VARCHAR(50) NOT NULL,
  `立项总预算` DECIMAL(20,4) NULL,
  `累计实际使用` DECIMAL(20,4) NULL,
  `预算使用率` DECIMAL(10,4) NULL,        -- 1.20 = 120%
  `成本风险` VARCHAR(10) NULL,            -- 无 / 低 / 高
  PRIMARY KEY (`项目代码`),
  KEY `idx_risk` (`成本风险`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='项目成本汇总';

-- 4. 进度偏差: ②进度版块 滞后预警清单 / 热力图 / KPI 滞后占比·平均滞后天数
-- 口径: 目标日期逾期天数; 阈值 <=1月低 / 1~3月中 / 3~6月高 / >6月阻塞; RAG: 无低=绿 中=黄 高阻=红
CREATE TABLE IF NOT EXISTS `fact_progress_deviation` (
  `项目代码` VARCHAR(50) NOT NULL,
  `阶段` VARCHAR(50) NOT NULL,
  `目标日期` DATETIME NULL,
  `实际日期` DATETIME NULL,
  `偏差天数` INT NULL,                    -- 正=滞后
  `风险等级` VARCHAR(10) NULL,            -- 无 / 低 / 中 / 高 / 阻塞
  `RAG` VARCHAR(5) NULL,                  -- 绿 / 黄 / 红
  PRIMARY KEY (`项目代码`, `阶段`),
  KEY `idx_rag` (`RAG`),
  KEY `idx_stage` (`阶段`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='阶段进度偏差';

-- 5. 年度目标 vs 完成: ②进度版块 年度对比条形 + 完成率
-- 口径: 目标数 = 进度目标×7 日期落在该年的项目数; 完成数 = 目标日期已过且项目已越过该阶段
CREATE TABLE IF NOT EXISTS `fact_yearly_target` (
  `年度` INT NOT NULL,
  `阶段` VARCHAR(50) NOT NULL,
  `目标数` INT NULL,
  `完成数` INT NULL,
  `完成率` DECIMAL(10,4) NULL,
  PRIMARY KEY (`年度`, `阶段`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='年度目标';

-- 6. 科室工作量: ③人员版块（科室项目数 / 人均 / 饱和度）
-- 口径: 人均 = 项目数 / 去重负责人数; >3 饱和
CREATE TABLE IF NOT EXISTS `fact_dept_workload` (
  `科室` VARCHAR(2000) NOT NULL,
  `项目数` INT NULL,
  `去重负责人数` INT NULL,
  `人均项目数` DECIMAL(10,4) NULL,
  `饱和度` VARCHAR(10) NULL,              -- 正常 / 饱和
  PRIMARY KEY (`科室`(200))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='科室工作量';

-- 7. 预警记录: T1 KPI「预警总数」+ 预警清单
-- 口径: 进度风险>=中 或 成本风险>=低 -> 生成预警; 共性滞后(同阶段>=3且>30天)升级
CREATE TABLE IF NOT EXISTS `fact_alert` (
  `项目代码` VARCHAR(50) NOT NULL,
  `预警类型` VARCHAR(50) NOT NULL,        -- 进度滞后 / 成本超支 / 共性滞后
  `级别` VARCHAR(5) NULL,                 -- 黄 / 红
  `预警文案` VARCHAR(500) NULL,
  `生成时间` DATETIME NULL,
  PRIMARY KEY (`项目代码`, `预警类型`),
  KEY `idx_level` (`级别`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='预警记录';
