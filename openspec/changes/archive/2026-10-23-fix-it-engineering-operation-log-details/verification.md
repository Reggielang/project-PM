# IT工程操作日志明细修复验证

## 当前结论

本地实现已删除前端与服务端固定摘要替换，复用现有操作日志字段。Admin、PMO 按已有日志资格、页面授权及操作人范围查看明细；IT底单、单项目历史、文件等权限校验未改。

## 修改与反证

| 检查 | 实测结果 |
| --- | --- |
| 修复前接口复现 | 6 个角色/入口组合用例全部失败，详情被改为 IT工程维护 |
| 修复前桥接复现 | `367 passed, 6 failed`；失败的 6 个组合均被替换为固定摘要 |
| 最小修改 | `bridge-core.js::relabelLog()` 和 `routes_state.py::append_log()` 删除 IT专用操作/详情替换 |
| 字段与动作 | 回归覆盖编辑、新增、软删、导入、导出及非 IT日志；保留当前会话姓名处理、历史条目和原有追加条数 |
| 真实数据库 | 两类写入人、三种页面表示的操作与详情原样入库；旧的两条同秒固定摘要前后完全一致；Admin/PMO 可查询，其他角色及撤销日志页面授权者被拒绝 |

## 已运行命令与真实输出

服务端命令在 `05-驾驶舱/board` 运行；MySQL 命令使用本次新建、仅绑定本机的 `127.0.0.1:23317` 隔离容器，数据库为 `pm_it_test` 和 `pm_access_test`。未连接生产库。

| 命令 | 真实输出 | 退出码 |
| --- | --- | --- |
| `python -m pytest tests/test_it_projects.py tests/test_system_log.py tests/test_state_routes.py tests/test_action_log_search.py -q` | `176 passed in 5.15s` | 0 |
| `node tests/bridge.test.js` | `373 passed, 0 failed` | 0 |
| `python -m pytest tests/test_it_projects_mysql.py tests/test_action_log_search_mysql.py -q` | `20 passed in 61.87s (0:01:01)` | 0 |
| `python -m pytest tests/ -q` | `770 passed, 51 skipped in 17.40s` | 0 |

完整套件在未提供可选集成测试环境的进程运行，51 项 skip 不能视为通过；其中本次涉及的两个 MySQL 文件已另行在隔离库执行，20 项全部通过。接口及桥接复现测试先失败，再删除替换逻辑后通过。

## 浏览器与最终检查

浏览器执行命令为 `python -u -m tests.it_projects_browser_check`，使用上述隔离 MySQL，以及本机 `127.0.0.1:18777` 临时服务。已正确设置项目使用的 `PM_MYSQL_PASS` 等本地测试环境变量；服务退出时自动结束。

真实输出：

```text
IT日志浏览器验收通过：IT部/Admin × IT工程/数据中心四次修改，上传与入库保留明细，Admin/PMO查询、刷新与CSV导出一致，失败保存不新增日志，pageerror=0
```

另对数据库及两份导出逐项复查，真实输出：

```text
Persisted actions: {"底单网格编辑": 4, "底单新增行": 1, "导出底单": 2, "导入底单(整表替换)": 1, "底单删除行": 1}
Admin: 9 exported logs, all 4 edit details match captured uploads
PMO: 9 exported logs, all 4 edit details match captured uploads
```

| 证据 | 本地文件 |
| --- | --- |
| Admin 系统日志截图 | [it-operation-log-Admin.png](../../../05-驾驶舱/board/_work/it-engineering/it-operation-log-Admin.png) |
| PMO 系统日志截图 | [it-operation-log-PMO.png](../../../05-驾驶舱/board/_work/it-engineering/it-operation-log-PMO.png) |
| 四次编辑的原始上传明细 | [it-operation-log-uploads.json](../../../05-驾驶舱/board/_work/it-engineering/it-operation-log-uploads.json) |
| Admin 已加载日志导出 | [it-operation-log-Admin.csv](../../../05-驾驶舱/board/_work/it-engineering/it-operation-log-Admin.csv) |
| PMO 已加载日志导出 | [it-operation-log-PMO.csv](../../../05-驾驶舱/board/_work/it-engineering/it-operation-log-PMO.csv) |

最终检查在仓库根运行：

| 命令 | 真实输出 | 退出码 |
| --- | --- | --- |
| `openspec validate fix-it-engineering-operation-log-details --strict` | `Change 'fix-it-engineering-operation-log-details' is valid` | 0 |
| `git diff --check` | 无输出 | 0 |

OpenSpec CLI 另有全局 `config.json` 格式警告，已按默认配置执行；变更严格校验成功。已检查最终修改范围：两处业务代码、相关回归与浏览器验收脚本、README，以及本变更文档。原有未跟踪 `output/` 未改。

## 交付边界

本轮为本地实现与验证，不包含提交、发布、主规格同步或归档。旧日志不回填、不合并、不删除；日志长文本继续沿用其他底单的摘要格式，完整前后内容保留在单项目修改历史中。
