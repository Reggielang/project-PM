# 测试库基线（2026-10-09）

隔离 Docker MySQL 数据库 `pm_km_test`，项目 `TEST-KM-001`。基线盘点阶段仅执行 SQL SELECT 与 API GET，逐项核对项目记录数；软删行单独统计，不计入 API 返回行数。

| 专项 | 数据库有效行 | 软删行 | API 返回行 | 原有日期字段 |
|---|---:|---:|---:|---|
| ref | 1 | 0 | 1 | exp_date |
| bn | 1 | 0 | 1 | deadline |
| eq | 1 | 0 | 1 | need_date |
| mat | 1 | 0 | 1 | need_date |
| mth | 1 | 0 | 1 | 无 |
| frm | 2 | 10 | 2 | finish |
| pv | 1 | 0 | 1 | start |
| nc | 2 | 1 | 2 | 无 |
| be | 1 | 0 | 1 | ec_expiry |
| stb | 1 | 0 | 1 | 无 |
| dos | 1 | 0 | 1 | due |
| rp | 1 | 0 | 1 | submit_plan |
| dev | 1 | 0 | 1 | plan |
| fda | 1 | 0 | 1 | due |

核对输出：`baseline modules 14 api_counts_match True`。
