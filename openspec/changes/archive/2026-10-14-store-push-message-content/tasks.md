# Tasks

## 1. 表结构与兼容

- [x] 1.1 在 `db/engine.py` 的建表定义和 `ensure_schema()` 中加入 `message_title`、`message_text` 可空列；用测试库旧表连续运行两次 `ensure_schema()`，验证列类型、旧记录及 `once_key` 去重结果不变。

## 2. 两类提醒写入原文

- [x] 2.1 扩展共用 `record` 写入函数，保存完整标题和 Markdown 正文；用假数据库断言中文、换行和链接原样进入 INSERT 参数，且旧字段与成败值保持正确。
- [x] 2.2 更新问题周提醒成功、失败分支传入实际发送参数；用假钉钉客户端验证成功与失败记录的原文一致，并验证预演、重定向测试不写台账。
- [x] 2.3 更新项目未更新提醒成功、失败分支传入实际发送参数；用假钉钉客户端验证两类结果均记录原文，已成功收件人仍按月份跳过、失败仍可重试。

## 3. 文档与整体验证

- [x] 3.1 更新 `README.md` 的 `board_push_log` 说明和项目提醒段落；核对其描述包含新增列、旧行为空及两类提醒的记录范围。
- [x] 3.2 运行 `python -m pytest -q tests/test_push_reminder.py tests/test_project_inactivity.py` 与 `git diff --check`；记录真实结果，并确认测试没有调用真实钉钉发送接口。
