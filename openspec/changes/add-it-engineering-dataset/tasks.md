# IT工程实施任务

## 1. 底单字段与稳定身份

- [x] 1.1 在 `data/datasets.py`、`data/payload.py` 注册 `it_projects`、14个业务字段、汇报月份、不可变记录标识及编辑能力；新增 `tests/test_it_projects.py`，验证空序号、优先级枚举、0–100进度、文本完成时间、月份格式、字段白名单与新增必填项。
- [x] 1.2 在现有新增/编辑/软删接口接入 IT底单：日常新增由服务端生成id、拒绝编辑id、编辑和删除必须带版本、不触发研发级联；通过接口测试证明改名不换行键、缺版本被拒、旧版本409、软删保留历史。

## 2. 页面与服务端权限

- [x] 2.1 扩展 `auth/page_access.py` 与 `auth/permissions.py`，增加 `it` 页面，按原始“IT部”及“Admin”角色和页面策略计算IT底单权限；在 `tests/test_page_access.py`、`test_permissions.py` 验证其他全部项目角色及伪造页面授权均不获权，IT成员可查看全部IT项目，移除it后立即失权。
- [x] 2.2 在 `api/deps.py`、`routes_board.py`、`routes_state.py` 及相关payload调用点统一使用最终底单集合，阻断IT部、Admin以外角色读写，并扩展IT写入范围为获准issues与it_projects；通过测试逐项检查首屏、底单JSON、withPayload、行键/版本/指纹/覆盖层/字段元数据不泄露，IT对其他底单写入和整表导入仍403。
- [x] 2.3 在 `db/access.py` 及权限管理页面仅允许IT部、Admin角色保存it页面策略，保留现有版本控制与人员归属流程；在 `tests/test_permission_management.py` 验证错误策略不落库、IT成员加入/转出后下一请求权限变化，既有问题类别及跨项目问题测试仍通过。

## 3. 历史与文件出口

- [x] 3.1 在 `db/engine.py` 和 `api/routes_state.py` 增加固定IT底单的只读行历史查询，按50条分页，支持现存及软删行；在 `tests/test_it_projects.py`、`test_it_projects_mysql.py` 验证操作人/时间/前后值、其他角色403、不存在行404、翻页和内容转义所需的原始文本完整性。
- [x] 3.2 收口 `GET /api/files`、单文件下载、导出留档及快照权限：IT文件按IT底单授权判定，列表在limit前过滤，其他文件保留原所有者规则；测试PMO等无权角色猜文件ID仍不可下载，列表不暴露IT文件名，授权IT成员可读同底单留档。
- [x] 3.3 IT操作共享日志仅写中性摘要，业务值留在行历史；以带独特文本标记的项目/备注测试证明无权角色日志、月报、AI及各现有出站响应无该标记，IT行历史有完整标记，不将业务副本存进个人状态。

## 4. IT工程页面和底单维护入口

- [x] 4.1 新增 `static/bridge-it.js` 并在 `data/board_html.py` 注册脚本与静态白名单，在导航权限过滤前安装“IT工程”及数据中心底单入口；补桥接测试，验证IT部与Admin显示入口、其他角色无入口、直接切换无权页面不显示IT内容，原始 `static/board.html` 无改动。
- [x] 4.2 用现有网格元数据接入14个业务列、汇报月份、百分比及多行文本，支持新增、编辑、二次确认软删和只读历史弹窗；浏览器验证两入口共享数据、长备注与横向滚动、2026-12次月为2027-01、保存失败保留填写内容、自然月份变更不改数据。
- [x] 4.3 注册标准导入导出映射，记录标识随导出回导且不可日常编辑；IT分支复用主键合并、空值不覆盖、快照、指纹并执行同等字段校验；测试原样回导不重复、进度100不放大、换行无丢失、过期指纹拒绝、其他角色导入导出403，原始双表头源文件使用专项初装流程。

## 5. 源表初始化与角色策略启用

- [x] 5.1 新增 `scripts/load_it_projects.py`，Python读取源Excel A–N、第4–26行，完成日期系统转换、比例转百分比、2026-09月份和稳定id生成；解析测试对23条逐列核对，明确断言ELN空序号、G7=2026-08-30、G11=11月、K4=80、K7=100及备注换行，预演报告包含转换与缺序号信息。
- [x] 5.2 初装默认只预演，显式 `--apply` 才在dataset锁内检查含软删行的已有记录，并事务插入记录及初始历史；在隔离MySQL测试库验证23行/23初始历史、中途失败全回滚、两次并发不重复、编辑或软删后重跑不覆盖且其他底单不变。
- [x] 5.3 新增 `scripts/activate_it_engineering.py`，默认预演，分别核对已有IT部及Admin策略版本，在同一事务只增补it/data与编辑权限，写前留存策略原值并记录审计；测试两角色获权、其他角色/成员/问题类别/范围不变、缺策略明确失败、并发冲突不覆盖、重复执行无改动，不作为启动自动任务。

## 6. 验证与交付

- [x] 6.1 在 `05-驾驶舱/board` 运行 `python -m pytest tests/test_it_projects.py tests/test_it_projects_mysql.py tests/test_page_access.py tests/test_permissions.py tests/test_permission_management.py tests/test_state_routes.py tests/test_dataset_concurrency.py tests/test_visibility.py -q`，记录实际输出和任何跳过原因；涉及真实事务的用例必须在隔离测试库执行，不以mock通过替代MySQL证据。
- [x] 6.2 运行 `node tests/bridge.test.js` 及新增IT浏览器验收脚本，使用IT、Admin、PMO及普通成员测试身份验证入口/接口/文件/历史/多用户冲突；记录实际结果与截图，缺少真实账号则明确只验证了本地模拟，不标注业务验收完成。
- [x] 6.3 更新README的IT底单字段、月度维护、标准回导及两个预演/实际启用命令和关闭入口办法；执行源表预演并记录23条结果、角色策略预演增量。核对实际需加入人员由现有角色管理完成，真实环境写入/部署按用户授权另行执行，不将未执行项写成已完成。
- [x] 6.4 从仓库根运行 `openspec validate add-it-engineering-dataset --strict`、`git diff --check`，确认本次范围之外无变更；交付验证命令和真实输出，主规格同步及归档在后续明确操作中执行。
