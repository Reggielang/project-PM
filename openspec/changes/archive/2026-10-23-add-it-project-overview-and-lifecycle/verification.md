# IT项目总览与生命周期实施验证

验收日期：2026-10-23（Asia/Shanghai）。本记录覆盖本地实现与隔离库验收，任务清单为 `tasks.md`。

## 实现结果

| 项目 | 已实现行为 |
|---|---|
| 左侧菜单 | IT项目分组，下设IT项目总览、IT工程；共用既有it授权，兼容旧页面状态；Admin同时启用KM和日志后的导航也保留一组IT菜单 |
| 当前阶段 | 需求与方案 → 开发与实施 → 测试与验证 → 上线试运行 → 验收；新填和主动修改采用标准下拉，存量原文按对应记录兼容 |
| 独立项目状态 | 正常、项目暂停、项目终止；任意阶段可切换，保留阶段、进度、日期及月份；旧行读取按正常，不隐式写入 |
| 总览 | 六项指标、四类进度状态和待补齐说明、部门与阶段分布、滞后原因辅助分类、进度全景、三级规则风险及原文证据明细 |
| 数据口径 | 从当前获准读取的保存后底表现算；缺失进度不当0，月份或待定不补日期，基准日按Asia/Shanghai自然日 |
| 写入兼容 | 工程与数据中心字段一致，导出含项目状态；旧文件缺列保留状态；同一记录未变的旧阶段可回导，新自由文本仍拒绝 |
| 草稿保护 | 父菜单折叠不清空草稿；工程/数据中心离开均确认；取消保留内容，确认离开不自动保存；未失焦输入和原阶段首尾空白也不丢失 |
| 审计与权限 | 行版本、整表指纹、行历史和具体日志继续生效；伪造子视图、撤销IT授权与无编辑权限不绕过服务端 |

## 代码位置

| 范围 | 文件 |
|---|---|
| 字段及历史兼容 | `05-驾驶舱/board/data/datasets.py`、`api/routes_state.py`、`scripts/load_it_projects.py` |
| 聚合、图表和风险规则 | `05-驾驶舱/board/static/bridge-it-overview.js`（新增） |
| 两级菜单及网格 | `05-驾驶舱/board/static/bridge-it.js`、`static/bridge-grid.js` |
| 资源加载 | `05-驾驶舱/board/data/board_html.py` |
| 测试 | `tests/test_it_projects.py`、`tests/test_it_projects_mysql.py`、`tests/bridge.test.js`、`tests/it-overview.test.js`（新增）、`tests/it_projects_browser_check.py` |
| 使用口径 | 根目录 `README.md` 的“IT项目总览与工程底单” |

## 命令与真实输出

下列测试命令均在 `D:/projects/project-PM/05-驾驶舱/board` 执行。

| 命令 | 本次真实输出 |
|---|---|
| `python -X utf8 -m pytest tests/test_it_projects.py tests/test_page_access.py tests/test_permission_management.py tests/test_state_routes.py -q` | `175 passed, 12 skipped in 2.41s` |
| `python -X utf8 -m pytest -q -rs` | `789 passed, 53 skipped in 17.09s` |
| `node tests/bridge.test.js` | `377 passed, 0 failed` |
| `node tests/it-overview.test.js` | `11 passed, 0 failed` |
| `python -X utf8 -m pytest tests/test_it_projects_mysql.py -q`（设置下述隔离环境） | `14 passed in 58.73s` |
| `python -X utf8 -u -m tests.it_projects_browser_check`（设置下述隔离环境） | `IT浏览器验收通过`、`pageerror=0`；完整范围见下方输出摘录 |

全量的53项跳过均来自未给该次命令配置各自的隔离MySQL。其中IT的14项已另行在本机 `pm_it_test` 执行并通过；其余39项分别属于权限库、日志搜索、KM台账、权限迁移、推送日志和花名册等隔离库测试，本次未运行这些独立集成用例。普通单元测试不连接真实钉钉或宜搭。

