# 前端迁移验收矩阵

状态（2026-11-09）：本地界面与操作逐项验收已完成，124项新旧对照和11项组件状态覆盖1440/1280/768三种宽度。原注册项共417条，保留为历史索引；下表列出新测试与保留的服务端业务测试位置。旧DOM装配和全局对象拦截断言随该实现退役，不把它们当作新架构要求。本轮真实命令、结果、截图及限制见 [ui-preservation-review.md](ui-preservation-review.md)；implementation-notes.md 保留前轮历史结果。

## 页面与附属入口

| 授权键 | 页面 | 必须覆盖 | 结果 |
|---|---|---|---|
| overview | 项目总览 | KPI、详情、下钻、维护、图表 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| progress | 项目进度 | 目标、任务、节点、纠偏、甘特 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| cost | 成本分析 | 金额来源、使用率、筛选、导出 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| staff | 人员效率 | 双表、原效率、负责人筛选与定位 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| issues | 问题闭环 | 类别授权、多值责任人、反馈、软删 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| risk | 风险预警 | 派生风险、详情与范围 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| km | 关键指标 | 模块、模板、预警、附件、专项 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| it | IT项目 | 总览/工程、阶段、状态、历史、筛选 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| engineering | 工程部 | 工作清单、历史、独立授权 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| data | 数据中心 | 全部获准底单、草稿、新增、删除、导入导出 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| log | 系统日志 | 范围、检索、排序、分页、明细、导出 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |

| 附属入口 | 必须覆盖 | 结果 |
|---|---|---|
| permissions | 角色、成员、范围、页面、类别、版本、最后Admin | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| auth / whoami | 钉钉免登、OAuth、退出、拒绝、自检、无业务页Admin | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| report | 当前北京月份、跨年、历史、Word/CSV/留档同月、权限 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| directives | 追加与反馈、身份锁定、历史原署名 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| ai | 缓存只读、手动分析、服务端调用、流协议及不完整回答 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |
| km-specialty | 处方/工艺、FDA、稳定性、附件待提交/预览/下载/删除、模板批次 | 本地同数据视觉与操作对照通过；证据见本轮验收记录 |

## 原桥接断言逐项迁移索引

下表保留每条静态注册用例的名称及源行，关联新前端验收域。新测试中 `*.test.ts(x)` 相对 `05-驾驶舱/frontend/src/`，Python脚本相对 `05-驾驶舱/board/tests/`。对应关系按业务合同归组：同一新参数化/集成场景可能同时覆盖多条旧补丁断言。旧“patch=null撤销”等已被原系统后续“只保留当前值、放弃未保存草稿”的合同替代；不会重新引入已摘掉的撤销入口。

