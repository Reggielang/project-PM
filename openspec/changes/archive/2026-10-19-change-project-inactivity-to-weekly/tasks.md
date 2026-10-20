# 实施任务

## 1. 周计算与更新判断

- [x] 1.1 在项目提醒脚本中实现北京时间默认上一自然周、标准 ISO 周校验和周界计算；用固定日期测试验证 2026-10-19/21 均检查 W42、2027-01-04 检查 2026-W53、北京时间与 UTC 跨日，以及拒绝 2025-W53。
- [x] 1.2 将历史查询改为指定周的半开区间，沿用现有追踪集合和项目代码匹配；用假连接断言查询起止参数、包含起点/排除终点、周日写入及本周补填不计入上周，并保留相同内容导入、删除、合并子代码和未纳入信息的回归用例。

## 2. 消息、去重与互斥

- [x] 2.1 将项目消息、预演摘要及日志周期统一改为被检查周，显示周一至周日日期；用假发送器验证负责人汇总、代转、空负责人处理不变，成功/失败日志均保留实际标题和正文。
- [x] 2.2 用被检查周、项目提醒类型和账号读取成功记录并写入结果；验证同周重跑及跨运行周补跑不重发、失败可补发、下一检查周可再提醒，旧月记录和问题提醒记录不阻挡周提醒。
- [x] 2.3 项目正式发送以 `project-inactivity:<week>` 调用现有锁并包住读取成功记录至全部发送；用假连接验证同周占用时不发送、锁释放、CLI 75/HTTP 409，以及与问题提醒同周锁名不同，不改问题脚本的锁约定。

## 3. CLI 与 HTTP 契约

- [x] 3.1 CLI 用 `--week` 替换 `--month`，默认上一自然周，保留 commit 与 show-text；验证指定历史周、默认预演不发送不写日志、非法周和旧月份参数在查库前失败。
- [x] 3.2 项目 HTTP 接口改用 week 请求/响应字段，复用周计算与校验；用 TestClient 验证默认周、历史周、有效/不存在的第 53 周、旧 month 单独或与 week 同传均返回 422 且不执行子进程、无凭证 403，以及只有 commit=true 才传正式发送开关。问题接口的请求、响应和默认当前周保持原样并通过回归测试。

## 4. 文档与整体验证

- [x] 4.1 更新 README 项目提醒说明、`--week` 与 HTTP 示例、周界/去重/旧参数兼容提示，更新追踪集合的月度注释；核对每周一 10:30 和现有无周期 cron 请求仍保留，说明更新范围沿用现状，无表结构迁移，不修改服务器 crontab。
- [x] 4.2 在 `05-驾驶舱/board` 执行 `python -m pytest -q tests/test_project_inactivity.py tests/test_reminder_api.py tests/test_push_reminder.py tests/test_dataset_concurrency.py`，使用假数据库/花名册/钉钉客户端，记录真实输出；验证全部相关用例通过，不以访问真实库或发送消息完成验收。
- [x] 4.3 执行 `openspec validate change-project-inactivity-to-weekly --strict` 与 `git diff --check`，记录真实输出并检查改动仅落在计划文件；交付实施结果，不提交、推送、部署、迁移、修改服务器定时任务或发送真实通知。

## 5. 实施验证记录

2026-10-19 本地验证，未连接生产数据库执行测试，未发送真实钉钉消息。

| 命令或检查 | 真实结果 |
|---|---|
| 在 `05-驾驶舱/board` 执行 `python -m pytest -q tests/test_project_inactivity.py tests/test_reminder_api.py tests/test_push_reminder.py tests/test_dataset_concurrency.py` | `93 passed in 2.57s` |
| `openspec validate change-project-inactivity-to-weekly --strict` | `Change 'change-project-inactivity-to-weekly' is valid` |
| `git diff --check` | 退出码 0，无空白错误；仅有现有 Git LF→CRLF 提示 |
| README 与 HEAD 比较 | 周一 10:30 cron 行完全一致，周参数示例已更新 |
| 追踪范围与 HEAD 比较 | `data/projects.py` 仅一处月度注释改为周度，集合不变 |
| 改动范围 | 6 个已跟踪文件与计划一致，另保留本变更的规划文件 |

OpenSpec 命令仍输出全局 config.json 无效并使用默认值的已有警告；项目根正确解析，严格校验通过。初次测试中发现一处测试输入替换错误（非法月份被改成合法周），已修正并包含于最终 93 项通过结果。

已完成本地实施；未提交、推送、部署、改表、迁移、修改服务器 crontab 或发送真实通知。生产数据库会话时区与北京时间的一致性仍按 design 的投用步骤核对，本地测试不构成生产投用验证。