本次隔离环境为 Docker容器 `pm-it-overview-test-20261023`、镜像 `mysql:8`、地址 `127.0.0.1:23318`、数据库 `pm_it_test`。测试连接使用root和本次临时测试口令 `it-overview-test`。浏览器服务器只绑定 `127.0.0.1:18777`，脚本校验端口、主机、库名后启动，结束时自动关闭。

```powershell
$env:PM_ACCESS_TEST_HOST='127.0.0.1'
$env:PM_ACCESS_TEST_PORT='23318'
$env:PM_ACCESS_TEST_PASSWORD='it-overview-test'
python -X utf8 -m pytest tests/test_it_projects_mysql.py -q

$env:PM_MYSQL_HOST='127.0.0.1'
$env:PM_MYSQL_PORT='23318'
$env:PM_MYSQL_USER='root'
$env:PM_MYSQL_PASS='it-overview-test'
$env:PM_MYSQL_DB='pm_it_test'
$env:BOARD_AUTH_ENABLED='true'
$env:BOARD_SESSION_SECRET='test-secret'
$env:BOARD_SESSION_SECURE='false'
$env:PM_API_KEY='test-pm-api-key'
python -X utf8 -u -m tests.it_projects_browser_check
```

浏览器真实输出摘录：

```text
IT总览验收：六卡与独立计算一致，1600/1280/768/390布局无横向溢出，子视图刷新恢复
IT状态验收：暂停只改状态，阶段下拉保存，工程/数据中心双入口一致
IT菜单验收：父项折叠保留草稿；工程/数据中心取消离开保留，确认离开不自动保存
IT紧凑布局：{"widths": [36, 56], "rowHeight": 61.59375, "headX": [215, 251], "bodyX": [215, 251]}
IT日志浏览器验收通过：IT部/Admin × IT工程/数据中心四次修改，上传与入库保留明细，Admin/PMO查询、刷新与CSV导出一致，失败保存不新增日志，pageerror=0
IT浏览器验收通过：23条、双入口紧凑列宽行高与冻结列、表头排序与键盘、空值末尾、搜索、排序后编辑标识、双入口、编辑、历史转义、新增、跨年、失败保留、xlsx、标准回导、软删、Admin查看编辑与文件历史、2类无权角色隔离；pageerror=0
```

另以相同本地服务器和隔离库执行Admin跨时区截图核对，浏览器设为 `America/Los_Angeles`，时间固定为 `2026-10-22T10:00:00+08:00`。真实输出：

```text
Admin总览跨时区验收通过：浏览器America/Los_Angeles，基准日仍为Asia/Shanghai的2026-10-22；总数与底表一致；pageerror=0
```

以上23条与截图日期是隔离验收夹具；实现中的总数、比例和基准日均没有写死。提案中的32条是规划时业务底表的只读快照。

## 自我攻击与修正证据

| 反例 | 实测结果 |
|---|---|
| 新状态未登记、旧文件清空状态 | 测试先行的接口契约最初为 `6 failed, 27 passed`；实现后相关接口组155项通过，后续全量通过 |
| 旧阶段已被他人标准化，值校验遮住冲突提示 | 新回归先得到422而失败；加入读取版本/指纹的前置冲突提示，事务内继续校验，最终单元与隔离MySQL均验证旧页面、旧文件返回409 |
| 标准阶段锁死历史、挪用别行旧值 | 同一记录未变原值可往返；新行和别行旧值拒绝；专项源表仍解析23条，原文保留 |
| 暂停覆盖阶段、并发覆盖或失败事务部分写入 | 隔离MySQL核对前后整行相等（仅状态变化）；过期版本和指纹409；中途失败全部回滚 |
| 0%逾期重复计数、100%误判滞后、空进度误算0 | 纯计算固定基准日用例通过；四类互斥，未知值单列，平均75.0%的样本验证通过 |
| 有草稿时点父菜单/子菜单丢内容 | 真实工程页、数据中心两入口均验证取消保留，确认离开不写入；未失焦输入也确认 |
| 新增状态列导致冻结列偏移 | 浏览器发现总宽度分配使首列变成38.875px；将总宽度修正为2492px后，冻结列36/56px，滚动前后x坐标215/251不变 |
| 历史阶段首尾空白在聚焦后产生假修改 | 新增回归先失败，再保留未改变的原值；最终桥接377项通过 |
| 规则推断冒充事实、原文脚本执行或同名项目合并 | 原因仅辅助归类并保留证据；原文转义；两条同名记录按各自标识分别显示；浏览器pageerror=0 |
| KM/日志重建导航覆盖IT分组 | Admin同时启用KM、IT、数据中心及日志，切至KM再返回工程，分组仍唯一且可用 |