| 编号 | 原用例 | 原位置（board/tests） | 新验收域 | 新测试/结果 |
|---|---|---|---|---|
| BRG001 | IT工程：次月按记录月份推算，跨年不依赖当前日期 | bridge.test.js:245 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG002 | IT工程：非IT配置含it也不能注册入口 | bridge.test.js:277 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG003 | 预载把服务端角色写进 state，且不接受本地残留角色 | bridge.test.js:316 | permissions | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG004 | 预载把 row_key 索引的编辑换算成看板用的数组下标 | bridge.test.js:325 | grid | 旧内部机制退役；新行为：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG005 | 预载清除本地导入覆盖层，避免旧数据盖住服务端底单 | bridge.test.js:332 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG006 | 修改一行只提交这一行，不整表覆盖 | bridge.test.js:343 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG007 | 撤销修改提交 patch=null 而不是静默丢弃 | bridge.test.js:355 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG008 | issues 的下标编辑换算回 row_key | bridge.test.js:364 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG009 | 新增问题走新增行接口，而不是当成对某一行的编辑 | bridge.test.js:375 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG010 | 连续两次编辑不同的行，第二次不会重发第一次的内容 | bridge.test.js:387 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG011 | 导入的整表发到底单接口，且不落本地 | bridge.test.js:399 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG012 | 整表导入带上读到这张表时的指纹 | bridge.test.js:410 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG013 | 服务端没下发指纹时不硬编一个，让服务端按无条件覆盖处理 | bridge.test.js:421 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG014 | 导入成功后换上新指纹，连导两次不会自己撞自己 | bridge.test.js:428 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG015 | 日志只补发新增条目 | bridge.test.js:447 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG016 | 本次会话新写的日志，操作人改成登录人姓名 | bridge.test.js:455 | permissions | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG017 | 服务端下发的日志原样保留——别人的操作不能记到我头上 | bridge.test.js:467 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG018 | 接着写新日志时，前面别人的记录仍然不动 | bridge.test.js:480 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG019 | 拿不到姓名时不改日志原值，不写空 | bridge.test.js:492 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG020 | 日志表的「角色」列改标题为「操作人」，因为值已经是人名 | bridge.test.js:502 | permissions | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG021 | 其它表格的列标题不受影响 | bridge.test.js:514 | shell | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG022 | 删除本地键不会同步成服务端删除 | bridge.test.js:524 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG023 | 权限函数按宜搭权限位覆盖，而不是按角色名 | bridge.test.js:530 | permissions | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG024 | 可见范围显示为静态文本而不是下拉选择 | bridge.test.js:541 | permissions | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG025 | 科室未解析时明确提示，而不是显示为可见全部 | bridge.test.js:550 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG026 | 页头挂出退出登录入口 | bridge.test.js:573 | permissions | 替代：`ant_auth_browser_check.py`、`ant_container_check.py`、`test_api.py` |
| BRG027 | 点退出登录：POST /auth/logout 带上 cookie，然后回登录页 | bridge.test.js:585 | permissions | 替代：`ant_auth_browser_check.py`、`ant_container_check.py`、`test_api.py` |
| BRG028 | 退出接口失败也要放人走，不能卡在看板上 | bridge.test.js:604 | shell | 替代：`ant_auth_browser_check.py`、`ant_container_check.py`、`test_api.py` |
| BRG029 | 「恢复内置数据」按钮对所有人都摘掉，管理员也不例外 | bridge.test.js:622 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG030 | 页头标签写登录人姓名，角色交给旁边的徽章表达 | bridge.test.js:654 | permissions | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG031 | 拿不到姓名时退回「未授权」，而不是留一个空标签 | bridge.test.js:663 | shell | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG032 | 批示弹窗的批示人预填登录人姓名，而不是角色名，且锁成只读 | bridge.test.js:673 | permissions | 替代：`Directives.test.tsx`；`test_state_routes.py`（追加/反馈/历史署名） |
| BRG033 | 反馈弹窗的反馈人同样只读；看板留空时补上登录人 | bridge.test.js:685 | permissions | 替代：`Directives.test.tsx`；`test_state_routes.py`（追加/反馈/历史署名） |
| BRG034 | 回填历史反馈时保留原来的反馈人，不改写成当前登录人 | bridge.test.js:697 | permissions | 替代：`Directives.test.tsx`；`test_state_routes.py`（追加/反馈/历史署名） |
| BRG035 | 点「批示意见」按钮走的是改过的 dvModal，而不是 boot 时绑下的那份 | bridge.test.js:708 | shell | 替代：`Directives.test.tsx`；`test_state_routes.py`（追加/反馈/历史署名） |
| BRG036 | 没有下达批示权限的人打开批示弹窗（页面里没有批示人输入框）不报错 | bridge.test.js:721 | permissions | 替代：`Directives.test.tsx`；`test_state_routes.py`（追加/反馈/历史署名） |
| BRG037 | 没有批示权限时 dvModal 不存在也不会报错 | bridge.test.js:728 | permissions | 替代：`Directives.test.tsx`；`test_state_routes.py`（追加/反馈/历史署名） |
| BRG038 | 导出走留档接口，并保留浏览器本地下载 | bridge.test.js:746 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG039 | 导出命名：底单、模板、当前视图和日志用北京时间导出日，留档同名 | bridge.test.js:766 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG040 | 导出命名：北京时间跨日、跨年时按点击时刻计算 | bridge.test.js:781 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG041 | 没有导出权限时不下载也不留档 | bridge.test.js:792 | permissions | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG042 | 月报导出按「导出月度报告」权限判定，而不是导入导出权限 | bridge.test.js:801 | report | 替代：`monthlyReport.test.ts`、`MonthlyReport.test.tsx`；`ant_report_ai_browser_check.py`、`ant_report_office_check.py` |
| BRG043 | 导出自己的操作日志不需要额外权限，也不重复留档 | bridge.test.js:814 | permissions | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG044 | 日志详情记到字段级：哪个字段从什么改成了什么 | bridge.test.js:834 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG045 | 空值在日志里写「空」，不是 null/undefined | bridge.test.js:845 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG046 | 长文本只截显示，比对走原值 | bridge.test.js:851 | shell | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG047 | 顿号列表按整串比；字段名里的输入提示不进日志 | bridge.test.js:860 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG048 | 日志表分页：一页 20 条，页码越界钳回最后一页 | bridge.test.js:880 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG049 | 排序在全量上做，不是只排当前这一页 | bridge.test.js:895 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG050 | 导入的原始 CSV 随整表一起送去留档 | bridge.test.js:904 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG051 | 没有导入权限时 doImport 被拦下 | bridge.test.js:916 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG052 | AI 配置不再从本地读取，也不再随看板写回服务端 | bridge.test.js:965 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG053 | 页头的「AI设置」改造成对话抽屉入口，而不是留一个没用的按钮 | bridge.test.js:972 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG054 | 渲染只读缓存，绝不触发分析——切页面也算渲染 | bridge.test.js:985 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG055 | 这一页还没有结论时用规则引擎兜底，并指路「重新分析」 | bridge.test.js:997 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG056 | 有上次的结论就直接显示，连模型都不用碰 | bridge.test.js:1008 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG057 | 缓存里的结论按看板同一口径转义并保留换行 | bridge.test.js:1018 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG058 | 换截止月要重读缓存，不能把上个月的结论留在面板上 | bridge.test.js:1028 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG059 | prompt 带上本页规则引擎要点，模型才有颗粒度可讲 | bridge.test.js:1047 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG060 | 六个页签的 prompt 各不相同，不会共用一段口径摘要 | bridge.test.js:1061 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG061 | 拿不到本页要点时退回看板原来那版 prompt | bridge.test.js:1072 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG062 | 规则引擎生成器抛错时不带要点，也不影响分析 | bridge.test.js:1079 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG063 | 分析失败后补一次渲染，面板不会一直停在「分析中…」 | bridge.test.js:1087 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG064 | 模型不可用时用规则引擎结论兜底，并说明来源 | bridge.test.js:1097 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG065 | 拿到结论后面板渲染 AI 正文，之后怎么切都不再调模型 | bridge.test.js:1106 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG066 | 模型输出的 markdown 加粗被剥掉，看板不会显示 ** 号 | bridge.test.js:1119 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG067 | 模型不可用时给出明确提示，且不会每次渲染都重打 | bridge.test.js:1126 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG068 | 只有点「重新分析」才调模型，且要求服务端跳过缓存 | bridge.test.js:1138 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG069 | 失败后手动重试仍然可用 | bridge.test.js:1151 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG070 | 明细段把项目逐行给模型，要点里被截断的名单有地方可查 | bridge.test.js:1228 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG071 | 使用率旁边要给出算它的两个金额 | bridge.test.js:1240 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG072 | 明细段上限要够装下真实规模的项目明细 | bridge.test.js:1256 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG073 | 明细段装得满时按整行截断，并说明截到第几行 | bridge.test.js:1275 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG074 | 没有立项总预算的行，比率给横杠但金额照给 | bridge.test.js:1304 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG075 | 明细走看板的可见范围函数，不把越权项目塞进 prompt | bridge.test.js:1315 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG076 | 问题页与风险页的明细带责任人和原始描述 | bridge.test.js:1325 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG077 | 人员页明细给科室与人员，科室主任只看本科室 | bridge.test.js:1339 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG078 | 明细按行截断，prompt 总长不越过服务端 8000 上限 | bridge.test.js:1351 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG079 | 看板数据还没注入时不带明细段，prompt 照样发得出去 | bridge.test.js:1364 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG080 | 分析请求带上页签和截止月，缓存键才能跨数据变动复用 | bridge.test.js:1373 | ai | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG081 | 读缓存用的页签与截止月，和写缓存是同一把钥匙 | bridge.test.js:1384 | ai | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG082 | 刚算出来的结论也标上分析时间 | bridge.test.js:1394 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG083 | 提问把可见范围内的明细一起送给服务端，模型才答得出具体项目 | bridge.test.js:1457 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG084 | 对话上下文走可见范围函数，不把越权项目送出去 | bridge.test.js:1481 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG085 | 科室主任名单先保底，额度再紧也不能被挤掉 | bridge.test.js:1499 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG086 | 额度只够一两段时，被丢掉的是后面的明细，不是主任名单 | bridge.test.js:1517 | shell | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG087 | 人员名册留在竞争档，不跟着保底 | bridge.test.js:1532 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG088 | 保底的科室段只给科室与主任，不带人员名册 | bridge.test.js:1541 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG089 | 流式回答逐块渲染，markdown 拼成 DOM 而不是塞 innerHTML | bridge.test.js:1553 | ai | 旧内部机制退役；新行为：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG090 | 分块正好切在只有「- 」的那一瞬，页面不会转死 | bridge.test.js:1572 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG091 | 回答里的尖括号当文字渲染，不会变成标签 | bridge.test.js:1600 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG092 | 多轮对话把上一轮带上，但半截的回答不进历史 | bridge.test.js:1608 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG093 | 流中途报错时把已生成的部分留住，并说明没答完 | bridge.test.js:1633 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG094 | 请求直接失败时给出可读提示，而不是留空气泡 | bridge.test.js:1643 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG095 | 上一条还在生成时不并发打模型 | bridge.test.js:1650 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG096 | 弹窗开着的时候，读缓存回来不重绘——否则弹窗上的保存按钮会静默失效 | bridge.test.js:1675 | ai | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG097 | 弹窗一关就把欠的那次重绘补上 | bridge.test.js:1685 | shell | 旧内部机制退役；新行为：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG098 | 没有弹窗时照常重绘 | bridge.test.js:1697 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG099 | 编辑弹窗不再说「只保存在本机浏览器」——编辑早就落服务器了 | bridge.test.js:1709 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG100 | 「撤销本项目修改」按钮被摘掉，「保存」不受影响 | bridge.test.js:1721 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG101 | 年度目标弹窗的「撤销本条修改」也摘掉——表单系统里没有「退回我的全部修改」这个动作 | bridge.test.js:1737 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG102 | 按角色名写死的提示改成按权限位说话 | bridge.test.js:1749 | permissions | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG103 | 可见范围没解析出来时，不让人去点一个已经不存在的下拉 | bridge.test.js:1777 | permissions | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG104 | 可见范围正常时不装这个补丁，render 不被包一层 | bridge.test.js:1791 | permissions | 旧内部机制退役；新行为：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG105 | 要替换的原文必须在 board.html 里真实存在——换一版看板副本就会静默失效 | bridge.test.js:1800 | shell | 旧内部机制退役；新行为：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG106 | 导入面板的「只影响本机浏览器」同样改掉 | bridge.test.js:1827 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG107 | 问题描述整段展示，不再截成省略号 | bridge.test.js:1838 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG108 | 定宽规则选得中 board.html 里真 tbl() 吐出来的那个容器 | bridge.test.js:1861 | shell | 旧内部机制退役；新行为：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG109 | 台账定宽的下限够放得下问题描述 | bridge.test.js:1884 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG110 | 描述里的尖括号照旧转义，换行改造不能顺手开个注入口 | bridge.test.js:1904 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG111 | 成本底单从导入下拉里摘掉 | bridge.test.js:1921 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG112 | 数据中心那张清单和导出按钮里的成本底单也摘掉 | bridge.test.js:1930 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG113 | 科室按 一室→二室→三室→四室→药理室 排，未分配垫底 | bridge.test.js:2050 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG114 | 成本分析的科室是多选：勾一室和二室，三室的项目不进结果 | bridge.test.js:2059 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG115 | 老状态里存的单值科室照样过滤（字符串当一项） | bridge.test.js:2089 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG116 | 项目进度的科室和年度目标都是多选，KPI 小字写明等几项 | bridge.test.js:2107 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG117 | 人员效率保留阶段多选，并用人效比双表替换投入交叉表 | bridge.test.js:2131 | staff | 替代：`staff.test.ts`、`RowEditor.test.tsx`；`test_staff_efficiency_mysql.py`、`ant_business_browser_check.py` |
| BRG118 | 人员效率两图取人效比总表，定位明细且缺失值不画成零 | bridge.test.js:2161 | staff | 替代：`staff.test.ts`、`RowEditor.test.tsx`；`test_staff_efficiency_mysql.py`、`ant_business_browser_check.py` |
| BRG119 | 勾选项写进 S.f 并重画；面板在重画后还开着，点外面收起 | bridge.test.js:2191 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG120 | 问题闭环的类别 / 状态 / 责任部门都是多选，三个条件同时生效 | bridge.test.js:2221 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG121 | 问题状态的下拉选项照底单实际取值给，写死的两个值筛不出「持续跟进」 | bridge.test.js:2244 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG122 | 问题台账多出「纳入绩效考核」一列，没填的显示「未定」而不是「否」 | bridge.test.js:2279 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG123 | 按「纳入绩效考核」筛：空的不算「否」 | bridge.test.js:2293 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG124 | 这个筛选的选项写死是/否，不从数据里采 | bridge.test.js:2300 | grid | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG125 | 老状态里存的问题筛选单值照样生效（字符串当一项） | bridge.test.js:2306 | grid | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG126 | 提交编辑时带上这一行的版本号 | bridge.test.js:2342 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG127 | 自己刚存成功就把版本号加一，同一次会话里连改两下不会自己撞自己 | bridge.test.js:2355 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG128 | 撞上别人先改了（409）要提示并刷新，不能当成存好了 | bridge.test.js:2368 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG129 | 使用率按 totS / totB 现算，库里存着的旧值不再被读 | bridge.test.js:2415 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG130 | 改了立项总预算，使用率跟着变——不必等任何一次重算 | bridge.test.js:2421 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG131 | 没有立项总预算就是「无预算」，不沿用此前算出过的值 | bridge.test.js:2431 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG132 | 没有累计支出也算不出比率 | bridge.test.js:2445 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG133 | 现算跑在读它的人之前 | bridge.test.js:2451 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG134 | 成本页的超支判定按现算值走 | bridge.test.js:2462 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG135 | 提交编辑时把现算列剥掉——它已经不在服务端白名单里了 | bridge.test.js:2479 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG136 | 新增行也剥，别从新建那条路漏出去 | bridge.test.js:2492 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG137 | 月度底单里有这个项目，两格一起置灰 | bridge.test.js:2521 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG138 | 哪个月的行都算数——不再只看当前截止月 | bridge.test.js:2535 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG139 | 合并代码的项目按子代码判定 | bridge.test.js:2544 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG140 | 月度底单里一行都没有的项目照旧能手填 | bridge.test.js:2553 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG141 | 置灰用 readOnly 而不是 disabled——saveProject 还要读这一格的值 | bridge.test.js:2566 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG142 | 累计口径的老月度文件一律挡下，不管选的是哪张底单 | bridge.test.js:2618 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG143 | 项目主数据自己那列「项目累计支出」不会被误判成老月度文件 | bridge.test.js:2632 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG144 | 选对了类型就放行 | bridge.test.js:2641 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG145 | 只改几列的部分导入不能被误拦 | bridge.test.js:2650 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG146 | 类型对但缺列时要问一句——这正是「导入成功却不生效」的原因 | bridge.test.js:2658 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG147 | 导月度支出会盖掉哪几个月，先说清楚再导 | bridge.test.js:2670 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG148 | 导一个新月份不用问 | bridge.test.js:2687 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG149 | 还没读到文件内容时不拦，交给看板自己去读 | bridge.test.js:2696 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG150 | 加密的文件说清是加密，不要推给「选错底单类型」 | bridge.test.js:2714 | shell | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG151 | GBK 另存的文件说清是编码，不能报成加密 | bridge.test.js:2724 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG152 | 正常 CSV 不被这道新闸误伤 | bridge.test.js:2737 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG153 | 表头一列都对不上时跟着停，不进合并 | bridge.test.js:2749 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG154 | 合并那条路只推一次，推的是合并后的行数 | bridge.test.js:2830 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG155 | 库里原本一行都没有时，这次导入照样要推上去 | bridge.test.js:2839 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG156 | 界面上不能同时出现「已导入 N 行」和另一个对不上的行数 | bridge.test.js:2848 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG157 | 服务端那一行写中文底单名，不写 issues | bridge.test.js:2859 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG158 | 看板自己没导入成功时，不补推也不报合并 | bridge.test.js:2871 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG159 | 载入时把月份统一成 YYYY-MM，认不出的原样留着 | bridge.test.js:2889 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG160 | 年度目标 / 进度计划 / 风险的负责人跟着项目主数据走 | bridge.test.js:2935 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG161 | 查不到项目的行保持原样，不要清空成空白 | bridge.test.js:2946 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG162 | 节点负责人不跟项目走——那是另一个人 | bridge.test.js:2952 | grid | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG163 | 科室不跟项目走——目标可以跨科室，项目只记牵头科室 | bridge.test.js:2959 | grid | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG164 | 项目主数据自己没填负责人时，不要拿空值去覆盖 | bridge.test.js:2965 | grid | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG165 | 进度 100% 和「已完成」都归到「已闭环」，进行中 / 持续跟进 不动 | bridge.test.js:2973 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG166 | 导入落库前也归一一次，不然库里又写回 26-Aug | bridge.test.js:2991 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG167 | 描述里带逗号的行，整格被引号裹着，拆出来仍是一行一列不错位 | bridge.test.js:3003 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG168 | resetImport 仍替换成说明框——按钮摘了，但别的入口不能调到看板原版 | bridge.test.js:3023 | shell | 旧内部机制退役；新行为：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG169 | 它仍然是空操作，不碰任何数据 | bridge.test.js:3041 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG170 | 预载用服务端算出的最新月份，不沿用个人状态里存的旧月份 | bridge.test.js:3056 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG171 | 服务端算不出月份时，退回个人状态里的值 | bridge.test.js:3066 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG172 | 页头的「截止」整块摘掉 | bridge.test.js:3074 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG173 | 左下角写「财务数据截止」——月份取自月度累计支出底单，是财务口径 | bridge.test.js:3087 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG174 | 左下角不再写两个日期 | bridge.test.js:3098 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG175 | KPI 卡底下那行「截止」小字删掉，三页都删 | bridge.test.js:3109 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG176 | 甘特图上那句「截止」不动 | bridge.test.js:3127 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG177 | 完成日晚于财务截止月，仍然算完成 | bridge.test.js:3159 | shell | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG178 | 完成日正好是截止月最后一天，不能判成未完成 | bridge.test.js:3173 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG179 | 计划完成日正好是截止月最后一天，未完成就算滞后 | bridge.test.js:3182 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG180 | 编辑年度目标的提示写明「状态」不进表格 | bridge.test.js:3196 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG181 | 项目的新增与删除都在底单详情页里，数据中心不再单挂一节 | bridge.test.js:3299 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG182 | 没有「编辑/导出」权限，网格里不出现项目的新增与删除 | bridge.test.js:3310 | permissions | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG183 | 有编辑权但不是 Admin / PMO：能新增项目，不能删 | bridge.test.js:3318 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG184 | 项目底单逐行编辑复用已包装入口：有编辑权非管理用户能编辑不能删除 | bridge.test.js:3330 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG185 | 项目底单没有编辑权时不出现逐行编辑入口 | bridge.test.js:3349 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG186 | 新增项目：按服务端的 payload 形状提交，且值去掉首尾空格 | bridge.test.js:3402 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG187 | 新增项目：必填项没填就不发请求 | bridge.test.js:3421 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG188 | 新增项目：值域外的项目大类在前端就被挡下，不去撞服务端 | bridge.test.js:3433 | projects | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG189 | 科室主任新增时科室被锁死在本科室 | bridge.test.js:3445 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG190 | 看得见全部项目的人可以自己选科室 | bridge.test.js:3453 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG191 | 删除项目：先取影响面，代码在查询参数里且做了 URL 编码 | bridge.test.js:3461 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG192 | 删除项目：确认框把影响面摊开，没有具体数字的确认框等于没有确认框 | bridge.test.js:3471 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG193 | 删除项目：确认之后才发 DELETE，代码同样编码 | bridge.test.js:3489 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG194 | 删除项目：确认按钮按下就禁掉，手快点第二下不会发第二个 DELETE | bridge.test.js:3502 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG195 | 删除项目：名下没有关联数据时也说得明白 | bridge.test.js:3520 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG196 | AI 提示词的目标完成率按当前 goals 现算，不读 projects.cr | bridge.test.js:3530 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG197 | 看板还没定义 projStat 时退回行上的值，不把明细段整段弄丢 | bridge.test.js:3550 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG198 | 下钻汇总条的四个数和「达成情况」那一列一一对应，加起来等于总数 | bridge.test.js:3582 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG199 | 已完成里分得出按期和滞后完成——这俩本来就不是一回事 | bridge.test.js:3599 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG200 | 一条都没有时四个数全是 0，不要出现空白或 NaN | bridge.test.js:3609 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG201 | 同一件事全站一个名字：滞后完成 / 滞后，页面上不许出现「逾期」 | bridge.test.js:3631 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG202 | 「已过期未完成」是「滞后」的另一个名字，两个不能并存 | bridge.test.js:3643 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG203 | 有权限时，系统日志是独立页签，排在数据中心之后 | bridge.test.js:3697 | permissions | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG204 | 没权限时不挂页签 | bridge.test.js:3705 | permissions | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG205 | 上次停在日志页、这次权限没了，退回总览而不是卡在空白页 | bridge.test.js:3712 | permissions | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG206 | 日志表带上来源 IP 一列，新的排在前面 | bridge.test.js:3723 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG207 | 数据中心不再出现系统操作日志那一节 | bridge.test.js:3742 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG208 | 日志搜索：首屏查历史，日期和姓名组合查询并重置 | bridge.test.js:3757 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG209 | 日志搜索：无匹配仍有控件，反向日期不发送请求 | bridge.test.js:3782 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG210 | 日志搜索：翻页与排序使用已应用条件，结果保持服务端顺序 | bridge.test.js:3793 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG211 | 日志搜索：迟到成功和错误不能覆盖最后一次查询 | bridge.test.js:3815 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG212 | 日志搜索：失败可重试，离开页签后响应不覆盖当前页 | bridge.test.js:3830 | log | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG213 | 日志搜索：历史展示不写日志缓存，输入和单元格转义，导出保持原路径 | bridge.test.js:3847 | ai | 替代：`audit.test.ts`、`LogPage.test.tsx`；`test_action_log_search_mysql.py`、`ant_permissions_log_browser_check.py` |
| BRG214 | 工程部：两个入口同字段，隐藏源序号与ID，不套用IT字段及筛选 | bridge.test.js:3984 | it | 替代：`DatasetGrid.test.tsx`、`RowHistory.test.tsx`；`test_engineering_worklist_mysql.py`、`ant_business_browser_check.py` |
| BRG215 | 工程部：排序与跨页草稿保存保持原记录标识及版本 | bridge.test.js:4009 | engineering | 替代：`DatasetGrid.test.tsx`、`RowHistory.test.tsx`；`test_engineering_worklist_mysql.py`、`ant_business_browser_check.py` |
| BRG216 | IT工程：去掉可改列数，所有业务表头支持排序 | bridge.test.js:4069 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG217 | 网格导出命名：财务截止八月，问题底单导出使用十月日期 | bridge.test.js:4081 | grid | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG218 | IT工程模板命名：空白和全量模板包含导出日期 | bridge.test.js:4096 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG219 | IT工程排序：数字按数值、空值末尾、优先级和中文按含义排列 | bridge.test.js:4106 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG220 | IT工程排序：先排全部记录再分页，搜索保留排序 | bridge.test.js:4118 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG221 | IT工程排序后编辑：保留未保存内容，仍提交原记录标识和版本 | bridge.test.js:4131 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG222 | IT工程：工程与数据中心共用筛选控件，默认全部，其他底单不带IT条件 | bridge.test.js:4161 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG223 | IT工程筛选：基地精确匹配、进度区间和搜索取交集，未填不当零 | bridge.test.js:4178 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG224 | IT工程筛选：保存前无效或空进度只在全部，不匹配未完成或已完成 | bridge.test.js:4191 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG225 | IT工程筛选：先排序后分页，切换条件回第一页并显示匹配及原始行数 | bridge.test.js:4204 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG226 | IT工程筛选导出：包含跨页全部匹配记录及源序号，草稿值不混入 | bridge.test.js:4222 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG227 | IT工程隐藏源序号只影响表格，新增表单仍有原业务字段 | bridge.test.js:4247 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG228 | IT工程筛选：焦点中的文字先保留，隐藏行仍按原记录与版本保存 | bridge.test.js:4257 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG229 | IT工程筛选：隐藏行的校验错误仍阻止保存并能找回原输入 | bridge.test.js:4271 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG230 | IT工程筛选：进度草稿保存前不改变归属，保存后才按服务端结果重算 | bridge.test.js:4284 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG231 | IT工程筛选：保存冲突后隐藏草稿仍可找回，已保存行和版本未变 | bridge.test.js:4310 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG232 | IT工程筛选：重新打开或切换其他底单后恢复全部，不污染其他行集 | bridge.test.js:4330 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG233 | 行的身份钉在行对象上，排过序也认得出自己是库里的哪一行 | bridge.test.js:4344 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG234 | 改一格不会立刻写库，改动先攒着 | bridge.test.js:4354 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG235 | 点保存才提交，带的是这一行自己的 row_key 和版本号，不是它现在排第几 | bridge.test.js:4367 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG236 | 值填得不对当场标红，并且按不下保存 | bridge.test.js:4382 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG237 | 改回原值等于没改：撤下待保存，也不记一条「20 → 20」 | bridge.test.js:4394 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG238 | 保存成功后，用服务端重算过的那份数据把全站刷一遍 | bridge.test.js:4404 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG239 | 不在服务端白名单里的列渲染成只读，不给输入框 | bridge.test.js:4451 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG240 | 保存失败时改动要留着，不能连人刚填的一屏一起清掉 | bridge.test.js:4462 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG241 | 保存进行中，保存按钮按不动，不会发出第二份 | bridge.test.js:4482 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG242 | 可写的月份列给的是下拉，不是让人随手敲的文本框 | bridge.test.js:4501 | shell | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG243 | 月份是主键的那半边不给输入框 | bridge.test.js:4529 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG244 | 值长的列给 textarea，短的还是单行输入框 | bridge.test.js:4566 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG245 | 值长的格子挂上完整值的悬停提示 | bridge.test.js:4580 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG246 | textarea 里敲的回车：人名当分隔符，多选值直接去掉 | bridge.test.js:4588 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG247 | 前两列冻结：横着拉到最右边也知道这一行是谁的 | bridge.test.js:4601 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG248 | 搜索框在重绘区之外，表格单独包一层 | bridge.test.js:4615 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG249 | 搜索打中文：组合期间不动 DOM，选完词才筛选 | bridge.test.js:4626 | grid | 旧内部机制退役；新行为：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG250 | 搜索有防抖：一个字一个字敲不会每次都重排 148 行 | bridge.test.js:4649 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG251 | 未保存就想切页，先问一句 | bridge.test.js:4666 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG252 | 放弃修改会把攒着的改动全扔掉 | bridge.test.js:4681 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG253 | 改了几格点一次保存，一行一条 change，同一行的几格并成一个 patch | bridge.test.js:4695 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG254 | 数据中心不再有通用的「数据导入 / 数据导出」两节 | bridge.test.js:4717 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG255 | 页头按钮接过「月度工作报告」的图标、名字和说明 | bridge.test.js:4734 | report | 替代：`monthlyReport.test.ts`、`MonthlyReport.test.tsx`；`ant_report_ai_browser_check.py`、`ant_report_office_check.py` |
| BRG256 | 底单列表不再出现「下载模板」那一列 | bridge.test.js:4745 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG257 | 项目详情弹窗里三个区块都有新增入口，其它底单没有 | bridge.test.js:4813 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG258 | 没有项目代码就不给新增入口 | bridge.test.js:4823 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG259 | 只读角色看不到新增入口 | bridge.test.js:4830 | permissions | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG260 | 从弹窗新增：项目代码预填并锁死，改不了 | bridge.test.js:4837 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG261 | 从弹窗新增关键节点：序号默认给这个项目的 max+1 | bridge.test.js:4850 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG262 | 从弹窗新增：提交后回到项目详情，而不是把整页重画 | bridge.test.js:4860 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG263 | 从弹窗新增：新行当场并进内存，弹窗里立刻看得见 | bridge.test.js:4883 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG264 | 网格页的新增不受影响：没有预填、没有锁、建完还是重画网格 | bridge.test.js:4899 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG265 | 成本分析多出「优先度」列，且排在最前面 | bridge.test.js:4951 | finance | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG266 | 没有名次的项目排最后，不是排最前 | bridge.test.js:4959 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG267 | 名次为空就是一个「—」，不再有原文列兜底 | bridge.test.js:4970 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG268 | 按排序类别筛：只勾「在研」，待申报的项目不进结果 | bridge.test.js:4981 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG269 | 按申报市场筛：mkt 是顿号分隔的多选，要按子串匹配 | bridge.test.js:4988 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG270 | 两个筛选叠加是「且」，不是「或」 | bridge.test.js:4996 | grid | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG271 | 一个都不勾就是不筛，所有项目都在 | bridge.test.js:5006 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG272 | 清除筛选一次清掉五个键 | bridge.test.js:5012 | grid | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG273 | 滞后清单也带优先度列，值从它挂靠的项目上取 | bridge.test.js:5019 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG274 | 被角色锁掉的列，网格里要说清为什么变灰 | bridge.test.js:5047 | permissions | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG275 | 能改优先度的人看不到那句说明 | bridge.test.js:5065 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG276 | 有纠偏记录的项目，详情里多一块「偏离分析与纠偏措施」 | bridge.test.js:5105 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG277 | 没有纠偏记录的项目只留一行入口，不铺整块 | bridge.test.js:5114 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG278 | 只读角色：没记录时整块不出，有记录时不给编辑入口 | bridge.test.js:5124 | permissions | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG279 | 有纠偏记录时，区块标题上带「✎ 编辑」 | bridge.test.js:5132 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG280 | 源表里写 / 的段落不显示成一栏空措施 | bridge.test.js:5138 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG281 | 预计完成时间是文字写法时照样显示出来 | bridge.test.js:5145 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG282 | 滞后清单带上原因大类与措施进度，值从纠偏底单上取 | bridge.test.js:5153 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG283 | 问题闭环多出「提出年」「提出月」两个筛选，年份从底单里采 | bridge.test.js:5211 | grid | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG284 | 按年筛：只看 2026 年提出的 | bridge.test.js:5219 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG285 | 按月筛：年份不限，看历年的同一个月 | bridge.test.js:5225 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG286 | 年月同时勾就是「且」 | bridge.test.js:5232 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG287 | 提出月为空的条目，一旦设了年月条件就不该混进来 | bridge.test.js:5238 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG288 | 月份筛选跟别的条件叠加 | bridge.test.js:5247 | grid | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG289 | 问题闭环也能导入了，而且说的是「合并」不是「覆盖」 | bridge.test.js:5283 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG290 | 月度支出说明与实际主键合并行为一致 | bridge.test.js:5294 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG291 | 选 .xlsx 时送服务端转 CSV，再走原来那条导入管线 | bridge.test.js:5301 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG292 | 选 .csv 时不绕服务端，照旧本地读 | bridge.test.js:5337 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG293 | 甘特默认还是按计划完成日排 | bridge.test.js:5379 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG294 | 切到「按优先度」，第 1 名排最前，而不是被 80 项的上限截掉 | bridge.test.js:5385 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG295 | 按优先度排时，条上带出名次 | bridge.test.js:5395 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG296 | 没有名次的排最后，且同名次内仍按计划完成日分先后 | bridge.test.js:5402 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG297 | 画不下的项数说出来，而不是让人以为筛出来就这些 | bridge.test.js:5410 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG298 | 关键节点的新增入口就在那张表的标题上，不在甘特图上方 | bridge.test.js:5465 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG299 | 时间轴和节点表是分开的两块，各自带标题 | bridge.test.js:5476 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG300 | 一个节点都没有的项目，照样有标题和新增入口 | bridge.test.js:5484 | grid | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG301 | 年度目标和相关问题的入口也各自挨着自己的表 | bridge.test.js:5496 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG302 | 项目详情里能直接改纠偏措施，12 个字段都在 | bridge.test.js:5543 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG303 | 日期和文字两个「预计完成时间」分开填 | bridge.test.js:5554 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG304 | 保存后推成 /api/edits，带上行版本号 | bridge.test.js:5563 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG305 | 没有纠偏记录时不让走编辑那条路 | bridge.test.js:5588 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG306 | 项目进度多出「大类」「子类」两个筛选，选项和成本分析一致 | bridge.test.js:5630 | finance | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG307 | 按大类筛：只看原料药 | bridge.test.js:5638 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG308 | 按子类筛：子类没填的项目不混进来 | bridge.test.js:5643 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG309 | 大类子类取的是项目主数据，不是年度目标行上的旧快照 | bridge.test.js:5648 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG310 | 大类和子类跟别的筛选叠加，清除筛选一次清六个键 | bridge.test.js:5660 | grid | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG311 | 项目名跟着项目主数据走：一个项目不能在两个页面上叫两个名字 | bridge.test.js:5669 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG312 | 大类 / 子类跟着走：项目建好之后补的子类，派生表里不能还停在空值 | bridge.test.js:5680 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG313 | 主数据自己是空的就不覆盖：拿空值去盖派生表里已有的内容是净损失 | bridge.test.js:5693 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG314 | 风险表只跟负责人，不跟项目名 | bridge.test.js:5703 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG315 | 规则整个由服务端下发，前端没有第二份清单 | bridge.test.js:5714 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG316 | 成本明细默认按优先度升序，第 1 名在最前 | bridge.test.js:5726 | finance | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG317 | 滞后清单默认也按优先度升序 | bridge.test.js:5736 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG318 | 下钻列表也带优先度列，且高优先的排最前 | bridge.test.js:5775 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG319 | drill() 必须把 desc 转发给 tbl，否则升序一律变降序 | bridge.test.js:5789 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG320 | 项目明细带上优先度、排序类别、大类子类、申报市场 | bridge.test.js:5809 | grid | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG321 | 问题明细带上提出月与完成进度 | bridge.test.js:5824 | shell | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG322 | AI 明细能给出关键节点、纠偏措施、进度计划三张新表 | bridge.test.js:5836 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG323 | 对话抽屉把八张表都挂进上下文，且按问得最多的排在前面 | bridge.test.js:5852 | ai | 替代：`ai.test.ts`、`chat.test.ts`、`ChatDrawer.test.tsx`、`AnalysisPanel.test.tsx`、`SafeMarkdown.test.tsx`；`ant_report_ai_browser_check.py` |
| BRG324 | 可见范围函数取不到时给空，不回退到原始数组 | bridge.test.js:5863 | permissions | 替代：`navigation.test.ts`、`RoleEditor.test.tsx`、`MemberEditor.test.tsx`；`test_permission_management.py`、`ant_permissions_log_browser_check.py` |
| BRG325 | 科室主任问话时，别的科室的关键节点 / 纠偏不进上下文 | bridge.test.js:5875 | ai | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG326 | 年度目标那一格给的是达成汇总里登记过的目标名，不是一个空输入框 | bridge.test.js:5947 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG327 | 年度目标按大类收窄：制剂项目看不到原料药那几个目标 | bridge.test.js:5955 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG328 | 大类子类按所属项目收窄，填不出与项目不一致的组合 | bridge.test.js:5963 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG329 | KPI分组的选项也从达成汇总取，新登记一个分组不用改代码 | bridge.test.js:5974 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG330 | 新增表单只出服务端建行时收的列 | bridge.test.js:5983 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG331 | 达成汇总还没登记过的目标名，网格里照样留着不被清空 | bridge.test.js:5993 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG332 | 同一张底单里的列名两两不同 | bridge.test.js:6012 | shell | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG333 | 说明性文字那三列的列名不带「原文」字样 | bridge.test.js:6028 | shell | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG334 | 导入的列类型按「底单.字段」判定，不按字段名一刀切 | bridge.test.js:6090 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG335 | 没有服务端规则时退回老的按字段名两张表 | bridge.test.js:6100 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG336 | 同一份 CSV：问题闭环的「高」原样进库，项目主数据的「3」进库是数字 | bridge.test.js:6108 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG337 | 数值列里解析不出数字的格子会报出来，不静默留空 | bridge.test.js:6121 | shell | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG338 | 进度列写成 90% 照样解析成 90 | bridge.test.js:6130 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG339 | 底单列名与问题台账列名逐列一致 | bridge.test.js:6149 | shell | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG340 | 「纳入绩效考核」在台账与底单里都是最后一列 | bridge.test.js:6161 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG341 | 问题详情弹窗里有「纳入绩效考核」，没填的显示「未定」 | bridge.test.js:6170 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG342 | 列名改过之后，旧表头的文件仍然导得进去 | bridge.test.js:6197 | import | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG343 | 台账里每一列都有对应的列宽规则 | bridge.test.js:6212 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG344 | 年度目标达成汇总的新增表单里没有「计划数」 | bridge.test.js:6253 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG345 | 新增表单的提示不再把建行专用列一律叫「主键列」 | bridge.test.js:6264 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG346 | 建行一个字段都不收的底单不给新增入口 | bridge.test.js:6273 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG347 | 底单网格的表头不再挂 ✎ | bridge.test.js:6281 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG348 | 年度目标那一格是可输入的下拉：给选项，但不锁死 | bridge.test.js:6289 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG349 | KPI分组那一格也是可输入的：能打一个全新的分组 | bridge.test.js:6304 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG350 | 在年度目标里打一个全新的名字，照样提交得出去 | bridge.test.js:6317 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG351 | 责任人是勾选面板，不是单选下拉 | bridge.test.js:6385 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG352 | 选项是「名册 ∪ 底单里已经出现过的」，名册外的名字也选得回来 | bridge.test.js:6395 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG353 | 取消一个人，其余五个还在 | bridge.test.js:6407 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG354 | 同一个名字勾两次只存一次 | bridge.test.js:6417 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG355 | 责任部门同样是勾选面板 | bridge.test.js:6434 | shell | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG356 | 表头不跟着正文换行 | bridge.test.js:6444 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG357 | 提示行与分页条带归属标记，弹窗里排序才删得掉旧的 | bridge.test.js:6455 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG358 | 弹窗里排序先按标记清掉旧的分页与提示，再换表 | bridge.test.js:6477 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG359 | 人名按拼音排，不是按字符编码 | bridge.test.js:6492 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG360 | 排序拿不到规则时原样返回，不把列表弄丢 | bridge.test.js:6502 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG361 | 责任人多选面板的选项按拼音排 | bridge.test.js:6509 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG362 | 人名列表一律走 zhSort，弹窗里的也不例外 | bridge.test.js:6517 | shell | 替代：`BoardProvider.test.tsx`、`navigation.test.ts`；`test_ui_context.py`、`ant_frontend_browser_check.py`、`ant_business_browser_check.py` |
| BRG363 | 科室下拉不按拼音排，保持一室→二室→…的业务顺序 | bridge.test.js:6530 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG364 | 项目详情里的新增框有「返回项目详情」，点它不提交 | bridge.test.js:6543 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG365 | 四个入口的新增框都有返回按钮 | bridge.test.js:6558 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG366 | 数据中心网格里的新增框没有返回按钮 | bridge.test.js:6566 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG367 | 从项目详情点编辑，编辑框上挂「返回项目详情」，点它回到那个项目 | bridge.test.js:6592 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG368 | 纠偏措施那条路同样有 | bridge.test.js:6605 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG369 | 不是从项目详情点进去的，就不挂返回按钮 | bridge.test.js:6615 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG370 | 从项目详情回来之后再点别处的编辑，也不挂 | bridge.test.js:6623 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG371 | 月报：页头实际入口默认北京时间当月，不再跟随财务八月 | bridge.test.js:6679 | report | 替代：`monthlyReport.test.ts`、`MonthlyReport.test.tsx`；`ant_report_ai_browser_check.py`、`ant_report_office_check.py` |
| BRG372 | 月报：历史月份、跨年、空月份和再次打开 | bridge.test.js:6687 | report | 替代：`monthlyReport.test.ts`、`MonthlyReport.test.tsx`；`ant_report_ai_browser_check.py`、`ant_report_office_check.py` |
| BRG373 | 月报：北京时间跨月默认值，已打开的预览与导出不随时钟跳月 | bridge.test.js:6700 | report | 替代：`monthlyReport.test.ts`、`MonthlyReport.test.tsx`；`ant_report_ai_browser_check.py`、`ant_report_office_check.py` |
| BRG374 | 月报：预览、Word、CSV、归档与日志同月，不改财务口径 | bridge.test.js:6712 | report | 替代：`monthlyReport.test.ts`、`MonthlyReport.test.tsx`；`ant_report_ai_browser_check.py`、`ant_report_office_check.py` |
| BRG375 | 月报：报告月末到期，前一天与次月首日不被财务月影响 | bridge.test.js:6734 | report | 替代：`monthlyReport.test.ts`、`MonthlyReport.test.tsx`；`ant_report_ai_browser_check.py`、`ant_report_office_check.py` |
| BRG376 | 月报：导出沿用月报权限，不把编辑权限当导出权限 | bridge.test.js:6759 | report | 替代：`monthlyReport.test.ts`、`MonthlyReport.test.tsx`；`ant_report_ai_browser_check.py`、`ant_report_office_check.py` |
| BRG377 | 月报：按当前授权记录生成历史月份，补录后可以重新计算 | bridge.test.js:6766 | report | 替代：`monthlyReport.test.ts`、`MonthlyReport.test.tsx`；`ant_report_ai_browser_check.py`、`ant_report_office_check.py` |
| BRG378 | 责任人面板：展开关闭不制造改动，多人保存仍带正确主键和版本 | bridge.test.js:6781 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG379 | 责任人面板：放弃恢复原多人值，名册外人名仍能重选 | bridge.test.js:6800 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG380 | 责任人面板：点外部立即收起，保留选择，原按钮一次点击即可重新展开 | bridge.test.js:6811 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG381 | 网格多选面板：点内部可连续选择，责任部门也支持点外部收起 | bridge.test.js:6833 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG382 | IT总览：沿用it页面授权，子视图可恢复，旧状态仍进工程 | bridge.test.js:6846 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG383 | IT阶段与状态：历史值带标准含义，缺失状态显示正常但不制造草稿 | bridge.test.js:6856 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| BRG384 | 未失焦的网格输入离开时也先确认，取消后草稿保留 | bridge.test.js:6867 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG385 | 历史阶段含首尾空白：只聚焦不会改原文或产生草稿 | bridge.test.js:6876 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG386 | 基数为0也锁定弹窗支出，代码不可改，取消不发请求 | bridge.test.js:6911 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG387 | 底单项目弹窗按打开时的版本提交预算，成功更新当前底单 | bridge.test.js:6925 | finance | 替代：`projectViews.test.ts`、`RowEditor.test.tsx`；`test_annual_finance.py`及6项日常财务MySQL用例 |
| BRG388 | 月度导入明确基数截止月与下月，当月投入采用合并 | bridge.test.js:6968 | import | 替代：`imports.test.ts`、`ImportDataset.test.tsx`；`test_dataset_concurrency.py`、`test_it_projects_mysql.py` |
| BRG389 | 新增项目代码可以填写新值，不受已有代码选项限制 | bridge.test.js:6977 | projects | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| BRG390 | 项目负责人在网格使用勾选面板，增选一人保留原人并带主键版本 | bridge.test.js:7000 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG391 | 项目负责人编辑及新增表单均为多选，并保留名册外已选人 | bridge.test.js:7015 | grid | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| BRG392 | 人效比筛选后的明细保留原行键与读取版本 | bridge.test.js:7026 | staff | 替代：`staff.test.ts`、`RowEditor.test.tsx`；`test_staff_efficiency_mysql.py`、`ant_business_browser_check.py` |
| BRG393 | 人效比科室阶段定位不改变总表口径并支持清除 | bridge.test.js:7043 | staff | 替代：`staff.test.ts`、`RowEditor.test.tsx`；`test_staff_efficiency_mysql.py`、`ant_business_browser_check.py` |
| BRG394 | 人效比负责人筛选共用服务端汇总，保留原始行键版本并与定位叠加 | bridge.test.js:7059 | staff | 替代：`staff.test.ts`、`RowEditor.test.tsx`；`test_staff_efficiency_mysql.py`、`ant_business_browser_check.py` |
| ITO001 | 空进度不当0，平均只用有效样本 | it-overview.test.js:14 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO002 | 零进度逾期只归滞后，当天到期不逾期 | it-overview.test.js:19 | it | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| ITO003 | 月份和无效日期不被补造，空集不出现NaN | it-overview.test.js:24 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO004 | 22种历史阶段确定归并，原行不被更改 | it-overview.test.js:31 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO005 | 部门按滞后数/总数排序，组合名不拆分，合计可核对 | it-overview.test.js:45 | it | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| ITO006 | 辅助原因只用于滞后，双命中不重复，普通任务文字不编原因 | it-overview.test.js:52 | it | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| ITO007 | 严重风险的0/7/8天边界，暂停不冒充正常交付 | it-overview.test.js:61 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO008 | 无效数值不当零，多条风险只按项目计数 | it-overview.test.js:74 | it | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| ITO009 | 卡片/状态/部门图共享同一结果，原文转义 | it-overview.test.js:82 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO010 | 空数据卡片和状态可读，无NaN或Infinity | it-overview.test.js:90 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO011 | 全景直接显示每个项目原进度、状态和滞后天数，原因保留证据 | it-overview.test.js:96 | it | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| ITO012 | 正常主统计排除暂停终止，区域全部与三个集合可核对 | it-overview.test.js:121 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO013 | 同样逾期24天时暂停终止不进入滞后、原因和任何风险 | it-overview.test.js:162 | it | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| ITO014 | 正常为空时暂停终止仍完整显示，主卡片及风险保持空态 | it-overview.test.js:194 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO015 | 区域先精确匹配去空白后的基地，全部保留空值和其他基地 | it-overview.test.js:214 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO016 | 区域切换使指标图表、独立组、风险和所有原文同步收口 | it-overview.test.js:237 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO017 | 历史无状态按正常，恢复正常后按原完成日重新判定且不顺延 | it-overview.test.js:257 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO018 | 正常滞后优先，暂停终止仅按优先级与稳定标识排序 | it-overview.test.js:272 | it | 替代：`business.test.ts`、`projectViews.test.ts`、`RowEditor.test.tsx`、`BusinessTable.test.tsx`；`ant_business_browser_check.py` |
| ITO019 | 同名项目按稳定记录标识独立进入三组和完整明细 | it-overview.test.js:288 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO020 | 三组原生提示保留跨年月度完整原文，属性与明细不会执行HTML | it-overview.test.js:306 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO021 | 空或无效汇报月份不被当前日期替代，空白完成计划仍明确标注 | it-overview.test.js:328 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |
| ITO022 | 超界和非数值进度归缺失，正常集合日期缺失不造滞后天数 | it-overview.test.js:339 | it | 替代：`records.test.ts`、`fields.test.ts`、`DatasetGrid.test.tsx`；`ant_frontend_browser_check.py` |
| ITO023 | 明细中的存量异常项目状态也只作为文本显示 | it-overview.test.js:351 | it | 替代：`itOverview.test.ts`、`ItOverview.test.tsx`、`DatasetGrid.test.tsx`；`test_it_projects_mysql.py`、`ant_business_browser_check.py` |

