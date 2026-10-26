# IT项目视图优化归档记录

| 项目 | 结果 |
|---|---|
| 变更 | optimize-it-project-views |
| 归档日期 | 2026-10-26（Asia/Shanghai） |
| Schema | spec-driven |
| 实施任务 | 20/20完成 |
| 规划产物 | proposal、specs、design、tasks全部齐备 |
| 主规格同步 | board/it-engineering：新增1项、修订1项；board/it-overview：新增1项、修订9项 |
| 一致性 | 12/12增量要求与主规格一致，原有其他内容保留 |
| 变更严格校验 | Change 'optimize-it-project-views' is valid |
| 主规格严格校验 | Totals: 25 passed, 0 failed (25 items) |
| Git空白检查 | git diff --check退出0；只有两个测试文件CRLF提示 |
| 归档位置 | openspec/changes/archive/2026-10-26-optimize-it-project-views/ |

## 实现与验收

工程与数据中心共用基地、进度筛选，保留隐藏草稿、正确行身份及版本；网格隐藏源序号而标准文件和历史保留。总览按区域先筛选再分正常、暂停、终止，主统计只用正常集合，暂停终止另列并排除原因及风险。正常和独立列表的原生提示与明细包含行汇报月份、本月完成和跨年次月计划。

| 验证 | 真实结果 |
|---|---|
| node tests/bridge.test.js | 406 passed, 0 failed |
| node tests/it-overview.test.js | 23 passed, 0 failed |
| 指定IT、页面授权、权限管理及并发服务端回归 | 77 passed in 60.32s |
| python -m pytest tests/ -q | 868 passed, 46 skipped in 167.15s |
| python -m tests.it_projects_browser_check | 原23行流程与新增61行夹具、55条跨页导出、状态/区域/权限/日志均通过；pageerror=0 |
| python -m tests.it_overview_hover_browser_check | 1600/1280/768/390/320宽度、真实悬停、跨年原文、触屏键盘与转义通过；pageerror=0 |

46个跳过项为既有关键指标、财务、推送台账和名册的专用测试环境未启用；本次指定77项没有跳过。详细命令、环境、初轮问题、自我攻击及12项要求/45个场景覆盖见[验证记录](verification.md)。

归档使用Python移动完整目录，包含.openspec.yaml。移动前后逐文件SHA-256核对，并保存本机清单到board/_work/it-project-views/archive-before.json与archive-after.json；具体核对结果见操作输出。

本次未执行代码提交、推送、部署、业务库初始化或数据迁移。本地验证不代表生产发布或真实账号的业务验收。