## 截图与边界

截图位于 `05-驾驶舱/board/_work/it-engineering/`：

| 文件 | 内容 |
|---|---|
| `it-overview-1600.png`、`it-overview-1280.png` | IT部桌面总览 |
| `it-overview-768.png`、`it-overview-390.png` | 平板和窄屏总览 |
| `it-overview-admin-full.png` | Admin总览全页（跨时区验收） |
| `it-overview-panorama.png`、`it-overview-risks.png` | 阶段、原因、进度全景及风险依据 |
| `it-engineering-desktop.png`、`it-engineering-history.png` | 工程网格及历史原文 |

关键词分类不能证明实际因果；缺少完整日期的项目不能可靠判定是否滞后，页面已显示限制及原文。

本次只修改工作区代码和文档，所有验收写入均在本机隔离库。没有执行业务库批量迁移、SQL结构变更、真实账号授权变更、提交、推送、部署、主规格同步或归档。运行完成后停止本次测试容器，保留隔离库供复查。

## 最终规划与工作区检查

在仓库根执行：

```text
openspec validate add-it-project-overview-and-lifecycle --strict
Change 'add-it-project-overview-and-lifecycle' is valid

git diff --check
（无输出，退出码0）
```

OpenSpec用户级全局配置仍提示 `Invalid JSON ... using defaults`；本变更根目录解析正确、严格验证命令退出码0，该警告未作为验证失败。规划、19项实施任务和本记录保留在变更目录；主规格同步与归档由后续操作处理。

## 权限管理名称补齐验收（2026-10-23）

用户确认两个子页面继续共用既有 `it` 授权。`static/permissions.html` 和 `api/pages.py` 的权限自检均显示“IT项目（总览、工程）”。不增加授权项，不改表结构或业务库角色策略。README 新增“新增页面的权限同步要求”，同时按用户要求保存长期记录。

自我攻击：名称改对但撤权只隐藏一个入口、保留数据中心就仍可读写 IT 数据，或旧子视图绕过撤权。证伪方法是在隔离库通过真实权限管理 UI 取消勾选、保存并刷新，再以同一 IT 会话伪造总览和工程状态、请求底单/历史和直接写入；恢复勾选后验证两页可用。

以下命令在 `D:/projects/project-PM/05-驾驶舱/board` 执行；浏览器沿用上文 `127.0.0.1:23318/pm_it_test` 隔离配置，未改业务库。

| 命令 | 本次真实输出 |
|---|---|
| `python -X utf8 -m pytest -q` | `789 passed, 53 skipped in 24.83s` |
| `python -X utf8 -u -m tests.it_projects_browser_check` | 以下完整共享权限输出；其余原有 IT 浏览器验收亦通过，`pageerror=0` |
| `openspec validate add-it-project-overview-and-lifecycle --strict`（仓库根目录） | `Change 'add-it-project-overview-and-lifecycle' is valid` |
| `git diff --check`（仓库根目录） | 退出码0，无空白错误；Git 提示 `api/pages.py` 的 LF 将在下次 Git 操作时转为 CRLF |

