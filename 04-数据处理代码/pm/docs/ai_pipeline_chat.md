# Pipeline AI 对话

`/pipeline` 顶部的“AI 分析”是只读流式对话。它复用已完成的钉钉 SSO 和“后台推送人ID”表中 `dashboard` 类型授权；未登录、会话失效或未授权人员不能读取快照，也不能调用流式接口。

## 数据边界

- 每次请求只读取最新一份 `PUBLISHED` Pipeline 快照，并将其 `sync_id` 和数据时点返回给页面。
- 只向模型传递字段白名单：项目概览、项目代码/状态/负责人、F1 计划节点、成本健康度、F8 闭环字段、F9 风险字段及人员项目覆盖。
- 项目代码必须在当前 F1 项目清单中精确存在；不会依据项目名称猜测代码。
- 不读取 `yida_raw_snapshots.raw_json`，不传递宜搭凭据、数据库连接信息或浏览器会话信息。
- AI 只能解释事实并给出建议；不提供写回宜搭、执行 SQL 或自动处置能力。整体计划与实际日期口径缺失时，不会输出“进度正常/滞后”结论。

## 流式接口

`POST /pipeline/ai/stream`，请求体：

```json
{
  "question": "当前最需要关注的风险有哪些？",
  "projectCode": null,
  "history": [{"role": "user", "content": "请先概览项目。"}],
  "conversationId": "可选 UUID"
}
```

`question` 最多 1000 字；浏览器最多携带 6 轮历史、每条最多 2000 字。响应为 `text/event-stream`，事件顺序为：

1. `meta`：`chatId`、`syncId`、数据时点和识别范围；
2. `facts`：服务端生成的事实卡片和数据限制；
3. 多个 `delta`：Kimi 的文本片段；
4. `done` 或 `error`：最终状态。

Kimi 未配置、超时或不可用时，接口输出基于快照的确定性事实汇总并以 `done.status=fallback` 结束；达到输出上限则返回 `error`，不会继续生成。

## 审计与容量

部署时 `engine.init_db()` 会幂等创建 `ai_chat_runs`。它只记录用户、问题、`sync_id`、范围、模型名、状态、输出字符数和最终回答，**不保存完整事实包或模型原始响应**。本次功能不自动删除审计记录；如需启用 90 天自动清理，应先另行确认保留期限和清理责任。

默认同一用户最多 2 个并发流式请求，单次输出最多 12,000 字，单次上游连接默认 60 秒：

```ini
KIMI_STREAM_TIMEOUT_SECONDS=60
AI_CHAT_MAX_OUTPUT_CHARS=12000
AI_CHAT_MAX_CONCURRENT_PER_USER=2
```

用户输入一律按纯文本渲染。模型输出使用受限 Markdown DOM 渲染，仅支持标题、加粗、行内代码、列表、表格、引用和代码块；所有原始内容均通过 `textContent` 写入，不能作为 HTML、SQL、脚本或宜搭写入指令执行。

每次回答结束后，界面显示来源：`Kimi 大模型流式分析` 或 `数据快照兜底（模型服务不可用）`。以服务端审计状态为准，不能通过响应速度判断。
