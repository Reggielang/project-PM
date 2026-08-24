# AI 项目整体汇报（第一期）

## 目标

基于 MySQL 中已经落库的 PM 看板指标生成一份中文项目整体汇报。KIMI 只负责对受控数据快照作文字研判；项目数量、成本、预警等数值全部由程序查询、渲染。

## 使用方式

生产环境由后端异步接口 `POST /api/v1/reports` 创建 `REPORT` 任务。该任务固定先执行 F1/F3 刷新，再生成报告；Postman 请求示例见 [backend_api.md](backend_api.md)。

以下 CLI 命令仅用于本地调试、运维排查或免 HTTP 的验证：

在 `04-数据处理代码/pm` 目录执行：

```powershell
python cli.py report --period weekly
python cli.py report --period monthly
python cli.py report --period weekly --dry-run
python -m unittest discover -s tests -v
```

默认向标准输出返回 JSON，其中 `markdown` 可直接作为钉钉 Markdown 消息正文，`dingtalk_payload` 是可供人工查询或其他自动化使用的消息体。`--dry-run` 不调用模型，用确定性内容预览。

## 配置

以下配置均位于项目根目录 `.env`，不得提交到 Git：

```dotenv
KIMI_BASE_URL=http://172.16.31.200:8112/v1
KIMI_MODEL=/home/prod/models/Kimi-K2.6
KIMI_API_KEY=
KIMI_TIMEOUT_SECONDS=90
# 留空时不发送 max_tokens，由 KIMI 服务端决定输出上限；也可填写 256~8192
KIMI_MAX_TOKENS=
```

若内部网关不要求鉴权，`KIMI_API_KEY` 可留空；若要求鉴权，填写由公司分配的密钥。当前地址为内网 HTTP，部署网络需限制为公司可信网段；若网关支持 HTTPS，应优先切换 HTTPS。

`KIMI_MAX_TOKENS` 留空时，程序不会向 KIMI 请求发送 `max_tokens`，由 KIMI 网关和模型自身决定输出上限；填写数值时必须在 `256~8192` 范围内。

KIMI K2.6 请求会传入 `chat_template_kwargs: {"thinking": false}`，关闭推理过程输出，避免报告生成预算被内部思考占满。

报告系统 Prompt 单独保存在 `04-数据处理代码/pm/reporting/prompts/project_report_system.md`，使用 UTF-8 Markdown 编码。需要调整报告口径、分析重点、输出字段说明或限制条件时，直接编辑 Markdown 正文即可，不需要修改 Python 代码；程序每次调用 KIMI 时重新读取并按文件顺序拼接。文件缺失、格式错误或段落不完整时，本次报告会按既有机制降级为确定性报告。

Markdown 文件按 UTF-8 纯文本读取，不需要额外的 YAML 解析依赖。

## 数据契约

输入只读取固定白名单表：`kpi_overview`、`v1_stage_dist`、`v2_yearly_target`、`v2_lag_list`、`v3_dept`、`v4_cost`、`v4_cost_yearly` 和 `v_alert`。白名单内的报告指标保留全部数据行，不再按前 N 条截断；项目明细、人员姓名、数据库密码和 API 密钥不会进入模型上下文。

“完整快照”指完整保留上述报告范围内的派生指标，而不是把原始宜搭表单或整库内容发送给模型。快照会补齐年度目标/完成数/完成率、延期目标日期与 RAG、成本明细、预警生成时间和部门负责人数量等报告字段；文本字段仍会做换行清理和单字段长度保护。

输出稳定为：

```json
{
  "status": "ok | fallback | preview",
  "period": "weekly | monthly",
  "snapshot": {},
  "insights": {},
  "markdown": "",
  "dingtalk_payload": {"msgtype": "markdown", "markdown": {"title": "", "text": ""}}
}
```

模型输出必须是 JSON，且项目代码只能来自输入快照；程序校验失败、超时或模型不可用时，`status` 为 `fallback`，仍生成只含确定性指标和默认建议的报告。

审计表 `ai_report_runs` 会分别保存输入快照（`snapshot_json`）、完整结果 JSON（`report_json`）和可直接推送的最终 Markdown 正文（`report_markdown`），便于回看每次实际生成内容。

模型可在自然语言中引用与快照一致的阿拉伯数字，且输出列表不会被程序截断。进度数据缺失时，仅过滤“进度正常”“无滞后”“按计划推进”等缺少依据的结论；“需补齐进度日期”等数据质量建议可保留。

## 边界与验收

- 必须：从 `.env` 读取 KIMI 配置；给模型发送完整的报告范围快照；校验模型 JSON；不记录密钥；模型失败可降级。
- 暂不做：无鉴权公开 HTTP 接口、同比/环比历史分析。
- 验收：`report --dry-run` 能生成可消费 JSON；KIMI 可用时 `report` 生成 AI 研判；进度指标为空时报告明确提示数据缺失；全部单元测试通过。

## 钉钉报告推送

生产服务使用 `POST /api/v1/dingtalk/reports` 创建 `REPORT_PUSH` 异步任务，固定执行“刷新 → 生成报告 → 企业机器人逐人发送 Markdown”。收件人来自宜搭“后台推送人ID”表单（`FORM-83D030CFDE59496E92E0A916E2B5CF37NK7L`）中 `单选=AI-report` 的推送人，与甘特图项目名单隔离。每位收件人有一条独立投递审计记录；只可重试明确 `FAILED` 的记录，`SENDING` 不自动重发。详细 Postman 示例见 [backend_api.md](backend_api.md)。