## 服务端与浏览器边界

| 现有验证 | 迁移策略 |
|---|---|
| test_access_mysql.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_action_log_search.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_action_log_search_mysql.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_ai_routes.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_annual_finance.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_annual_finance_mysql.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_api.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_dataset_concurrency.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_engineering_worklist.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_engineering_worklist_mysql.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_finance_baseline.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_finance_payload.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_it_projects.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_it_projects_mysql.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_km_alerts.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_km_bell_browser.py | 旧装配退役；预警分组/搜索/定位/保存刷新改由 ant_km_browser_check.py 与 test_km_alerts.py 验证 |
| test_km_pending_attachment_browser.py | 旧装配退役；待附件取消/成功/失败续传改由 KmRowEditor.test.tsx 与 ant_km_browser_check.py 验证 |
| test_km_routes.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_km_schema.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_km_specialty_db.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_km_templates.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_km_weekly_update.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_load_board_data.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_load_deviation.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_load_priority.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_migrate_permissions.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_nodes_dataset.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_normalize_issues.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_page_access.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_permission_management.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_permissions.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_project_inactivity.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_project_owners.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_project_routes.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_project_team_edits.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_projects.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_push_log_schema.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_push_reminder.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_reminder_api.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_repair_project_team.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_restore_snapshot.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_role_migration.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_roster_api.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_roster_mysql.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_session.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_spend.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_spreadsheet.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_staff_efficiency.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_staff_efficiency_mysql.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_state_routes.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_sync_derived_from_projects.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_system_log.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| test_visibility.py | 保留业务契约；若含旧HTML断言，仅将取数位置改为新快照并保留权限/数据断言 |
| annual_finance_browser_check.py | 由 `ant_frontend_browser_check.py`、`business.test.ts`、`test_annual_finance_mysql.py`（仅日常写入六例） 承接；删除旧DOM探针 |
| engineering_worklist_browser_check.py | 由 `ant_business_browser_check.py`、`test_engineering_worklist_mysql.py` 承接；删除旧DOM探针 |
| grid_values_browser_check.py | 由 `ant_frontend_browser_check.py`、`fields.test.ts`、`DatasetGrid.test.tsx` 承接；删除旧DOM探针 |
| it_overview_hover_browser_check.py | 由 `ItOverview.test.tsx`、`itOverview.test.ts`、`ant_business_browser_check.py` 承接；删除旧DOM探针 |
| it_projects_browser_check.py | 由 `ant_business_browser_check.py`、`DatasetGrid.test.tsx`、`test_it_projects_mysql.py` 承接；删除旧DOM探针 |
| km_browser_check.py | 由 `ant_km_browser_check.py`、`test_km_routes.py`、`test_km_specialty_db.py` 承接；删除旧DOM探针 |
| log_search_browser_check.py | 由 `ant_permissions_log_browser_check.py`、`LogPage.test.tsx`、`test_action_log_search_mysql.py` 承接；删除旧DOM探针 |
| monthly_report_browser_check.py | 由 `ant_report_ai_browser_check.py`、`ant_report_office_check.py`、`monthlyReport.test.ts` 承接；删除旧DOM探针 |
| page_access_browser_check.py | 由 `navigation.test.ts`、`test_ui_context.py`、`test_permission_management.py` 承接；删除旧DOM探针 |
| permission_page_browser_check.py | 由 `ant_permissions_log_browser_check.py`、`test_ant_two_sessions.py` 承接；删除旧DOM探针 |
| project_owners_browser_check.py | 由 `fields.test.ts`、`ant_frontend_browser_check.py`、`test_project_owners.py` 承接；删除旧DOM探针 |
| staff_efficiency_browser_check.py | 由 `ant_business_browser_check.py`、`staff.test.ts`、`test_staff_efficiency_mysql.py` 承接；删除旧DOM探针 |
| test_km_bell_browser.py | 由 `ant_km_browser_check.py`、`test_km_alerts.py` 承接；删除旧DOM探针 |
| test_km_pending_attachment_browser.py | 由 `ant_km_browser_check.py`、`KmRowEditor.test.tsx`、`test_km_routes.py` 承接；删除旧DOM探针 |

本矩阵不执行真实钉钉、模型或财务初始化。417条静态用例仅作为迁移索引，不替代原测试的循环参数和运行结果。

## 补充事务与入口证据

`test_ant_two_sessions.py` 用两个独立浏览器上下文，经真实 FastAPI 接口进入临时 MySQL：验证一方保存/另一方409保留输入、整批回滚、旧指纹拒绝、项目级联软删及财务保留、角色并发、撤权与最后Admin保护。页面API被转发到真实TestClient，不用合成写入响应。

`ant_container_check.py` 验证 Linux 构建的完整 Python 镜像及真实生产包：入口模式、资源缓存、旧入口404、匿名401、OAuth跳转、浏览器渲染、无Node运行服务。认证SDK参数与一次性交换另由 `ant_auth_browser_check.py` 验证，不向真实钉钉发起登录。
