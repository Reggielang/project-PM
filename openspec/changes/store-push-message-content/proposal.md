# Proposal

## Why

`board_push_log` 目前只记录收件人、涉及行、发送结果和错误，不保存实际提交给钉钉的消息。事后无法核对问题周提醒和项目未更新提醒分别向收件人发送了什么内容。

## What Changes

- 扩展 `board_push_log`，保存每次正式发送尝试的消息标题和完整 Markdown 正文。
- 问题周提醒和项目未更新提醒都在成功或失败的发送记录中写入本次提交给钉钉的标题与正文；失败记录表示尝试发送的内容，不表示已送达。
- 保留现有按周期、消息类型和收件人去重及失败重试口径；预演和现有重定向测试不写推送台账。
- 新列允许为空以保留历史记录；历史消息原文无法可靠还原，不做回填。

## Capabilities

### New Capabilities

- `notify/push-log`：正式提醒的逐收件人发送记录保存完整消息内容，覆盖问题周提醒和项目未更新提醒。

### Modified Capabilities

- 无。`notify/issue-reminder` 已要求逐收件人记录发送结果，本变更补充跨提醒类型的消息内容留痕要求。

## Impact

- 数据库：`board_push_log` 建表定义与已有表的幂等加列。
- 代码：`scripts/push_issue_reminder.py` 的共用 `record` 函数及两类提醒的调用点。
- 验证与文档：相关 pytest、`README.md` 中的推送台账说明；接口地址、请求体和 cron 不变。
