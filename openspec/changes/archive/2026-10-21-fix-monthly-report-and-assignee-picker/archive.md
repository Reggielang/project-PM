# 归档记录

归档日期：2026-10-21。

变更：`fix-monthly-report-and-assignee-picker`；流程：`spec-driven`。4 份规划产物完整，16/16 项实施任务已完成。

## 主规范同步

| 规范 | 结果 |
| --- | --- |
| [底单网格](../../../specs/board/grid/spec.md) | 新增多选面板要求，含 9 个场景；包含外部点击收起、保留选择和一次重新展开 |
| [月度工作报告](../../../specs/board/monthly-report/spec.md) | 新增规范，含 5 条要求、12 个场景；默认当前自然月、历史月份、财务口径与导出一致性 |

已逐一核对全部 6 条增量要求及 21 个场景同步到主规范，保留网格原有要求。

## 归档前验证

| 命令（仓库根运行） | 真实输出 |
| --- | --- |
| `openspec validate --specs --strict --no-interactive` | `Totals: 23 passed, 0 failed (23 items)` |
| `openspec validate fix-monthly-report-and-assignee-picker --type change --strict --no-interactive` | `Change 'fix-monthly-report-and-assignee-picker' is valid` |
| `git diff --check` | 无输出，退出码 0 |

OpenSpec 命令同时提示本机全局 config.json 无效并使用默认值，命令均成功。本次仅同步规范与归档，未重跑应用测试；此前测试及截图证据见 [verification.md](verification.md)，其中“未归档”是实施当时状态，现以本归档记录为准。

归档移动保留原有 7 个文件（含 .openspec.yaml），逐个核对 SHA-256。未提交、未推送、未部署。
