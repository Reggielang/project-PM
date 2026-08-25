# AI 项目整体汇报（第一期）

## 目标

基于 MySQL 中已经落库的 PM 看板指标生成中文项目整体周报/月报。KIMI 只负责可审计的文字研判，数字事实、金额换算、表格和 Mermaid 图由程序生成，避免模型改写指标。

## 数据流

```mermaid
flowchart LR
    A[宜搭刷新] --> B[MySQL 报告视图]
    B --> C[report_snapshot]
    C --> D[KIMI JSON 研判]
    C --> E[确定性 Markdown 渲染]
    D --> E
    E --> F[ai_report_runs]
    F --> G[钉钉 Markdown 推送]
```

报告快照只读取固定白名单表：`kpi_overview`、`v1_stage_dist`、`v2_yearly_target`、`v2_lag_list`、`v3_dept`、`v4_cost`、`v4_cost_yearly`、`v_alert`。快照不包含原始宜搭表单全文、数据库密码或 API 密钥。

## 金额单位

源表金额单位为“元”。`reporting/snapshot.py` 在构造报告快照时统一除以 10000，输出字段 `amount_unit: "万元"`；报告中的预算、实际使用、超支和年度金额均为万元并保留两位小数。预算使用率等比例指标不做单位换算，MySQL 原始表和驾驶舱数据保持原值。报告正文中的“数据截至”显示为 `YYYY-MM-DD HH:MM:SS`，数据库审计字段仍保留 ISO 时间值。

## KIMI Prompt 与输出

可编辑 Prompt 位于：

`04-数据处理代码/pm/reporting/prompts/project_report_system.md`

Prompt 要求 KIMI 只返回 JSON：

- `management_summary`
- `key_observations[]`
- `risk_analysis[]`（`severity`、`project_codes`、`analysis`）
- `recommended_actions[]`（`priority`、`action`、`owner_role`、`due_window`、`expected_output`）

解析器会校验枚举、文本长度和项目编码白名单。未知项目编码的风险项会跳过；模型不可用或校验失败时使用确定性的 fallback 研判，不会阻断报告落库。

## 最终 Markdown 格式

`reporting/render.py` 固定生成六个章节：

1. 📋 管理摘要：指标表和关键数字加粗。
2. 📊 项目经营全景：预算/实际/超支对比表、Top 5 超支占比 Mermaid 饼图、预警等级 Mermaid 流程图。
3. ⚠️ 重点风险清单：风险表最多展示 Top 10，并额外保留全部 HIGH/红色预警项目；同一项目只展示一次。
4. 🧠 AI 深度研判：模型观察和风险归因，按 `🔴 HIGH`、`🟡 MEDIUM`、`🟢 LOW` 显示。
5. 🎯 建议行动：行动表包含优先级、事项、责任角色、完成时限和预期产出。
6. 📝 数据质量说明：没有足够依据时明确写“数据待补全”，不编造结论。

图表由程序根据快照绘制，项目编码会经过 Mermaid 标签清理；模型不能修改图表数字。钉钉客户端若不渲染 Mermaid，会仍然保留 Markdown 源码，审计表中的 `report_markdown` 保存完整正文。

## 使用方式

生产环境通过异步接口创建任务：`POST /api/v1/reports`。本地调试在 `04-数据处理代码/pm` 目录执行：

```powershell
python cli.py report --period weekly
python cli.py report --period monthly
python cli.py report --period weekly --dry-run
python -m unittest discover -s tests -v
```

返回 JSON 中的 `markdown` 可直接作为钉钉 Markdown 正文，`dingtalk_payload` 是可供推送服务使用的消息体。`--dry-run` 不调用 KIMI，使用确定性 fallback 预览格式。

## 配置

项目根目录 `.env`：

```dotenv
KIMI_BASE_URL=http://172.16.31.200:8112/v1
KIMI_MODEL=/home/prod/models/Kimi-K2.6
KIMI_API_KEY=
KIMI_TIMEOUT_SECONDS=90
# 留空时不发送 max_tokens，由 KIMI 服务决定上限
KIMI_MAX_TOKENS=
```

Kimi K2.6 请求会携带 `chat_template_kwargs: {"thinking": false}`。Prompt 文件使用 UTF-8 Markdown 管理，修改报告口径时优先修改该文件；只有 JSON 字段或校验规则变化时才需要修改 Python。

## 审计与降级

`ai_report_runs` 分别保存 `snapshot_json`、完整 `report_json` 和最终 `report_markdown`。KIMI 超时、请求失败或 JSON 校验失败时，状态标记为 fallback，仍使用快照事实生成六段式报告；钉钉投递与报告生成相互解耦，投递失败不会重复执行刷新和 KIMI 分析。
