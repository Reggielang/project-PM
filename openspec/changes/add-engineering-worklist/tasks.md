# Tasks

以下为后续明确apply后的实施任务，本次提案全部保持未完成。服务端及桥接命令的工作目录为 `05-驾驶舱/board/`，OpenSpec命令在仓库根执行。

## 1. 字段与只读源表解析

- [x] 1.1 在 `data/datasets.py` 登记 `engineering_worklist`、稳定ID、10个业务字段及可写字段；新增 `tests/test_engineering_worklist.py` 验证只有项目内容必填、0–100及未填进度、TBD文本和不可修改ID，运行 `python -m pytest tests/test_engineering_worklist.py -q`。
- [x] 1.2 编写 `scripts/load_engineering_worklist.py` 的只读解析及默认预演，精确读取指定工作表第3–5行，保留空字段、姓名原文及原进度表头；以真实源文件测试3条记录、50/0/0比例及TBD，运行 `python -m scripts.load_engineering_worklist`，输出不得包含数据库写入。

## 2. 角色、页面与管理配置

- [x] 2.1 在 `auth/permissions.py`、`auth/page_access.py` 增加工程部角色、`engineering` 页面、专属底单映射和默认拒绝；以角色矩阵测试工程部/Admin有页面才可读，IT部/PMO/其他角色即使有全部项目及错误页面代码仍不可读，并回归 `tests/test_page_access.py`、`tests/test_permissions.py`。
- [x] 2.2 更新 `db/access.py`、权限管理meta及 `static/permissions.html` 的角色清单、中文标签、页面勾选禁用与保存回显；扩展 `tests/test_permission_management.py` 验证仅工程部/Admin可保存工程部授权、非Admin管理访问403、保存刷新一致且原IT共享项保持不变。
- [x] 2.3 接通权限自检、导航及 `api/routes_board.py` 的可见/可写底单和字段元数据，工程部的数据中心只显示获准工作清单；验证撤页、撤编辑、成员转出或撤销后旧会话下一请求立即失权，并保持只读清单和历史可用。
- [x] 2.4 编写 `scripts/activate_engineering_worklist.py`，默认预演、首次显式执行才备份并增补策略，不修改成员归属；用测试验证策略缺失、自定义策略保留、过期版本、并发启用、启用审计标记以及人工撤权后重复执行不重新授予。

## 3. 服务端数据、写入与所有出口

- [x] 3.1 在 `data/payload.py` 默认集合及实际裁剪中接入工程部专属底单，在 `api/deps.py` 限制工程部仅能维护本清单；测试无显式授权不返回内容/行键/版本/指纹，工程部写研发项目、问题、风险和IT底单均403，默认首屏不泄露工程部数据。
- [x] 3.2 扩展通用新增/编辑/删除接口及 `db/engine.py`：系统生成ID、必填校验、行版本、二次确认软删所需返回值、同事务全量前后历史；测试无版本422、旧版本409、批量任一失败全部回滚、软删不级联其他底单。
- [x] 3.3 为工程部新增、编辑、软删、初装及导入接通同一底单命名锁，混合IT/工程批次固定取锁顺序；隔离MySQL验证同行一成一409、不同行均成功、反序混合批次无死锁及故障后锁释放。
- [x] 3.4 新增 `/api/engineering-worklist/{row_key}/history` 只读分页接口，沿用IT历史返回结构；测试每页50条、完整前后内容、操作者与时间，未授权/撤权返回403且不能跨底单取历史。
- [x] 3.5 完成工程部标准合并导入：指纹、快照、合法ID、缺ID新增、重复/未知/软删ID拒绝、空值不覆盖及未提及行保留；持久化不能先删后插清表。测试旧指纹409、缺指纹422、快照失败无业务写入、导入保留墓碑及版本历史，标准回导50不得变5000。
- [x] 3.6 更新文件创建/列表/元数据/下载/格式转换和快照读取的专属授权，默认列表排除工程部，按最终grant加入；测试无权人员即使是文件创建者或知道文件ID也无法读取，授权工程部成员可访问，Admin撤页同样失权，IT文件规则不变。
- [x] 3.7 保留工程部具体操作日志动作、行身份、字段名与前后值，并沿用Admin/PMO日志资格、页面及操作人范围；扩展 `tests/test_state_routes.py`、`tests/test_system_log.py` 等覆盖日志明细，验证PMO能审计而不能读工程部底单/历史/文件，普通工程部成员不能访问系统日志。

