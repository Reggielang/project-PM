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

## 2026-10-22 业务库初始化

用户确认已勾选页面策略、入口可见后，明确要求导入初始数据。本次未修改角色策略或部署服务。

目标为 `.env` 配置的 `172.16.31.144:3306/project`。写前只读核对：IT底单总行数0、活动行数0、历史0；源表预演23条，ELN空序号保留。

实际命令 `python -X utf8 -m scripts.load_it_projects --apply` 退出0，输出 `state=initialized, rows=23, activeRows=23, reportYm=2026-09`。

写后回读校验实际输出：`{"state":"verified","activeRows":23,"allFieldsMatch":true,"initialHistory":23,"policiesUnchanged":true,"otherDatasetCountsUnchanged":true,"reportYm":"2026-09","nextPlanYm":"2026-10"}`。23条完整字段（含稳定id、换行、日期及进度）均与源表解析结果一致；23条初始历史分别归属23个项目。角色策略与写前一致，其他底单行数一致。业务数据可在刷新IT工程/IT工程底单后查看；本次未操作用户登录浏览器。

写前及校验记录分别保存在 `05-驾驶舱/board/_work/it-engineering/init-20261022-before.json`、`init-20261022-result.json`。本节为后续实际执行记录，前文“未执行”描述保留为原本地交付时的历史状态。

## 2026-10-22 IT表格体验优化

IT工程及其数据中心底单去除“可改N列”，保留行数；业务字段表头可切换升降序并显示方向，支持键盘操作。数字按数值、中文按本地顺序、优先级高/中/低、空值末尾。显示副本先排序再分页；未保存内容保留，保存仍提交原项目标识和版本。

| 命令 | 真实输出 |
| --- | --- |
| `node tests/bridge.test.js` | `365 passed, 0 failed`。新增4项覆盖列数提示、排序值序、全量排序后分页及搜索、排序后待保存内容和原版本提交。 |
| `python -X utf8 -m tests.it_projects_browser_check` | `IT浏览器验收通过：23条、表头排序与键盘、空值末尾、搜索、排序后编辑标识、双入口、编辑、历史转义、新增、跨年、失败保留、xlsx、标准回导、软删、Admin查看编辑与文件历史、2类无权角色隔离；pageerror=0`。 |
| `openspec validate add-it-engineering-dataset --strict` | `Change 'add-it-engineering-dataset' is valid`。用户级config.json警告同前。 |
| `git diff --check` | 无输出、退出0。 |

本次浏览器使用既有固定本地隔离库`pm_it_test`、Edge和模拟会话，不写业务库。已查看更新后的实际截图。未执行提交、推送或部署；界面变更需部署后在线上生效。

## 2026-10-22 IT表格紧凑布局

仅调整IT工程及对应底单的布局：行号36px、序号56px，字段按长度设置列宽；长文本默认38px高、聚焦90px，失焦还原。两入口共用IT专属样式，其他底单保持原布局。

| 验证命令 | 实际输出 |
| --- | --- |
| `node tests/bridge.test.js` | `365 passed, 0 failed`。 |
| `python -X utf8 -m tests.it_projects_browser_check` | `IT紧凑布局：{"widths":[36,56],"rowHeight":61.59375,"headX":[215,251],"bodyX":[215,251]}`；`IT浏览器验收通过：23条、双入口紧凑列宽行高与冻结列、表头排序与键盘、空值末尾、搜索、排序后编辑标识、双入口、编辑、历史转义、新增、跨年、失败保留、xlsx、标准回导、软删、Admin查看编辑与文件历史、2类无权角色隔离；pageerror=0`。 |
| `openspec validate add-it-engineering-dataset --strict` | `Change 'add-it-engineering-dataset' is valid`。用户级config.json警告同前。 |
| `git diff --check` | 无输出，退出0。 |

浏览器使用固定本地隔离库、Edge和模拟账号；在1600×1000与1280×900视口检查列宽、常态行高、横滚400px后的前两列对齐、长文本展开/收起与值不丢失，并在Admin的数据中心入口复查同样布局。IT工程与Admin底单截图已实际查看。测试HTTP服务及本次启动的测试MySQL容器已关闭，保留容器数据。未修改业务库、提交、推送或部署。

## 2026-10-22 导出文件命名检查

用户截图中的`底单_问题闭环底单_2026-08.xlsx`复现为网格导出使用`S.asOf`财务截止月。现将普通底单Excel、空白/全量模板、当前视图、驾驶舱CSV及系统日志的日期统一取点击导出时的北京时间日期（YYYY-MM-DD），使用共享`PMB.exportDate()`；原始看板HTML未修改。IT模板也补齐类型前缀及日期。月报Word/CSV继续使用所选报告月份，附件仍用原名，已保存的历史文件名保留其历史值。

| 验证命令 | 真实输出 |
| --- | --- |
| `node tests/bridge.test.js` | `369 passed, 0 failed`。新增用例覆盖财务8月/导出10月、下载与留档名称主体一致、北京时间跨日与跨年、IT模板命名；既有历史月报命名用例通过。 |
| `python -X utf8 -m tests.it_projects_browser_check` | `导出命名验收通过：底单_问题闭环底单_2026-10-22.xlsx；IT导出同用当天日期，留档同名，问题提出月仍2026-08`；其他IT维护回归通过，`pageerror=0`。 |
| `python -X utf8 tests/monthly_report_browser_check.py` | `BROWSER CHECK: 2 viewports passed; all API requests intercepted`。历史9月报告的Word/CSV文件名仍为`月度工作报告_2026-09.doc`、`月度报告数据明细_2026-09.csv`，内容财务截止月仍8月。 |
| `git diff --check` | 无输出、退出0。 |

下载验证使用固定本地隔离库`pm_it_test`及模拟账号，浏览器时钟设为北京时间2026-10-22；问题闭环和IT Excel均经实际服务端留档、CSV转xlsx及下载响应取得文件名。月报浏览器回归使用合成数据并拦截全部请求。未修改业务库、提交、推送或部署。
