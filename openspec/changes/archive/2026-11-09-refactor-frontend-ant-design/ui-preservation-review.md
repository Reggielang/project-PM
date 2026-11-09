# 原界面与操作还原验收（2026-11-09）

## 验收范围与基线

保持此前界面和操作，只替换 React 框架和 Ant Design UI 组件。布局、图表、文字、列序、筛选、下钻、弹窗及维护步骤按原版复核，不增加业务页面或操作流程。

基线为 Git `6f40aed` 的 `board.html` 和当时全部 14 个脚本，包含其实际覆盖后的行为。测试从 Git 读取历史文件；应用没有恢复 V6 运行副本、旧路由或切换入口。`output/m3-http-change/` 与本次无关，未修改。

本地浏览器使用同一组合成数据、同一日期、相同字体和 1440 / 1280 / 768 三种窗口宽度。所有 API 均被测试拦截，查看、取消及确认后的请求分别记录。确认框从浏览器原生控件换为 Ant Design 时，记录原确认文字与新组件截图，不伪造原生确认框截图。

## 逐项清单

| 范围 | 核对内容 | 截图状态数 |
|---|---|---:|
| 主页面 | 总览、进度、成本、人员效率、问题、风险、IT总览、IT工程、工程部、数据中心、日志、关键指标 | 12 |
| 十四专项 | 每个专项的台账、编辑、新增；处方/工艺与FDA附属区一并核对 | 42 |
| 稳定性维护 | 限度、检测点、异常分析 | 3 |
| 数据中心 | 13张底单、13个新增、4个导入、6个删除、2个历史及2个历史展开 | 40 |
| 业务与附属窗口 | 5个业务编辑、2个人效比编辑、项目详情/编辑/纠偏/3种新增、权限/成员/保存、登录/拒绝/自检、批示/反馈、月报、AI、预警 | 24 |
| 详情与下钻 | 问题详情、个人详情、年度目标下钻 | 3 |

每项均保存新旧两侧的三宽度截图，长弹窗另保存滚动到底部的状态。共124项新旧对照，另有11项确认、反馈及有记录状态；`build_ant_visual_index.py` 已从成功报告生成本地索引。原生确认框保留文字记录，组件确认框保留截图。

## 本轮发现与修复

| 范围 | 原有差异 | 修复结果 |
|---|---|---|
| 导航、页头与主题 | 重构改变侧栏颜色、宽度、按钮位置及页面密度 | 恢复196px蓝色固定侧栏、原菜单顺序、页头按钮和财务截止信息 |
| 总览、进度、成本、人员、风险、IT | 图表被省略或替换，风险轴与图例改变 | 恢复柱图、环图、仪表图、甘特、时间轴、人效比横条、风险矩阵、IT堆叠条与原下钻；核对实际SVG坐标、颜色、系列与点击结果 |
| 窄屏总览 | 两张分类环图仍横排 | 恢复原上下排列，浏览器断言检查位置 |
| 成本表 | 列标题过长挤掉末列、年度使用率条形和机动标记缺失 | 恢复原标题、列宽、条形、空预算标记及原金额说明；未修改金额计算 |
| 项目详情 | 改成抽屉、增加页签；切换编辑时编辑窗口随父窗口消失 | 恢复居中弹窗、连续详情、时间轴、待补入口和原新增入口；编辑窗口独立显示，关闭后返回详情 |
| 业务编辑 | 字段、排列、按钮及原删除入口不完整 | 按原入口区分业务维护和底单新增；恢复问题/风险删除入口、只读字段、人员单列表单与返回详情按钮 |
| 人员效率表格 | 两张明细表被固定最小宽度挤出末列，科室表排序和原操作提示不完整 | 恢复在1280及1440下完整显示原列、科室逐列排序、单击/双击提示；移除额外的KPI副文案和负责人提示区多余间距 |
| 人员与科室表单 | 原“是否计入人效分母”字段漏显 | 恢复原位置和值；既有服务端不允许修改此派生字段，因此按只读展示，保存请求仍只带服务端准许的字段 |
| 表头排序 | 组件默认多出清除排序步骤，项目详情部分表头不能排序 | 恢复原首次降序、随后升降切换，以及详情内排序且不关闭弹窗；底单专用排序协议不变 |
| 数据表、导入、历史 | 多余标题、固定操作列、预览表和勾选步骤改变操作；历史被改为仅显示差异字段 | 恢复原工具栏及单次合并导入，必要时弹确认框；历史按原方式展开完整前后值 |
| 十四专项 | 表单提示挤成独立块；新增分页、模板/附件恢复按钮及预览表 | 恢复原内联提示、进度链、连续台账、模板确认及批次展示、附件上传预览下载删除；删除本次额外加入的界面入口，既有后端接口不变 |
| 预警 | 点击及作用范围切换可能反复关闭浮层 | 统一受控打开状态，恢复原作用范围/级别按钮；连续切换五轮通过 |
| 批示、月报、AI | 原表单顺序、月报段落/空项、示例提问动作改变 | 恢复批示与反馈窗口、月报连续八部分及空项“无”、AI示例直接发送并保留未发送草稿 |
| 权限、认证、日志 | 改变独立页面布局、成员编辑位置；日志空页丢失翻页栏，增加详情弹窗 | 恢复权限侧栏和页内成员编辑、原登录/拒绝/自检布局；日志完整内容在表内，恢复四个翻页按钮和原空列表展示 |
| 确认弹窗 | 全局表单样式误清除了确认框内边距；首张截图可能处于动画中 | 确认框恢复组件内边距，截图关闭动画并捕获最终状态 |