## 4. 页面、表格表单与标准文件

- [x] 4.1 新增 `static/bridge-engineering.js`，在 `data/board_html.py` 和 `bridge-core.js` 注册脚本及初始化，新增“工程部”导航、标题及数据中心同底单入口；运行桥接测试核对两个入口数据源一致，原 `board.html` 不变，无工程部总览及IT字段。
- [x] 4.2 接入 `bridge-grid.js` 的字段控件与布局：隐藏重复源序号、项目内容/进度说明多行输入、文本完成时间、0–100进度和记录标识保护；浏览器验证长文本及换行完整，两个入口横向滚动、窄屏和控件可操作。
- [x] 4.3 实现工程部搜索、数字/中文排序、空值置后、分页及行数；保留全部跨页草稿、原ID和版本，离页取消与保存失败不丢输入；扩展 `tests/bridge.test.js` 验证排序翻页后仍写原行和保存全部草稿。
- [x] 4.4 接入新增表单、版本保存、软删确认及只读历史弹窗；浏览器验证仅项目必填、取消删除不发写请求、保存冲突保留草稿，新增和历史在工程页面/数据中心互相可见。
- [x] 4.5 接通 `bridge-import.js`、标准模板及导出入口，保持10个业务字段及ID、0–100进度、跨页搜索排序结果和北京时间文件名；桥接及实际文件往返验证不混入未保存草稿，不按序号猜测合并，也不自动复活软删行。

## 5. 一次性初装与隔离验收

- [x] 5.1 补齐初装实际写入路径，在工程部锁内检查含软删行的空表，记录/初始历史/来源审计同事务；新增 `tests/test_engineering_worklist_mysql.py` 覆盖首次3条、重复/并发不覆盖、人工编辑和软删保留、中途失败全部回滚。
- [x] 5.2 在明确隔离数据库（建议 `pm_engineering_test`）运行工程部MySQL及权限启用测试，验证并发、版本、导入快照、文件隔离和策略备份/回滚；运行 `python -m pytest tests/test_engineering_worklist_mysql.py -q` 并记录真实通过数。未配置隔离库须标未执行，不将skip计为通过，不连接生产库运行清理用例。
- [x] 5.3 新增并运行 `python -m tests.engineering_worklist_browser_check`，沿用IT浏览器验收的隔离服务与模拟会话方式，覆盖工程部/Admin/IT部/PMO/只读/撤权账号、两个入口、编辑/新增/软删/历史/导出及权限管理保存回显；保存截图和控制台结果，要求无pageerror，注明不代表生产或真实账号验收。

## 6. 回归与交付

- [x] 6.1 运行 `python -m pytest tests/test_engineering_worklist.py tests/test_it_projects.py tests/test_page_access.py tests/test_permission_management.py tests/test_state_routes.py -q` 及 `node tests/bridge.test.js`，必要时按新失败补充相关回归；记录实际命令、通过/失败/跳过数，确认IT共享授权、数据中心、日志及原有底单行为未退化。
- [x] 6.2 更新 `README.md` 的工程部角色/页面、3条源表初装、默认预演与显式执行、标准导入导出及备份核对说明；交付实施后的验证证据，并明确实际数据库启用、成员配置和部署状态，未经指令不执行生产初装、授予真实成员或部署。
- [x] 6.3 在仓库根运行 `openspec validate add-engineering-worklist --strict` 和 `git diff --check`；核对规格/设计/代码/测试一致且所有任务有真实证据后才勾选，不自动同步主规格、归档、提交、推送或部署。
