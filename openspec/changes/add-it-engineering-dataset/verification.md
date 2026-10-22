# IT工程本地验证记录

实现范围：`add-it-engineering-dataset`。按最新确认，IT部、Admin均可查看和编辑；仍要求相应页面与编辑/导出授权，其他角色无权访问。未修改表结构、主规格或原始看板源码。

## 实际结果

命令在 `05-驾驶舱/board` 执行，除特别注明外均退出0。

| 命令 | 实际输出 |
| --- | --- |
| `python -X utf8 -m pytest -q`（最终全量回归） | `813 passed in 175.21s (0:02:55)`，无跳过。 |
| `python -X utf8 -m pytest tests/test_it_projects.py tests/test_it_projects_mysql.py tests/test_page_access.py tests/test_permissions.py tests/test_permission_management.py tests/test_state_routes.py tests/test_dataset_concurrency.py tests/test_visibility.py -q` | `216 passed in 81.68s (0:01:21)`；后续新增策略缺失及分离撤权测试见下一行。 |
| `python -X utf8 -m pytest tests/test_it_projects_mysql.py -q` | `10 passed in 61.56s (0:01:01)`。 |
| `node tests/bridge.test.js` | `361 passed, 0 failed`。 |
| `python -X utf8 -m tests.it_projects_browser_check` | `IT浏览器验收通过：23条、双入口、编辑、历史转义、新增、跨年、失败保留、xlsx、标准回导、软删、Admin查看编辑与文件历史、2类无权角色隔离；pageerror=0`。 |
| `python -X utf8 -m scripts.load_it_projects` | `state=dry_run, rows=23, reportYm=2026-09`；警告：第6行缺序号，原样留空；日期按工作簿系统转换，月份文本保留，源进度0–1乘100。 |
| `python -X utf8 -m scripts.activate_it_engineering`（隔离库） | `state=ready`；IT部：`issues`增补`it,data`；Admin：`overview,data,log`增补`it`；保留各自原权限与范围，两个策略版本均为1。 |
| `openspec validate add-it-engineering-dataset --strict`（仓库根） | `Change 'add-it-engineering-dataset' is valid`；CLI同时提示用户级config.json无效并使用默认值。 |
| `git diff --check`（仓库根） | 无输出，退出0。 |

第一次全量回归为 `1 failed, 811 passed in 175.40s (0:02:55)`。失败在新增测试先撤销编辑权限、再撤销页面后仍断言文件返回404，实际先被编辑权限检查以403拒绝。现将两个撤权场景分开：无编辑权限时可读历史、写入403；恢复编辑权限并撤销it页面时历史403、文件404。上述10条MySQL测试已包含并通过该修正。

## 隔离与复现

使用本次新建的本机Docker容器 `pm-it-test-20261021`（mysql:8），仅绑定127.0.0.1:13316。事务、并发、权限、文件过滤和启用脚本均在 `pm_it_test` 实库验证，未用mock代替事务证据。浏览器使用Edge无头模式、签名模拟会话，未使用真实钉钉账号。

SQL测试环境：`PM_ACCESS_TEST_PORT=13316`、`PM_ACCESS_TEST_PASSWORD=it-local-test`。全量测试另设 `PM_ROSTER_TEST_PORT/PASSWORD`、`PM_PUSH_LOG_TEST_PORT/PASSWORD` 为相同值，`PM_KM_TEST_DB=1`，`PM_MYSQL_HOST=127.0.0.1`、`PM_MYSQL_PORT=13316`、`PM_MYSQL_USER=root`、`PM_MYSQL_PASS=it-local-test`、`PM_MYSQL_DB=pm_km_test`。库名分别为固定隔离库 `pm_access_test`、`pm_roster_test`、`pm_km_test`、`pm_it_test`。重复全量测试前清空的仅为本次容器中 `pm_access_test.board_action_log`，避免历史日志计数用例受上一次运行影响。

浏览器环境：上述ACCESS变量及MySQL连接指向 `pm_it_test`，`BOARD_AUTH_ENABLED=true`、`BOARD_SESSION_SECRET=test-secret`、`BOARD_SESSION_SECURE=false`、`DINGTALK_SSO_APP_KEY=test-client`、`DINGTALK_CORP_ID=test-corp`。验收脚本在写数据前强制检查本机固定库和端口，自行启动并关闭18777端口HTTP进程。未指定隔离库的保护检查实际结果：`测试库保护验证通过：未指定隔离库时，在启动服务及写数据前拒绝执行。`

截图已实际查看：

| 场景 | 本地路径 |
| --- | --- |
| IT工程页面 | `05-驾驶舱/board/_work/it-engineering/it-engineering-desktop.png` |
| 修改历史及文本转义 | `05-驾驶舱/board/_work/it-engineering/it-engineering-history.png` |
| Admin底单维护及侧边栏 | `05-驾驶舱/board/_work/it-engineering/it-engineering-admin.png` |

## 真实环境未执行项

此前默认业务库的角色策略只读预演失败：`pymysql.err.OperationalError: (2003, "Can't connect to MySQL server on '172.16.31.144' ([WinError 10061] ...拒绝连接...)")`。未在业务库初装23条或执行权限启用，未部署、推送、同步主规格、归档或核对全体IT人员真实账号。实际启用仍需在目标环境部署代码后执行README中的两个`--apply`命令，或通过现有权限管理为Admin及IT部勾选IT工程并保留编辑/导出权限。

本地验证证明实现行为，不代表生产部署、全员授权或业务验收完成。

最终状态：18/18实施任务完成；`git diff --check`无输出、退出0，严格规格校验通过。本次测试HTTP服务已关闭；仅停止本次创建的`pm-it-test-20261021`容器，保留容器和数据，未删除卷。
