# 工程部工作清单实施验证

## 2026-10-27：按用户确认去掉区域、项目名称

表格、新增表单、历史弹窗、标准模板及导入导出均移除两列；服务端可写/可新增字段同步收口，标准文件由11列调整为9列（8个业务字段及记录标识）。已有业务数据、初装原文和完整历史保留；未执行数据库写入、迁移、初装、权限变更或部署。

本次只运行以下定向验证，未运行全量、MySQL或完整浏览器套件。命令在 `05-驾驶舱/board/` 执行。

| 命令 | 真实输出 |
| --- | --- |
| `python -X utf8 -m pytest tests/test_engineering_worklist.py -q -k 'dataset_fields_and_identity or source_retains_blank_fields or create_requires_work_item' --tb=short` | `3 passed, 32 deselected, 2 warnings in 1.39s` |
| `powershell -NoProfile -ExecutionPolicy Bypass -File _work/engineering-worklist/check-engineering-columns.ps1` | `6 passed, 0 failed` |

桥接定向命令只在内存中筛选现有名称以“工程部：”开头的6项检查；不新增产品配置，不写入Node文件。它校验工程部/Admin映射、越权入口、两个网格入口、新增表单缺少两项输入、真实 `csvForType` 的9列表头、旧原文仍保留及跨页草稿/版本。首次执行发现旧排序测试以已移除的项目名称控件定位行（`5 passed, 1 failed`），已改为用保留的项目内容控件定位，最终6项通过。Python的2条警告来自只读解析原Excel的扩展格式；未保存或修改源工作簿。

定向Node命令如下，先等待本文件现有检查注册完毕，再执行筛选结果；避免原自定义运行器在尚未注册工程部检查时结束。

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
@'
const fs = require('fs');
const path = require('path');
const Module = require('module');
const filename = path.resolve('tests/bridge.test.js');
const source = fs.readFileSync(filename, 'utf8')
  .replace('TESTS.push({ name, fn });', 'if (name.startsWith("工程部：")) TESTS.push({ name, fn });')
  .replace('async function main() {', 'async function main() { await Promise.resolve();');
