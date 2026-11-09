# 实施与验证记录

2026-11-09 状态纠正：此前“全量前端已完成”的结论不成立。前轮完成了框架迁移和部分业务验证，但图表、界面和操作存在偏差，相关任务重新打开后，现已完成本地逐项视觉与操作复核。本次必须保持 `6f40aed` 最终界面的展示和操作，只替换 React 与 Ant Design 实现。旧运行文件仍按用户要求退役。

当前验收记录见 [ui-preservation-review.md](ui-preservation-review.md)：124项新旧对照、11项组件状态、三种宽度、838张有效截图；索引405次切换检查通过。六组浏览器单次完整运行通过；全量前端33文件136用例通过，最终修复另有3文件12用例通过。最后类型检查与构建通过（1608模块，19.53s）。任务57/57完成；真实账号、生产环境和Word打印分页仍不在本次本地网页验收结论内。

以下 2026-11-07 结果保留为历史记录，不能代替本轮还原验收；本轮结果见 ui-preservation-review.md。未提交、推送、部署或修改业务数据。

## 本轮复查与纠正

| 发现 | 处理 |
|---|---|
| 计划中混入了旧前端没有的“关键指标周更新状态”展示 | 按用户“发现过度实施请更正”的要求，删除新增面板、只读接口和对应新增测试；任务7.2恢复为原预警铃铛与项目定位。原周提醒脚本与测试未改动 |
| 导航图标的英文名称混入IT菜单名称，折叠时访问名称不稳定 | 装饰图标不参与可访问名称，叶菜单保留中文标签；真实浏览器重新验证 |
| 处方/FDA异步回填时表单尚未挂载 | 先挂载Form再展示数据字段，保留原草稿与保存行为 |
| 新代码采用已弃用的List | 附件和成员列表使用Ant Design 6.7现有Listy，未增加依赖或虚拟滚动配置。依据：[官方Listy文档](https://ant.design/components/listy-cn/) |
| 退出请求失败会留下未处理Promise错误 | 捕获失败后仍按原业务行为返回首页；浏览器覆盖200和503 |
| 原权限用例检查首页HTML，换成空壳后可能误通过 | 改查实际 `/api/ui-context` 响应，先断言200，再检查私有内容及行键；保留直接请求、下载和历史拒绝断言 |
| 旧V6文件与测试仍在，运维文字混有旧注入方式 | 删除16个旧静态文件、旧装配模块、16个旧DOM测试/探针及4个脚本探针，共37个文件；保留原后端业务测试。README和context更新为新应用 |
| 镜像构建上下文包含本地工作产物的风险 | `.dockerignore` 排除 `board/_work/`、本机产物、环境文件与钉钉缓存 |

## 验证命令与真实输出

前端命令在 `05-驾驶舱/frontend/`，Python命令在 `05-驾驶舱/board/`，Docker命令在 `05-驾驶舱/`，OpenSpec/Git命令在仓库根执行。

| 检查 | 命令 | 实际结果 |
|---|---|---|
| 前端类型检查 | `npm.cmd run typecheck` | `tsc --noEmit`，退出码0；最终Linux构建再次执行同一检查 |
| 前端全量测试（纠正表单与列表后） | `npm.cmd run test -- --maxWorkers=2` | `Test Files 33 passed (33)`；`Tests 135 passed (135)`；`Duration 246.03s` |
| 删除旧实现后的后端全量 | `python -X utf8 -m pytest tests -q -p no:cacheprovider --tb=short --basetemp=D:/projects/project-PM/output/ant-pytest-25177c8b4f3e4bdcacb6fe65c46511c4` | `1013 passed, 103 skipped, 2 warnings in 17.08s` |
| IT/工程权限快照复验 | `python -X utf8 tests/ant_mysql_check.py tests/test_it_projects_mysql.py tests/test_engineering_worklist_mysql.py` | `27 passed, 26 warnings in 161.16s`；临时MySQL容器已移除 |
| 双浏览器与真实事务 | `python -X utf8 tests/ant_mysql_check.py tests/test_ant_two_sessions.py` | `1 passed in 26.05s`；两个独立浏览器会话，经真实FastAPI接口进入隔离MySQL；临时容器已移除 |
| 其他隔离MySQL业务用例 | `python -X utf8 tests/ant_mysql_check.py` | 前轮完整运行输出 `1 failed, 77 passed, 26 warnings in 260.49s`；唯一失败是新增双浏览器测试对空数据集的读取断言，修正后以上述独立命令通过。不能把这次输出写成一次78 passed |
| 原生Office文件打开 | `python -X utf8 tests/ant_report_office_check.py` | `Office report open checks: PASS; exported PDF remains DLP-protected, visual layout not verified` |
| Linux生产构建 | `docker build -t pm-board-ant-design:verification-20261107 .` | `3210 modules transformed`；`built in 14.02s`；退出码0 |
| 最终单容器 | `python -X utf8 tests/ant_container_check.py` | `Ant Design final container checks: PASS`；`Python runtime; no Node executable`；`page_errors: []`；`failed_requests: []`；临时容器已移除 |
| OpenSpec | `openspec validate refactor-frontend-ant-design --strict` | `Change 'refactor-frontend-ant-design' is valid` |
| 修改格式 | `git diff --check` | 退出码0，无空白错误；Git提示3个既有文件下次写入会转CRLF |

103个跳过项属于需要显式隔离MySQL配置的用例。通过单独的临时数据库入口验证了本次需要的权限、事务、日常财务、IT、工程、人员效率及专项场景；年度财务覆盖、历史迁移等不在本次执行范围。openpyxl警告涉及源工作簿的扩展及条件格式读取，不是业务断言失败。

后端完整输出保存在 `output/ant-design-frontend/backend-regression.log`。隔离库中的失败场景检查服务端状态、底单内容、行历史和角色版本；没有连接业务库或发真实通知。

## 浏览器验收

用本机Edge和Python Playwright执行；接口桩全部使用合成数据。统一入口是 `tests/ant_browser_check.py`，也可单独运行表中的脚本。统一入口包含下面六个顺序检查；本轮各脚本分别通过，未把先前中途失败的整组运行记为整组通过。

启动方式：

```powershell
python C:/Users/honglang.luo5379/.agents/skills/webapp-testing/scripts/with_server.py --server "npm.cmd --prefix ../frontend run dev -- --host 127.0.0.1 --port 5196 --strictPort" --port 5196 -- python -X utf8 tests/ant_browser_check.py
```

上面 `with_server.py` 是本机已安装的浏览器测试辅助脚本。其他机器可在一个终端手动启动同端口Vite，在另一个终端运行 `python -X utf8 tests/ant_browser_check.py`。

| 脚本 | 本轮真实结果及主要断言 |
|---|---|
| `ant_frontend_browser_check.py` | `Ant Design foundation browser checks: PASS`；草稿、冲突、多人选择、全部筛选行导出留档及Excel下载；4次合成写入，0页面异常、0意外接口 |
| `ant_business_browser_check.py` | `Ant Design business browser checks: PASS`；核心页/工程页1440、1280、768宽度，下钻编辑、人效比手填值、IT双页独立筛选/历史；2次业务写入、10次个人状态写入，0页面异常、0意外接口 |
| `ant_km_browser_check.py` | `Ant Design key metrics browser checks: PASS`；十四模块字段、台账增改删、附件取消/上传/下载/删除/恢复、处方步骤稳定绑定、模板预览生成恢复、FDA日期、稳定性导入曲线、预警定位；15次合成写入，0页面异常、0控制台错误、0意外接口 |
| `ant_report_ai_browser_check.py` | `Ant Design report and AI browser checks: PASS`；三宽度、实际Word/CSV下载与留档一致、报告月独立、无自动模型请求、流中断、安全渲染；3条审计，0页面异常、0控制台错误、0意外接口 |
| `ant_permissions_log_browser_check.py` | `Ant Design permissions and log browser checks: PASS`；无业务页面Admin、角色策略、成员冲突、最后Admin、日志检索与导出；3次合成写入，0页面异常、0意外接口；控制台2条409是主动注入的冲突场景 |
| `ant_auth_browser_check.py` | `Ant Design auth browser checks: PASS`；SDK参数、双回调只交换一次、503不重试、OAuth入口、拒绝页安全文本、自检及退出；0页面异常。控制台保留合成503和本机浏览器阻止Vite热更新WebSocket的记录，生产包没有该开发连接 |

截图、下载、请求记录和JSON结果在 `output/ant-design-frontend/`，按 foundation、business、km、report-ai、permissions-log、auth、two-sessions、container 分类保存。它们是本地证据，不提交业务样本。旧417条测试注册名及其新验收域见 `verification-matrix.md`，不是宣称417个独立新测试全量执行。

## 最终镜像

镜像标签：`pm-board-ant-design:verification-20261107`。

镜像ID：`sha256:c400b490cda3d216cb37fcdb21751448ba236d6c13783a98186dbdd25536df16`。

| 资源 | 大小 | 响应 |
|---|---|---|
| `/static/ui/assets/index-BgnLB6CG.js` | 1,629,680 bytes | 200；UTF-8可解码；immutable |
| `/static/ui/assets/index-DYju67Fy.css` | 5,149 bytes | 200；UTF-8可解码；immutable |
| 首页HTML | — | 200；no-store；真实生产包可渲染登录页 |
| 旧HTML/桥接脚本与构建清单 | — | 404 |
| 匿名权限管理/完整快照 | — | 401 |

## 保持的接口语义与限制

- 底单、权限、模板、附件与专项继续使用原写接口。通用关键指标台账的原POST/PATCH/DELETE没有版本参数，本次没有擅自增加新并发协议。
- 原整表导入会在事务内指纹校验前单独保存覆盖前快照。过期指纹409不写底单、行历史或原始导入文件，但可能新增去重后的snapshot档案；本次保留原事务及留档语义。“零写入”按零业务写入验证，不把快照留档误记成导入成功。
- 月报下载文件已用单独的Word/Excel实例只读打开，核验标题、报告月份、项目与财务截止月。Word导出PDF成功，但PDF受DLP保护，目视分页/版式没有验证；原生应用授权曾超时，没有绕过。
- 构建有大于500kB的分块警告：主JS gzip约532.03kB。本次没有为消除警告增加拆包配置或状态框架；真实生产包已完成本机加载检查，尚未做实际办公网络性能测量。
- 未验证真实钉钉桌面客户端、真实账号登录、线上业务数据和生产部署；没有真实模型调用、钉钉推送、业务库迁移、财务重装载、提交或推送。
- OpenSpec CLI提示用户级config.json无效后使用默认值；本项目严格校验通过，未修改用户全局配置。
