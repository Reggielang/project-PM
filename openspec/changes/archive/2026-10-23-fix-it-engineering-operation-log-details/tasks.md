# 实施任务

## 1. 将回归用例改为保留明细

- [x] 1.1 更新 `tests/bridge.test.js` 的 IT固定摘要用例，按 IT部、Admin 与 `it`、`IT工程`、`data` 加 IT底单详情前缀组合验证本地日志和 `/api/log` 上传保留 `act`、`det`；同时验证历史他人操作人、非 IT日志及原有新增条数不变，运行相应用例确认现有摘要逻辑导致失败。
- [x] 1.2 在 `tests/test_it_projects.py` 补充 IT部、Admin 的 `/api/log` 原样转交用例，覆盖上述入口和非 IT日志混合提交，验证会话 `user_id` 归属、操作名称、详情和页面字段；运行用例确认旧服务端替换会失败。
- [x] 1.3 调整 `tests/test_it_projects_mysql.py` 中 PMO 不可见日志明细的旧断言，保留底单、历史、文件、快照等原有隔离断言，补充 PMO 在首屏日志与历史查询可见明细、无日志权限者不可见的验证；测试必须指向隔离库并记录运行或未运行状态。

## 2. 最小修复与文档

- [x] 2.1 删除 `static/bridge-core.js::relabelLog()` 和 `api/routes_state.py::append_log()` 两处 IT专用固定摘要替换，保留其余姓名处理、日志追加和入库流程；在 `05-驾驶舱/board` 运行 `python -m pytest tests/test_it_projects.py tests/test_system_log.py tests/test_state_routes.py tests/test_action_log_search.py -q` 及 `node tests/bridge.test.js`，确认新断言通过且非 IT日志回归无失败。
- [x] 2.2 在 README 的 IT工程说明中写明 Admin、PMO 按系统日志权限查看操作明细、其他 IT数据入口仍按原权限开放；核对说明与两份规格增量一致，不修改已归档变更。

## 3. 验证保存和查看链路

- [x] 3.1 在隔离 MySQL 运行 `python -m pytest tests/test_it_projects_mysql.py tests/test_action_log_search_mysql.py -q`，验证原操作与字段差异真实入库、Admin/PMO 查询及首屏日志一致、其他 IT数据权限不变；追加新明细前后对比旧摘要内容和条数，确认没有回填、去重或历史修改，未配置隔离库时明确报告 skip 及未验证范围。
- [x] 3.2 在本地隔离数据环境用真实浏览器分别从 IT工程、数据中心 IT底单成功编辑一行，核对字段前后值出现在上传请求、刷新后的系统日志和原有已加载日志导出；再验证保存失败保留未保存编辑且不产生成功编辑日志，交付截图或可复查记录。
- [x] 3.3 在仓库根运行 `openspec validate fix-it-engineering-operation-log-details --strict` 与 `git diff --check`，检查改动仅涉及约定范围；交付实际命令、真实输出和未完成验证，不执行提交、发布或归档。