const checks = new Module(filename, module);
checks.filename = filename;
checks.paths = Module._nodeModulePaths(path.dirname(filename));
checks._compile(source, filename);
'@ | node
```

---

后续状态（2026-10-26）：用户追加授权后，已在业务库完成工程部策略启用和3条源记录初装。[实际执行与读回记录](../../references/history/2026-10-26-engineering-worklist-initialization.md)。下文“未启用业务库”是此前本地交付时的历史边界。

日期：2026-10-26。变更：`add-engineering-worklist`，24/24项完成。实现了独立工程部页面、共享底单、手工角色授权、行版本与历史、标准导入导出及默认预演的初装/权限启用工具。

## 实际验证命令与输出

除OpenSpec和Git命令外，工作目录均为 `05-驾驶舱/board/`。

| 命令 | 实际输出摘要 |
| --- | --- |
| `python -X utf8 -m scripts.load_engineering_worklist` | `state=dry_run`，`rows=3`，`progressPct=[50.0,0,0]`；保留原表头“进度（10.23）”、TBD、姓名与空白，未写数据库。 |
| `python -X utf8 -m pytest tests/test_engineering_worklist.py tests/test_it_projects.py tests/test_page_access.py tests/test_state_routes.py tests/test_api.py -q --tb=short` | `282 passed, 2 warnings in 5.52s`。 |
| `node tests/bridge.test.js` | `412 passed, 0 failed`；本次新增6个用例，含真实55行、两页草稿与原ID/版本提交。 |
| `python -X utf8 -m pytest tests/test_engineering_worklist_mysql.py tests/test_it_projects_mysql.py tests/test_permission_management.py -q --tb=short` | `36 passed, 20 warnings in 472.05s (0:07:52)`，当时工程部文件含最初10项；其余为IT及权限管理回归。 |
| `python -X utf8 -m pytest tests/test_engineering_worklist_mysql.py -q -k 'activation or snapshot_failure' --tb=short` | `3 passed, 10 deselected, 6 warnings in 12.44s`，补齐新增的启用幂等/撤权、审计回滚和快照失败回滚。两次合计覆盖本文件13项，无跳过。 |
| `python -X utf8 -m tests.engineering_worklist_browser_check` | `state=PASS`、`sourceRows=3`、`standardColumns=11`、`pageerror=0`；双入口、填报、历史、导入导出、取消/确认删除、管理保存回显、独立权限、只读及旧会话撤权。 |
| `openspec validate add-engineering-worklist --strict` | `Change 'add-engineering-worklist' is valid`，退出码0。 |
| `git diff --check` | 无输出，退出码0。 |
| `git diff --quiet -- '05-驾驶舱/board/static/board.html' assets` | 无输出，退出码0。 |

源码测试的openpyxl警告来自源工作簿不受支持的扩展/条件格式；本次只读Excel，不保存工作簿。源文件逻辑字节SHA256仍为 `844e88ad73e9f5eb48107be9e2a94e2d01af1e5b5ce714fbfabae9039822b1c1`。

早期全量检查为 `2 failed, 894 passed, 97 skipped`；两处是新增页面后未更新的页面数量、默认排除专属底单的旧测试期望。修正期望后以上282项定向检查全部通过，未再次重复全量检查。开发中发现并修复工程部动态页启动时原生渲染器不识别新key、被拒导入产生未处理Promise的问题，最终浏览器为零pageerror。

## 隔离环境与可复现入口

MySQL测试仅使用本轮创建的本机Docker `mysql:8` 容器，监听 `127.0.0.1:13316`；库名固定为 `pm_engineering_test`、`pm_it_test`、`pm_access_test`。这些库只存合成角色/会话及测试记录，清理函数固定测试库名，不连接业务库。

运行MySQL用例前配置 `PM_ACCESS_TEST_PORT=13316`、`PM_ACCESS_TEST_PASSWORD=<隔离库密码>`。浏览器脚本还要求 `PM_MYSQL_HOST=127.0.0.1`、`PM_MYSQL_PORT=13316`、`PM_MYSQL_USER=root`、`PM_MYSQL_PASS=<隔离库密码>`、`PM_MYSQL_DB=pm_engineering_test`、`BOARD_AUTH_ENABLED=true`、`BOARD_SESSION_SECRET=test-secret`、`BOARD_SESSION_SECURE=false`。脚本自行启动和关闭18778端口本地服务，并关闭浏览器上下文。

## 页面与审计证据

| 证据 | 路径 |
| --- | --- |
| 桌面页面 | `05-驾驶舱/board/_work/engineering-worklist/engineering-desktop.png` |
| 手机页面 | `05-驾驶舱/board/_work/engineering-worklist/engineering-mobile.png` |
| 权限管理 | `05-驾驶舱/board/_work/engineering-worklist/engineering-permissions.png` |
| 浏览器结果 | `05-驾驶舱/board/_work/engineering-worklist/browser-result.json` |
| 桥接运行输出 | `05-驾驶舱/board/_work/engineering-worklist/bridge-results.log` |

工程部及Admin需要同时具备工程部页面授权，维护/标准导出另需编辑权限；IT部、PMO等其他角色不得凭全部项目、数据中心或文件ID读取工程部清单及文件。原系统日志资格可审计具体操作，不获得工程底单访问权。重复初装、并发写入、旧版本/指纹、软删ID回导、快照/审计失败均通过隔离验证。

## 交付边界

业务库未初装3条记录，未启用真实工程部/Admin策略或变更真实成员，未部署、提交、推送、同步主规格或归档。README已补充默认预演、显式执行、权限及回导说明。以上是本地代码和隔离验收结果，不代表真实账号或生产业务验收。

本轮完成后，隔离容器 `pm-engineering-test-20261026` 已停止；该容器以 `--rm` 创建。浏览器脚本已关闭18778端口服务与浏览器，验收截图和结果保留。OpenSpec最终实施状态为 `all_done`，进度 `24/24`。