## 写入和权限验证方式

可能的失败包括：查看或取消产生写请求、双击重复保存、错误行键/版本、导入确认前提交、附件误绑定，以及权限冲突后丢失输入。浏览器使用合成处理器核对方法、路径、请求体和次数；组件测试核对取消零写入、重复点击一次提交和冲突保留输入。直接接口权限及事务仍由保留的后端测试覆盖，没有把菜单隐藏当作鉴权依据。

## 最终复测

下表命令从仓库根执行（后端pytest单独标注）。全量视觉后又复验最终受影响的详情、主页面及附属弹窗，保留完整运行与局部复测各自的结果，未把局部运行冒充全量运行。

| 检查 | 命令 | 真实输出 |
|---|---|---|
| 完整视觉 | `python -X utf8 05-驾驶舱/board/tests/ant_ui_preservation_browser_check.py` | `UI preservation browser checks: PASS`；121个对照状态；`page_errors: []`；`unexpected_requests: []` |
| 详情与下钻 | `python -X utf8 05-驾驶舱/board/tests/ant_detail_visual_browser_check.py` | `Detail dialog visual checks: PASS`；4个状态（项目详情与完整运行重合），合并后124个；无页面异常、无意外接口 |
| 最终主页面 | `python -X utf8 05-驾驶舱/board/tests/ant_ui_preservation_browser_check.py --section base` | `UI preservation browser checks: PASS`；12个页面；无业务写入 |
| 六组操作 | `python -X utf8 05-驾驶舱/board/tests/ant_browser_check.py` | `All six Ant Design browser suites: PASS`；单次完整运行通过 |
| 前端全量单测 | `npm.cmd --prefix 05-驾驶舱/frontend test -- --maxWorkers=1` | `Test Files 33 passed (33)`；`Tests 136 passed (136)`；`Duration 429.85s` |
| 最终修复定向单测 | `npm.cmd --prefix 05-驾驶舱/frontend test -- src/components/RowEditor.test.tsx src/components/BusinessTable.test.tsx src/domain/staff.test.ts --maxWorkers=1 --reporter=verbose` | `Test Files 3 passed (3)`；`Tests 12 passed (12)`；`Duration 116.06s` |
| 最终构建及类型检查 | `npm.cmd --prefix 05-驾驶舱/frontend run build` | `tsc --noEmit`；`1608 modules transformed`；`built in 19.53s`；退出码0 |
| 最终附属弹窗 | `python -X utf8 05-驾驶舱/board/tests/ant_ui_preservation_browser_check.py --section aux` | `UI preservation browser checks: PASS`；24个状态，页面异常和意外接口均为空；取消零业务写入、确认后一次正确行版本请求 |
| 确认框 | `python -X utf8 05-驾驶舱/board/tests/ant_ui_preservation_browser_check.py --section confirmations` | `UI preservation browser checks: PASS`；最终动画状态可见；`synthetic_writes: []` |
| 最终业务操作 | `python -X utf8 05-驾驶舱/board/tests/ant_business_browser_check.py` | `Ant Design business browser checks: PASS`；最后排序及表格修复后复测通过 |
| 索引生成 | `python -X utf8 05-驾驶舱/board/tests/build_ant_visual_index.py` | `Visual index: 124 paired states, 11 component states, 3 widths` |