53 项跳过的原因同上：该次普通回归命令未配置各自独立 MySQL 测试环境。此次共享授权的保存、撤权和恢复通过浏览器在真实隔离 MySQL 中完成；不将 skip 当作集成测试通过。

```text
IT共享权限验收通过：管理页和权限自检名称一致；单项勾选保存并刷新；撤权保留数据中心但总览/工程及IT数据同时失效，伪造两种视图及写入均拒绝；恢复后两页可用；pageerror=0
```

浏览器还检查全部已注册页面的权限管理标签均非空、权限自检不回退到英文页面代码，以及 PMO 的 IT 共享权限项不可选。

截图：`05-驾驶舱/board/_work/it-engineering/it-shared-permission-management.png`（隔离夹具，IT部2名成员）。截图在角色成员数据加载完成后另外核验并重新采集，输出为 `权限管理截图核验通过：共享名称、勾选状态、IT部2名成员一致；pageerror=0`。

本变更补充任务完成后为21/21项。本轮未提交、推送、部署、同步主规格或归档；验收服务结束后关闭，本轮启动的隔离 MySQL 容器停止并保留数据。

## 图表悬停与列宽补充验收（2026-10-23）

本轮只调整前端显示。环图、图例及各条形使用与其他驾驶舱相同的原生 `title` 提示；保留直接数值和明细。紧凑列宽在工程与数据中心共用：

| 字段 | 修改前 | 修改后 |
|---|---:|---:|
| 综合优先级 | 96px | 80px |
| IT负责人 | 100px | 80px |
| 业务部门负责人 | 120px | 104px |
| 项目状态 | 120px | 88px |
| 整体进度 | 112px | 96px |

表格总宽2492→2392px，等于所有列宽之和；同时压缩这五列表头留白，排序箭头和原文字完整显示。

命令均从 `D:/projects/project-PM/05-驾驶舱/board` 执行。

| 命令 | 本次真实输出 |
|---|---|
| `node tests/it-overview.test.js` | `11 passed, 0 failed` |
| `node tests/bridge.test.js` | `377 passed, 0 failed` |
| `python -X utf8 -u -m tests.it_overview_hover_browser_check` | 下方悬停验收输出 |
| `python -X utf8 -u -m _work.it_grid_layout_check` | 下方列宽验收输出 |

```text
IT悬停验收通过：环图5种扇区命中、图例、部门分段、阶段/原因、项目进度；1600/768/390宽度、0值/100%/空表及文本转义；pageerror=0
IT列宽验收通过：优先级80、IT负责人80、业务负责人104、项目状态88、整体进度96px；工程/数据中心×1600/1280，表头与输入框无溢出，聚焦不改值；pageerror=0
```

悬停验收读取真实总览JS模块，用实际鼠标坐标及 `elementFromPoint` 验证扇区命中与原生title；部门的25.0%和原因的100.0%分别按独立夹具确认。浏览器原生提示由浏览器显示，不另绘制弹层。

列宽验收通过 `render_board` 和全部真实桥接脚本生成完整页面，本地拦截网络并注入3行固定夹具；测量表头、排序按钮和输入框的真实边界，五列分别为80/80/104/88/96px。此项为浏览器布局验证，未连接业务库，也不代表本轮重跑了数据库事务或权限集成验收。桥接回归中的行数/行键不匹配警告来自已有故意构造的不一致夹具，结果为377通过、0失败。

截图位于 `05-驾驶舱/board/_work/it-engineering/`：`it-overview-hover.png` 与 `it-grid-compact-{engineering,data}-{1600,1280}.png`。布局夹具的3行不冒充业务库当前项目数。

本轮未运行服务端全量pytest或数据库集成测试，因为没有后端、存储和权限代码变更；此前结果保留在前述分轮记录。补充后任务23/23项。未提交、部署、同步主规格或归档。