最终受影响的主页面、附属弹窗、详情、业务操作及索引复测均已通过。前端全量136个用例在新增人效字段用例之前收集；最终人数规则用例、表格宽度与排序修复按影响范围复测，单独记录，不把多次输出合成一次137通过。

六组操作均无页面异常；权限组的2条409、认证组的503为主动注入的错误场景。认证组另保留本机浏览器阻止Vite热更新WebSocket的记录。构建仍提示单个分块超过500kB：主JS 1,650.68kB，gzip 539.27kB，未为消除警告增加本次无关配置。

已完成本轮后端回归：在 `05-驾驶舱/board` 执行
`python -X utf8 -m pytest tests -q -p no:cacheprovider --tb=short --basetemp=D:/projects/project-PM/output/ant-design-frontend/pytest-visual-authorized`，真实输出为 `1013 passed, 103 skipped, 2 warnings in 30.27s`。

103个跳过项要求显式配置隔离MySQL；本轮未提供 `PM_ACCESS_TEST_PORT`、`PM_FINANCE_TEST_PORT`、`PM_KM_TEST_DB`、`PM_PUSH_LOG_TEST_PORT`、`PM_ROSTER_TEST_PORT` 等变量。2条警告来自openpyxl读取未知扩展及条件格式。本轮未改后端代码；之前隔离库与双会话验证保留在实施记录中，不作为本轮重新运行的结果。

OpenSpec最终命令 `openspec validate refactor-frontend-ant-design --strict` 输出 `Change 'refactor-frontend-ant-design' is valid`；`git diff --check` 退出码0、无输出。OpenSpec仍提示用户级config.json无效并使用默认值，未修改全局配置。任务状态已核对为57/57。

## 交付物

[逐项截图索引](../../../../output/ant-design-frontend/visual-index.html) 可选择135项状态、三种宽度，并查看长弹窗底部。共838张有效图片，浏览器逐项检查405次宽度切换，真实输出 `Visual index browser check: PASS`，`page_errors: []`。复验命令：`python -X utf8 output/ant-design-frontend/index-smoke.py`。该脚本与索引是本地验收产物，未发布。

[文件清单](../../../../output/ant-design-frontend/visual-manifest.json)、[完整视觉结果](../../../../output/ant-design-frontend/preservation/result.json)、[最终顺序复测](../../../../output/ant-design-frontend/final-staff-checks.json)、[全量单测输出](../../../../output/ant-design-frontend/final-unit.log)、[最终定向单测输出](../../../../output/ant-design-frontend/final-targeted-unit.log)、[最终构建输出](../../../../output/ant-design-frontend/final-build.log) 保留各次真实记录。全量运行后的局部复测按同名截图更新，界面来源仍是同一Git基线。

## 验证边界

用户随后明确要求删除“各室项目工作量明细”的“阶段归类”展示列。这是本轮原界面对照的唯一后续指定例外；阶段筛选和统计仍使用原数据字段。相关页面已重新截取三种宽度截图，并用合成数据复核编辑操作。

本记录证明本地合成场景中的界面与操作复核，不宣称真实账号或生产验收。没有重新运行Linux镜像、真实钉钉登录、模型服务和真实业务库操作。Word/CSV下载、内容和留档通过浏览器及单测核对；Word打印分页仍不在本次网页视觉验收范围。历史Office打开检查与DLP限制见实施记录。没有提交、推送或部署。
