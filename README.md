# 项目管理驾驶舱（新版）

React 19 + TypeScript + Ant Design 6 前端，FastAPI 与 MySQL 后端，钉钉登录，单容器同源部署。旧 V6 页面和外挂桥接实现已退役。
权限迁移、切换和回退步骤见 [驾驶舱权限迁移与回退](05-驾驶舱/权限迁移与回退.md)。
前端重构方案及验收记录见 [Ant Design 重构](openspec/changes/refactor-frontend-ant-design/design.md)；早期 V6 方案保留在 `openspec/references/design/` 作为历史资料。

本文件在仓库根目录；下表及正文里的 `board/...` 一律相对 `05-驾驶舱/`。

## 行为契约看 spec，本文件看怎么用

系统「必须做到什么」以 [`openspec/specs/`](openspec/specs/) 下的 16 份 spec 为准，
它们是可校验的 Requirement / Scenario，改行为要先改 spec。
本文件保留 spec 不承载的部分：**为什么这么做**、实测数据、字段与接口清单、以及运维操作。
两边冲突时以 spec 为准。当前 17 份 spec。

| spec | 对应本文章节 |
|---|---|
| [`auth/dingtalk-sso`](openspec/specs/auth/dingtalk-sso/spec.md) | 钉钉身份与企业 userId |
| [`auth/permissions`](openspec/specs/auth/permissions/spec.md) | MySQL 授权与钉钉身份 |
| [`auth/field-level-access`](openspec/specs/auth/field-level-access/spec.md) | 支出两列置灰 |
| [`board/visibility`](openspec/specs/board/visibility/spec.md) | 不挂项目号的那几张表也要收口；展示的数字一律现算 |
| [`board/payload`](openspec/specs/board/payload/spec.md) | 截止月跟着导入的数据走 |
| [`board/ant-design-frontend`](openspec/changes/refactor-frontend-ant-design/specs/board/ant-design-frontend/spec.md) | 新前端、显式持久化与草稿约束；旧 bridge 规范由本次变更退役 |
| [`board/grid`](openspec/specs/board/grid/spec.md) | 删除一行 |
| [`datasets/registry`](openspec/specs/datasets/registry/spec.md) | 数据库表 |
| [`datasets/row-edit`](openspec/specs/datasets/row-edit/spec.md) | 一条记录只有一个当前值；并发：行版本号 |
| [`datasets/import`](openspec/specs/datasets/import/spec.md) | 导入怎么落库 |
| [`datasets/rollback`](openspec/specs/datasets/rollback/spec.md) | 装载底单；误导入之后怎么回退 |
| [`projects/lifecycle`](openspec/specs/projects/lifecycle/spec.md) | 新增与删除项目 |
| [`projects/derived-fields`](openspec/specs/projects/derived-fields/spec.md) | 月度支出：每月导当月投入，服务端加和 |
| [`projects/priority`](openspec/specs/projects/priority/spec.md) | 见 `openspec/references/history/版本迭代.md` 的 2026-09-22 批次 |
| [`km-ledger`](openspec/specs/km-ledger/spec.md) | 关键指标台账（V8） |
| [`notify/issue-reminder`](openspec/specs/notify/issue-reminder/spec.md) | 每周一钉钉推送问题闭环待办；默认预演，见「问题闭环周提醒」一节 |
| [`ai/insight`](openspec/specs/ai/insight/spec.md) | AI：两条互不干扰的路 |

## 目录

| 路径 | 说明 |
|---|---|
| `board/config.py` | 环境变量装载 |
| `board/auth/permissions.py` | 按企业 userId 读取 MySQL 授权 → 角色、范围与页面 |
| `board/auth/session.py` | HMAC 签名的会话 Cookie（只存身份，不存权限结论） |
| `board/auth/dingtalk_sso.py` | authCode → 企业 userId（含 unionId 映射） |
| `board/auth/identity.py` | 登录人 → 看板 role / dept / person |
| `board/yida/client.py` | 旧宜搭权限快照导出时使用的 OpenAPI 客户端 |
| `board/ai/client.py` | 私有化大模型调用（**仅服务端**，前端拿不到模型地址）：`chat()` 一问一答、`stream_chat()` 流式 |
| `board/dingtalk/directory.py` | 钉钉部门路径 → 「化学研究X室」 |
| `board/dingtalk/roster.py` | 全公司通讯录 → 「姓名 → userid」索引（周提醒推送用；同名多人整组作废）。部门归属保存在 MySQL 结构化表 `board_roster_members` |
| `board/dingtalk/robot.py` | 钉钉工作通知客户端（机器人周推送用），transport 可注入方便打桩 |
| `board/data/datasets.py` | 13 张底单的定义、row_key 规则、字段值域，**按角色锁列**的 `ROLE_LOCKED_FIELDS`，以及**只在建行时可写**的 `CREATE_ONLY_FIELDS` |
| `board/data/spend.py` | 月度投入 → 项目支出的服务端加和（纯计算，不碰库，方便单测） |
| `board/data/projects.py` | 新增 / 删除项目的纯逻辑：字段清洗、关联代码展开（拆分项目子代码的认领规则）；另有 `DERIVED_FROM_PROJECT`（派生列跟随规则）与 `SOURCE_CODE_ALIASES`（上游表代码 → 库内代码） |
| `board/data/visibility.py` | **服务端可见范围过滤**（数据隔离的唯一防线）：按项目裁剪 + `restrict_org_wide()` 收口无项目号的表 + `derive_totals()` 现算汇总 |
| `frontend/src/` | 页面、共用表格、业务纯函数、权限和鉴权界面 |
| `board/data/ui_entry.py` | 同一应用的首页、登录、拒绝、自检和管理入口 |
| `board/data/ui_assets.py` | 受控构建资源服务，拒绝穿越与源码/清单下载 |
| `board/data/payload.py` | 组装首屏三件套：数据 + 行主键 + 行版本号，按可见范围过滤后交给前端 |
| `board/data/km.py` | 14 张关键指标台账的字段定义（与普通底单分开注册，见「关键指标台账」一节） |
| `board/data/alerts.py` | 关键指标的到期预警（页头铃铛） |
| `board/errors.py` | 统一的业务异常类型 |
| `board/db/engine.py` | MySQL 连接、建表与行读写 |
| `board/db/km_schema.py` | 从 `data/km.py` 的字段定义**生成**台账表结构，启动时建表并补列 |
| `board/data/spreadsheet.py` | 留档的 CSV → xlsx 转换；以及导入用的 xlsx → CSV（`xlsx_to_csv`） |
| `board/scripts/load_board_data.py` | 一次性把看板内置数据装载进 MySQL |
| `board/scripts/restore_snapshot.py` | 从覆盖前快照回滚一张底单 |
| `board/scripts/sync_cost_from_projects.py` | 成本底单下架前的金额对齐脚本，留档备查，**不该再跑** |
| `board/scripts/migrate_monthly_to_amounts.py` | 月度底单「累计 → 当月投入」口径切换的一次性迁移 |
| `board/scripts/merge_edits_into_rows.py` | 把历史编辑覆盖层一次性合并进底单行 |
| `board/scripts/normalize_issues.py` | 问题闭环的月份归一（Excel 另存 CSV 会把 `2026-08` 写成 `26-Aug`） |
| `board/scripts/repair_issue_prio.py` | 从导入留档里回填问题闭环的优先级（2026-09-24 那次导入按字段名判类型，把 26 行的高/中/低解析成了空，一次性） |
| `board/scripts/normalize_enums.py` | 枚举列的存量值清洗 |
| `board/scripts/migrate_from_8765.py` | 旧端口那一版的数据迁移（一次性） |
| `board/scripts/e2e_edit.py` | 编辑保存回写的端到端脚本 |
| `board/scripts/sync_derived_from_projects.py` | 派生列（owner/name/big/sub）对齐项目主数据。**不加参数就是体检**，列出所有漂移；加 `--commit` 才写 |
| `board/scripts/load_priority.py` | 导入《化学药物研究所研发优先顺序表》→ 项目优先度两列（名次、排序类别）。名次认不出数字的汇总上报，不落库 |
| `board/scripts/load_deviation.py` | 导入《年度计划偏离分析及纠编措施落实进度表》→ 纠偏措施底单 |
| `board/scripts/migrate_node_keys.py` | 关键节点主键迁移：行序号 → `项目代码\|节点序号`（一次性） |
| `board/scripts/migrate_drop_priority_cols.py` | 摘掉项目主数据的优先度三列 `prioRaw` / `prioCN` / `prioCNRaw`（一次性） |
| `board/scripts/migrate_goal_key.py` | 年度目标：`--backfill` 用源表目标值回填目标名并对齐子类，`--rekey` 删该列并把主键换成 `项目代码\|年度目标`，同事务改写覆盖层与留痕（一次性） |
| `board/scripts/migrate_achieve_key.py` | 年度目标类型主键迁移：行序号 → `年度目标\|项目大类`（一次性） |
| `board/scripts/push_issue_reminder.py` | 问题闭环周提醒的钉钉推送：**默认预演**，`--commit` 真发，`--redirect` 发给自己测试。用法见「问题闭环周提醒」一节 |
| `board/api/` | FastAPI 路由与页面 |

## MySQL 授权与钉钉身份

运行时授权由 `board_access_grants` 的人员角色归属与 `board_role_policies` 的角色统一策略共同决定。按钉钉企业 userId 查一人一条成员记录；同角色人员使用相同项目范围、操作权限和十页集合。会话只保存身份，每次受保护请求重查角色策略；无授权返回 403，授权库故障返回 503。只有 Admin 可以进入 `/admin/permissions`，按角色查看成员和权限、加入或转移成员；保存与撤权带版本号、事务审计和最后有效 Admin 保护。花名册只用于搜索和展示，不持有授权，也不随刷新删除离册授权。

钉钉免登仍先换取用户级身份，再把 unionId 映射为企业 userId；授权匹配只使用企业 userId，不使用 unionId/openId 作为兜底。看板匹配姓名单独存于授权表，迁移时保留原宜搭 EmployeeField 展示名，避免本人项目过滤变化。科室查询改用 `DINGTALK_SSO_APP_KEY` / `DINGTALK_SSO_APP_SECRET`，不借用宜搭应用凭据。

旧宜搭「FZ-权限配置表维护」仅供首次迁移的历史只读导出。角色化迁移把原 4 名仅获准“问题闭环”的项目负责人成员归入“IT部”；IT部初始策略为本人项目、可编辑/导出、仅可进入问题闭环，问题类别仅 `IT` 与 `AI相关`。IT部的问题闭环跨全部项目按类别授权，其他底单仍按本人项目过滤；问题页仅额外提供全项目代码清单，不提供其他项目详情。角色管理页可按角色配置问题类别；迁移命令、验收门槛与回退见 [驾驶舱权限迁移与回退](05-驾驶舱/权限迁移与回退.md)。

十三个页面 key 为 `overview`、`progress`、`budget`、`cost`、`staff`、`capacity`、`issues`、`risk`、`km`、`it`、`engineering`、`data`、`log`。系统日志仅限 Admin。角色与菜单见[权限调整记录](05-驾驶舱/权限迁移与回退.md)。首屏、`/api/datasets`、关键指标、AI、导入文件与通用写入接口继续叠加原有项目范围和操作权限。

## 新前端如何读取和保存

同一个 React 应用承接 `/`、`/admin/permissions` 与 `/whoami`。服务端只向入口注入页面模式、公开登录参数或自检身份；业务数据通过 `GET /api/bootstrap`、`GET /api/ui-context` 按当前授权读取。台账、专项和附件按需读取。页面不依赖 localStorage 拦截、旧全局对象或内置业务样本。

| 模块 | 行为 |
|---|---|
| `app/BoardProvider` | 身份、完整快照、撤权清理与个人状态串行保存 |
| `components/DatasetGrid` | 稳定行键/读取版本、跨页草稿、白名单编辑、显式保存和冲突保留 |
| `features/` | 十一个授权页面及权限管理、认证、月报、AI、共享批示 |
| `domain/` | 统计、预算、人效比、IT阶段、标准导入合并和月报组装 |
| `api/` | 同源请求、文件留档及流式协议，不自动重放业务写入 |

业务接口、范围和字段权限继续由服务端执行。个人状态保留原 `page` 和 `f` 键；IT总览/工程共用 `it` 授权，工程部使用独立 `engineering` 授权。后台刷新完整快照不会重置已打开表单的读取版本与输入。金额继续取既有财务来源，月报月份独立于财务截止月。

### 写入的三道校验

每个写接口都独立校验**权限位**（这一条一直有），从第 13 期起再加两道：

| 校验 | 拦什么 | 失败码 |
|---|---|---|
| 可见范围 | 这一行在不在你看得见的集合里 | 403 |
| 字段白名单 | `EDITABLE_FIELDS`（`data/datasets.py`）——只收该底单的表单真会写的字段 | 422 |
| 引用完整性 | 问题 / 风险的 `code` 指向的项目在不在你可见范围内 | 403 |

可见集合直接复用 `build_board_payload()`，和页面下发的是同一份，**「看得见」与「改得了」
永远是同一个判定**，不会各算各的。算不出来时（数据库抖动）一律 503 拒绝，不放行。

主键与引用的区别、新建项目为什么单开接口、批示为什么只许变长，见
[`datasets/registry`](openspec/specs/datasets/registry/spec.md)、[`projects/lifecycle`](openspec/specs/projects/lifecycle/spec.md)、[`datasets/row-edit`](openspec/specs/datasets/row-edit/spec.md)。

### 一条记录只有一个当前值

编辑直接改 `board_dataset_rows` 的 `payload`。数据库、`GET /api/datasets`、页面、
导出的 CSV 看到的是同一个值，没有第二个来源。

| 位置 | 现在 |
|---|---|
| `board_dataset_rows.payload` | **当前值**，编辑直接落这里 |
| `board_row_history` | 每次改动的整行前后值 + 操作人（列名仍叫 `patch_before/after`） |
| `board_row_edits` | **历史遗留**，不再写。读取时仍会合并（兜底），每次编辑顺手清掉该行那条 |
| 页面下发的 `edits` | 恒为空——合并已在服务端做完，再发一份会被前端叠第二次 |

**自愈**：写入时把该行的残留覆盖层一并吸收进 payload 再删掉，所以老数据随编辑自然排空。
`scripts/merge_edits_into_rows.py` 可以一次性排干（默认预检，`--apply` 才写，写前存快照）。

并发靠行版本号：`board_dataset_rows.version` 每次写入 +1，页面下发 `rowVersions`，
提交时带上读到的版本，对不上就 409。判定规则见
[`datasets/row-edit`](openspec/specs/datasets/row-edit/spec.md)，
当时为什么加见 [版本迭代](openspec/references/history/版本迭代.md)。

### 新增与删除项目

入口在**底单详情页的网格**里（原先单挂在数据中心页的「项目主数据管理」一节，已并入网格），
权限位是**编辑/导出**，没有这个权限位连这一节都不渲染。

服务端另外要求**新项目必须落在自己的可见范围内**，判定直接复用 `project_predicate()`：
科室主任只能建本科室的，弹窗里科室那一格干脆锁死。

| 接口 | 做什么 |
|---|---|
| `POST /api/projects` | 只收 6 个字段（代码 / 名称 / 大类 / 科室 / 负责人 / 阶段），其余到项目总览双击补 |
| `GET /api/projects/impact?code=` | 删除预演，只读 |
| `DELETE /api/projects?code=` | 级联软删，**另要求角色是 Admin** |

删除的级联范围（为什么财务底单不跟着删、子代码认领的边界，见
[`projects/lifecycle`](openspec/specs/projects/lifecycle/spec.md)）：

| 存储 | 处理 |
|---|---|
| `board_dataset_rows` 的 `projects` | 软删，只认 `row_key == code` 精确匹配 |
| 同表的 `tasks` / `goals` / `nodes` / `issues` / `risks` | 按 `payload.code` 归属，软删 |
| `board_km_*` 14 张台账 | 按 `project_code` 归属，软删 |
| 同表的 `cost` / `monthly` | **不动**（见下） |
| `board_row_edits` | 删掉这些行的覆盖层 |
| `board_row_history` | 不动，且每删一行补一条 `patch_before` 快照 |

### 不挂项目号的那几张表也要收口

`filter_datasets()` 按可见项目裁剪，靠的是行上的 `code`。`depts` / `people` / `achieve` / `meta`
上没有 `code`，裁不到，原样下发就等于把全所名册、各科室编制、全所预算盘子发给只该看本科室的人。
`restrict_org_wide()` 补这一刀（`scope == all` 时什么都不做）：

| 表 | 科室主任拿到什么 |
|---|---|
| `depts` | 只有本科室那一行。`deptList()` 靠它渲染筛选下拉，所以三个页面的「科室」下拉也跟着只剩本科室 |
| `people` | 本科室的人 ∪ **可见项目团队里的外室成员**。后者的名字本来就在 `projects[].team` 里，不给他们的名册行只会让人员页的科室/岗位列空着 |
| `achieve` | `planN` 按可见目标重算。看板的 `achieveNow()` 只从这张表取 `planN` 与标签，其余现算 |
| `meta` | 金额按可见项目重算：`yearBudget`/`namedBudget` = Σ`yrB`，`spendAll`/`spendProj` = Σ`yrS`；`otherBudget`（机动）与 `nonProj`（非项目归集）是所级池子，落不到科室头上，记 0；`directors` 只留本科室 |

### 展示的数字一律现算，不读快照

页面通过 `GET /api/ui-context` 读取当前登录人可见的数据和编辑元数据。业务数据全部来自数据库，前端构建包不包含内置种子；旧 localStorage 编辑和导入覆盖层不再读取或提交。个人页签、筛选、日志与批示继续使用已有服务端接口。

底单只是导入导出的桥梁，**库里的行才是唯一真源**。凡是能从行算出来的汇总，
`derive_totals()`（`data/visibility.py`）在每次组装 payload 时现算一遍，覆盖 `meta` 里存着的
那一份；它对所有人都跑，`restrict_org_wide()` 随后再按可见范围收一次口。

| `meta` 字段 | 来源 | 谁算 |
|---|---|---|
| `namedBudget` | Σ `projects.yrB` | `derive_totals()` 每次现算 |
| `otherBudget` | `yearBudget` − `namedBudget` | 同上 |
| `spendProj` / `nonProj` / `spendAll` / `asOf` | 月度投入加和 | `refresh_project_spend()` 在导入、项目增删后写回 |
| `achieve[].planN` | 当前 `goals` 里 `inKpi=是` 的行数 | `recount_achieve()` 每次现算 |
| `yearBudget` | **财务给的全所盘子，任何底单里都没有来源** | 只能沿用库里存的值 |

表格列宽由使用者自己拖表头右边框调整，存在 `board_user_state.state` 的 `colw` 里。
键按**列集合**算而不是按表的渲染序号——全站 17 处 `tbl()` 里有 5 类表的 id 每次渲染重新生成
（`drill_7` 下次就是 `drill_19`），按 id 记的话这几张的调整永远留不住。
没被调整过的表不占位，表数上限 20 张（LRU）。底单详情网格与报表表格共用同一套。
| `directors` / `msName` / `subtypes` / `issueCats` / `generated` | 参照与枚举，不是指标 | 人工维护 |

行上也有几列是「装载时算好存下来」的，逐个查过：

| 行字段 | 谁读 | 结论 |
|---|---|---|
| `projects.totR` 立项预算使用率 | **无人读（死列）** | 2026-09-23 改为一律现算（`totS / totB`），由桥接层预载时就地改写。库里那一列不再写入也不再读取，也不在可写白名单里 |
| `projects.teamN` 团队人数 | 科室钻取表 | `saveProject()` 保存时重算；整表导入不重算，靠导入的文件自带 |
| `projects.cr` 完成度 | **只有 AI 提示词** | 存量快照，**实测 12/76 对不上**（CA214 存 100 / 现算 0）。已改成调 `projStat()` 现算 |
| `projects.score` / `nodeN` / `yrBelong` | 无人读 | 死列，页面走 `projScore()` / 现算，留着不影响 |
| `achieve` 的 `rate` `onRate` `finN` `dataN` `unfinN` `lateN` `onN` | 无人读 | `achieveNow()` 只从这张表取 `planN` 与标签，其余七列全部现算 |

`yearBudget` 是唯一一个没有维护入口的数——一年只变一次，目前直接改库。
项目侧不需要入口：`yrB` 在项目总览双击就能编辑，改完 `namedBudget` 下次打开页面自动跟着变。

### 年度目标达成情况

执行状态与是否逾期分别判断，业务表格、项目详情、总览/进度统计、甘特图和月报使用同一口径：

| 条件（从上往下判断） | 达成情况 |
|---|---|
| 年度目标状态为“已取消” | 已取消；保留原记录和完成日期，退出滞后、完成率和绩效统计 |
| 已填实际完成日期 | 是否按期为“逾期”显示“滞后完成”，其余显示“按期” |
| 未完成，目标自身或同项目任一未完成任务为“进行中”，且计划日期早于判断日期 | 进行中 · 已逾期 |
| 未完成，有上述进行中依据，但计划尚未到期或没有计划日期 | 进行中 |
| 未完成、没有进行中依据，且计划日期早于判断日期 | 滞后 |
| 其余未完成目标 | 进行中 |

任务按非空项目代码精确关联，对同项目全部未完成年度目标有效，不要求里程碑一致。关键节点和已填完成日期的任务不作为进行中依据。目标或任务保存成功、快照刷新后，标签与统计同步更新；派生达成情况不回写底单。

总览“滞后”包含所有未取消、已到期未完成的目标，即使仍在进行；项目进度“滞后清单”另外保留“滞后完成”。已取消仍在项目详情、里程碑下钻和原始底单中展示；下钻单列已取消数量，进行中与已逾期是可重叠维度。

计划数、完成数、按期数和项目完成度分母均排除已取消；项目绩效按剩余有效目标的完成度计算。原有目标全部取消时，项目档案保留，该项目退出绩效得分及满分汇总。恢复有效状态后重新按当前记录计入。

年度目标选择“已完成”或“滞后完成”时，必须填写有效实际完成日期。弹窗、网格和服务端写入口均校验；已有日期时可只改完成状态，清空完成日期时须同时改为非完成状态。后台批量编辑有任一违规则整批不保存。旧异常记录不自动补日期或批量修改。

看板按北京时间当前日期判断：计划完成日期早于今天才逾期，今天及未来不逾期，与财务截止月无关。最晚计划日为空时取最早计划日，无计划日不推定逾期。未完成目标滞后天数为今天减计划日；已完成目标仍为实际完成日减计划日。“进行中 · 已逾期”与“滞后”是互斥标签，都计入逾期集合且每项目标只计一次。月报仍以所选报告月月末判断，月末当天算到期。月报“历史遗留未完成”保留有效的进行中逾期事项；已取消退出报告计划、完成、历史未完成工作分组及统计。预览、Word 和 CSV 的分类一致，原始底单导出继续保留取消记录。

## 关键指标台账（V8）

14 张按项目组织的专项台账，库里 191 行。入口是页头左侧的「关键指标」页签，
铃铛是到期预警（`GET /api/alerts`）。

| 台账 | `dataset` | 字段数 | 台账 | `dataset` | 字段数 |
|---|---|---:|---|---|---:|
| 参比制剂 | `km_ref` | 11 | 稳定性研究 | `km_stability` | 8 |
| 项目瓶颈 | `km_bottleneck` | 7 | 申报资料撰写与审核 | `km_dossier` | 7 |
| 生产设备评估与建设 | `km_equipment` | 11 | 关键注册路径 | `km_pathway` | 5 |
| 关键物料 | `km_material` | 29 | 器械验证 | `km_device` | 8 |
| 方法开发 / 验证 / 转移 | `km_method` | 6 | FDA 迎检 | `km_fda` | 8 |
| 处方 / 工艺开发 | `km_formula` | 6 | 非临床研究 | `km_nonclinical` | 9 |
| 生产预试与验证 | `km_pv` | 12 | 临床与 BE | `km_clinical` | 25 |

表结构由 `db/km_schema.py` 从 `data/km.py` 的字段定义**生成**，启动时 `ensure_km_schema()`
建表并补列——加一个字段只改 `data/km.py`，不用手写 DDL。

| 接口 | 权限 | 说明 |
|---|---|---|
| `GET /api/km/meta` | 登录 | 14 张台账的字段定义 |
| `GET /api/km/{dataset}` | 登录 | 按项目拉一张台账 |
| `POST /api/km/{dataset}` | 编辑/导出 | 新增或改一行 |
| `DELETE /api/km/{dataset}/{row_key}` | 编辑/导出 | 删一行 |
| `GET /api/alerts` | 登录 | 到期预警（铃铛） |

前端是 `static/km.js`，不改看板 HTML：往 `NAV` 里塞页签 + 包一层 `window.render` 接管它的渲染。
> 删项目时这 14 张台账跟着级联软删，见 `engine.delete_project_cascade`。

## AI：两条互不干扰的路

| 入口 | 是什么 | 接口 | 缓存 |
|---|---|---|---|
| 六个页签的「AI 分析结论」面板 | 系统替你把本页数据看一遍 | `GET /api/ai/analysis` 读、`POST /api/ai/analyze` 算 | 有，按页签 + 截止月 + 可见范围 |
| 页头右上角的「🤖 AI 助手」抽屉 | 你自己就全部可见数据提问 | `POST /api/ai/chat`（SSE 流式） | 无，同一个问题不会问第二遍 |

两者共用同一份可见数据，都只读、都不写业务数据、仍需有当前页面授权和有效项目范围。

## AI 分析（面板）

六个页签各有一个「AI 分析结论」面板。**渲染面板本身从不调模型**——面板只读上次的结论，
没结论就先用本页规则引擎的结论兜底，并提示点「重新分析」。唯一会调模型的是那颗
「重新分析」按钮。模型调用一律走服务端（`POST /api/ai/analyze`），前端只拿结论文本。
判定规则见 [`ai/insight`](openspec/specs/ai/insight/spec.md)。

配置在后端，改 `.env` 后重启容器生效（前端没有设置入口）：

| 变量 | 说明 |
|---|---|
| `BOARD_AI_URL` | 如 `http://172.16.31.200:8112`，末尾带不带 `/v1` 都行 |
| `BOARD_AI_MODEL` | 必须用 `/v1/models` 返回的 id，如 `deepseek-v4.1-flash` |
| `BOARD_AI_KEY` | 需要时填，服务端会带 `Authorization: Bearer` |
| `BOARD_AI_TIMEOUT_SECONDS` | 默认 120 |

### 结论缓存：进页面只读缓存，只有「重新分析」才调模型

结论缓存在 `board_shared_state`（键前缀 `ai-`），键由**页签 + 截止月 + 服务端认定的可见范围**
算出，**不含数据本身**：

```
ai- + sha256(模型名 + 页签 + 截止月 + scope + 科室 + 本人)[:32]
```

读写分成两个接口，职责不重叠：

| 接口 | 做什么 | 谁调 |
|---|---|---|
| `GET /api/ai/analysis?page=&asOf=` | **只读**上次的结论，任何情况下都不调模型；没有就返回 `{content: null}` | 面板渲染（`features/ai/AnalysisPanel`） |
| `POST /api/ai/analyze` | 拼 prompt、调模型、写缓存；`refresh=false` 时先看缓存 | 只有「重新分析」按钮，恒带 `refresh=true` |

### prompt 怎么拼（`frontend/src/domain/ai.ts`）

看板原来那版 prompt 只塞了 `aiFacts()` —— 七行口径摘要（截止月、可见项目数、年度目标、成本、
问题数、风险数），六个页签发出去的是同一段文字，模型拿不到本页的明细，只能写「建议加强管理」
这类放不下的空话。

现在按「**本页规则引擎刚算出来的要点**」喂数据：

```
你是制药企业研发项目管理专家。……

【本期口径】
【口径】截止月 2026-06；角色 Admin；可见项目 75 个。
【年度目标】计划 71，完成 23，按期 18。分类：获得批件 2/9；……
【绩效】得分 18.2 / 满分 90.0。
……

【「成本分析」页要点】
纳入统计 75 个项目，其中 44 个有立项预算可算使用率。
· 【超支】6 个项目立项预算使用率超 100%：SU083-A(1120.1%)、FD242-A(244.0%)……
· 【年度】年度预算使用率 44.5%，时间进度 50.0%……
· 【数据】31 个项目无立项总预算，其使用率无法计算……

【输出要求】
1. 第一句先给整体判断……随后用 4–6 条管理动作展开。
2. 每条单独一行，以【标签】开头……如【超支】【督办】【预警】【治本】【数据】。
3. 每条必须点名具体的项目号 / 科室 / 责任人……
……
```

要点段不是我另写的取数逻辑：面板本来就带一个 `gen()` 参数（看板传的是规则引擎结论的
生成函数），桥接层在 `aiBox()` 里顺手把它跑一遍留下结果，去掉标签转成纯文本当数据段，
同时留作兜底展示。所以**模型看到的数字和用户在面板上看到的数字是同一份**，
筛选条件一变两边一起变，也不存在两处取数逻辑对不上的问题。数据段限 8000 字符（服务端上限），超了按行截断并注明。

几条输出约束是踩出来的，不是凑数：

| 约束 | 为什么 |
|---|---|
| 一句话判断 + 4–6 条【标签】条目 | 对齐示例 HTML 里的粒度：先给结论，再给分条动作，而不是一段散文 |
| 每条点名项目号 / 科室 / 责任人，写清谁在什么时候做什么 | 不提这一条，模型只写「建议加强管理」 |
| 责任方写岗位或科室，**不要写成「登录人」或 Admin 这类系统角色** | 口径段里有「角色 Admin」，不加这句模型会写出「请 Admin 督办」 |
| 数字用原文，不要自己重算，不要编造数据里没有的项目或人名 | 重算过的数字和面板对不上，看的人会先怀疑数据 |
| 不要复述数据，不要 markdown / 表格 | 面板按纯文本渲染，`**` `#` 会原样显示 |

### 明细段：让模型点得出名字

prompt 里在要点段之后再接一段 `【明细】`，一行一条原始记录：

| 段 | 明细内容 | 实测行数 |
|---|---|---|
| 项目主数据 | 项目号\|名称\|科室\|负责人\|阶段\|**优先度**\|**排序类别**\|**大类**\|**子类**\|**申报市场**\|目标完成率%\|**立项总预算**\|**项目累计支出**\|立项预算使用率%\|年度预算使用率% | 76 行 |
| 年度目标 | 项目号\|名称\|**优先度**\|科室\|负责人\|年度目标\|计划完成日\|实际完成日\|是否按期\|状态\|计入考核 | 96 行 |
| **年度目标类型** | 年度目标\|项目大类\|KPI分组\|计划数（现算） | 7 行 |
| 问题闭环 | 项目\|类别\|优先级\|责任人\|责任部门\|状态\|**提出月**\|目标闭环\|**进度**\|问题描述（截 45 字）\|**纳入绩效考核** | 76 行 |
| **纠偏措施** | 项目号\|延迟时间\|原因大类\|优化责任部门\|措施责任人\|预计完成\|落实进度%\|落实情况 | 21 行 |
| **进度计划** | 项目号\|里程碑\|工作内容\|责任人\|原计划完成\|最新计划完成\|完成时间\|是否按期\|状态\|推迟原因 | 134 行 |
| **关键节点** | 项目号\|序号\|关键节点\|计划开始\|计划完成\|状态\|节点预算\|节点累计支出 | 265 行 |
| 风险预警 | 项目号\|风险类型\|等级\|概率%\|影响\|责任人\|科室\|处置状态\|说明（截 30 字） | 31 行 |
| 人员效率 | 科室表（科室\|人数\|主任）+ 人员表（姓名\|科室\|岗位\|计入人效分母） | 约 154 行 |

六个分析面板各取其中一段；对话抽屉按上表顺序尽量都带（额度不够时后面的段整段跳过，
所以顺序就是优先级）。加粗的列是 2026-09-22 补进去的。

明细按剩余额度给：服务端 `MAX_PROMPT_CHARS = 8000`，超了返回 **422 而不是截断**，整个面板
直接失败。所以先算已有段落 + 输出要求占多少，剩下的才给明细，按整行截断并注明
「（明细共 66 行，此处到第 62 行为止）」。实测六页 prompt 2,508–6,279 字。

对应地，输出要求里加了两条：数量一律以要点段的「N 个」为准、不要按名单长度改写；
需要完整名单去明细段查，明细是**用来点名的，不是用来抄的**。

## AI 助手（对话抽屉）

页头右上角原来那颗「AI设置」按钮——模型地址改到后端之后它已经没用了——被改造成对话入口。
它的 `onclick` 是 `boot()` 按**函数值**绑的，所以桥接层直接改 `button.onclick`，
只换 `window.aiSettings` 改不到它。

```
POST /api/ai/chat
body: { question, context, history[], page, asOf }
resp: text/event-stream，事件 delta / error / done
```

### 分工：规则在服务端，数据在前端

| 谁提供 | 内容 | 为什么在这边 |
|---|---|---|
| 服务端 | system 提示词（不许编造、不许写回、口径优先于明细……）、登录人姓名 / 角色 / 科室 | 前端送什么都盖不掉；身份取自会话，改请求参数冒充不了别人 |
| 前端 | `context`：口径摘要 + 五段竖线明细 | `D` 是**套过编辑覆盖层和月度累计**的那份，跟用户屏幕上的数字是同一份 |

上下文一律走 `detailLines()` —— 它读的是 `visProjects()` / `visGoals()` / `visIssues()` / `visRisks()`
这些可见范围函数。在服务端另算一遍聚合就是两套口径，模型说的数会和面板对不上；
这正是成本底单双份金额踩过的那个坑。实测上下文约 2 万字，五段：

```
【口径】（汇总数字以这一段为准）
【项目主数据（含预算使用率）】 【年度目标】 【问题闭环】 【风险预警】 【科室编制与人员名册】
```

### 调用台账：每次真调模型记一行

`board_ai_call_log` 记下每一次真打模型的调用。分析面板读缓存的那次**不记**——这张表按
「一次模型调用一行」看用量，把缓存命中算进去用量就虚高了。

| 列 | 说明 |
|---|---|
| `kind` | `analyze`（面板）/ `chat`（对话） |
| `user_id` / `actor_name` | 由服务端按会话写入，前端伪造不了 |
| `model` / `duration_ms` | 当时用的模型、这次调用的耗时 |
| `finished` | 1 = 已收尾（成功、失败都算）；0 = 只落了行、没答完（客户端关页面 / 进程重启） |
| `ok` / `error_type` | 成败与稳定错误码（`unreachable` / `http_500` / `empty_content` / `stream_broken` / `disconnected`），记的不是中文提示 |
| `prompt_tokens` / `completion_tokens` | 模型返回的真实 usage；拿不到就留 NULL，不拿字符数估算冒充 |
| `system_prompt` / `user_prompt` | 这次送给模型的两条消息，都存全文。面板分析没有 system 消息，那一列是 NULL |
| `answer` | 全文。断流时是已经吐出去的那半截 |
| `context_chars` | 对话那条看板上下文的字符数（正文在 `system_prompt` 里） |

写台账失败只记一条 warning，不影响这次调用——模型答得出来才是主路径。

## 数据库表

库和账号取自 `.env` 的 `PM_MYSQL_*`。看板用下面 9 张公共 `board_*` 表，外加 14 张
`board_km_*` 关键指标台账表（一个专项一张，列由 `db/km_schema.py` 从 `data/km.py` 的字段
定义生成）。全部由 `db/engine.py` 的 `ensure_schema()` 幂等创建（`CREATE TABLE IF NOT EXISTS`
＋需要时显式补列；台账表走 `ensure_km_schema()` 的自动补列，后加的列不必手写 DDL），
所以部署账号得有建表权限。库里其余 `pipeline_*` / `v1_*` / `f7_*` 等表属于旧系统，看板不读不写。

| 表 | 存什么 | 谁在写 |
|---|---|---|
| `board_dataset_rows` | 13 张底单的**基线行**，全表一张，用 `dataset` 区分 | 只有首次装载和整表导入 |
| `board_row_edits` | 历史行编辑覆盖层，日常编辑不再写入 | 行内编辑（增量） |
| `board_row_history` | 每次编辑的改动前后值，只增不改 | 编辑时自动留痕 |
| `board_user_state` | 每人的页签 / 月份 / 筛选 | `PUT /api/user-state` |
| `board_action_log` | 填报操作日志 | `POST /api/log`（只补发新增条目） |
| `board_files` | 导入 / 导出原文、覆盖前快照 | 导入、导出、`restore_snapshot.py` |
| `board_shared_state` | 批示、AI 结论缓存这类全体共用的小块状态 | 批示、AI 分析 |
| `board_ai_call_log` | 每次模型调用的台账：谁、哪页、耗时、token、两条 prompt 与回答全文 | `/api/ai/analyze`、`/api/ai/chat` |
| `board_push_log` | 推送台账：周次或月份、消息类型（`kind`）、收件人、涉及行、成败、错误、`message_title` 标题、`message_text` 完整 Markdown 正文（旧记录为空） | `scripts/push_issue_reminder.py`、`scripts/push_project_inactivity.py` |
| `board_km_*`（14 张） | 关键指标各专项台账，按 `project_code` 索引 | `/api/km/*`；删项目时连带软删 |

### 各表结构

**`board_dataset_rows`** — 底单基线。写入口有四个：整表导入（`PUT /api/datasets/{name}`，
先删该 `dataset` 再整表写入，单事务）、首次装载脚本、行编辑（`POST /api/edits` 直接改
`payload`，见「一条记录只有一个当前值」）、以及新增 / 删除行与项目（软删，置 `deleted_at`）。

| 列 | 类型 | 说明 |
|---|---|---|
| `dataset` | varchar(32) | 底单名：`projects` `tasks` `goals` `achieve` `cost` `depts` `people` `issues` `risks` `nodes` `deviation` `directives` `monthly`，外加 `meta`（数据截止时间等看板元信息） |
| `row_key` | varchar(191) | 行主键，规则见下 |
| `row_index` | int | 导入顺序，**下发顺序靠它** |
| `payload` | json | 整行数据 |
| `version` | int | 行版本号，每次写 +1。提交编辑要带上「我读到时它是第几版」，对不上就 409 |
| `deleted_at` | datetime | 软删除标记，所有读取带 `deleted_at IS NULL`。**唯一键不看它**，所以重建同一个主键要走复活路径 |
| `updated_by` / `updated_at` | | 最后写它的人和时间 |

唯一键 `(dataset, row_key)`，另建 `(dataset, row_index)` 索引。
`row_key` 规则在 `data/datasets.py`：`projects` 用 `code`，`goals` 用 `code|goal`，
`achieve` 用 `goal|big`，`depts` 用 `dept`，其余没有业务主键的按行序号（`#0`、`#7`）；
导入时若同一份数据里出现重复键，第二个起补 `#1`、`#2` 后缀。

`board_row_edits` 与 `board_row_history` 也按 `(dataset, row_key)` 寻址。**换主键的迁移必须把三张表
放在同一个事务里改写**——只迁基线，覆盖层会变成孤儿（那几个人的改动在页面上凭空消失），
留痕会失去锚点。见 `migrate_goal_key.py --rekey`。

**`board_row_edits`** — 行编辑覆盖层，**历史遗留、不再写入**（见「一条记录只有一个当前值」）。
下面记的是它当年的结构，读取时仍会合并作兜底。

| 列 | 类型 | 说明 |
|---|---|---|
| `dataset` / `row_key` | | 定位到基线里的哪一行，唯一键 |
| `patch` | json | **只存改动的字段**，不是整行 |
| `edited_by` / `edited_by_name` / `edited_at` | | 谁在什么时候改的 |

撤销一个字段就是把 `patch` 里那个键去掉；撤销整行（`patch` 为 `null`）走 `DELETE`。
只存增量是必须的：整行覆盖会让并发编辑互相抹掉对方刚写的其它字段。

**`board_row_history`** — 编辑留痕，每次写 `board_row_edits` 时同一事务里插一条。

| 列 | 说明 |
|---|---|
| `dataset` / `row_key` | 定位 |
| `patch_before` / `patch_after` | 改动前后的 patch，`null` 表示「原本没有」或「整行撤销」 |
| `actor` / `actor_name` / `created_at` | 谁、什么时候 |

查某一行的改动史：`SELECT * FROM board_row_history WHERE dataset='issues' AND row_key='#7' ORDER BY id`。

**`board_user_state`** — 一人一行（`user_id` 主键），`state` 是 JSON：
`{page, asOf, f, role, dept, person}`。按人隔离，不需要权限；角色和可见范围是服务端下发时
现填的，本地残留值不采信。

**`board_action_log`** — 填报操作日志。

| 列 | 说明 |
|---|---|
| `user_id` | 由**服务端按会话写入**，前端伪造不了，要认人只认这一列 |
| `actor_name` | 展示名，服务端不校验。看板 `log()` 填的本是 `S.role + '/' + (person 或 dept)`，桥接层在落库前改写成登录人姓名，所以**新写入的行是人名**；早于这次改动、由旧版本写进去的行仍是「科室主任/化学研究三室」这种角色串 |
| `acted_at` | 看板生成的本地时间串（varchar，不是 DATETIME，原样保留，服务端不做时区换算） |
| `action` / `detail` | 做了什么、细节 |
| `created_at` | 入库时间，要按时间排就用这个 |

桥接层只补发新增条目（`lastLogCount` 之后的部分），不重发历史。日志是**按人**存的
（`fetch_action_log(user_id)`），本地那份就是自己的账，所以改写 `who` 不会串到别人头上。

**`board_files`** — 一份表三种用途，靠 `kind` 区分：

| `kind` | 谁产生 | `content_text` | `content_xlsx` | `row_count` |
|---|---|---|---|---|
| `import` | 整表导入 | 导入的原始 CSV | 原文件是 CSV 时另存一份 | 写入行数 |
| `export` | 导出留档 | 导出内容 | 同上 | 导出时不定，可为空 |
| `snapshot` | 导入 / 恢复**之前** | 覆盖前全量行的 JSON | 无 | 覆盖前行数 |

`content_hash` 是内容 sha256，只给快照用：同一份底单改一格重导很常见，内容没变就不重复存。
底单、空白/全量模板、当前视图、驾驶舱CSV和系统日志的文件名使用导出当天的北京时间日期（YYYY-MM-DD），例如 `底单_问题闭环底单_2026-10-22.xlsx`；下载与导出留档的名称主体一致，扩展名随格式变化，不再使用财务截止月。月度工作报告及其CSV明细使用所选报告月份（YYYY-MM），支持历史月份；附件保留原文件名。文件内的业务月份和财务截止月按原数据保留。

CSV→xlsx 转换失败只记日志、不影响原文留档——原文才是可回溯的依据。
读取时 `GET /api/files` 只列元数据不下发正文，下载走 `GET /api/files/{id}`（默认 xlsx，
`?fmt=csv` 取原文）；带 `owner` 过滤时，别人创建的留档一律当作不存在。

**`board_shared_state`** — 全体共用的小块状态，`k` 为主键（varchar(64)）。目前两个键：

| `k` | 内容 |
|---|---|
| `directives` | 批示记录数组。**全所共用一份**，下发时按当前登录人的可见范围过滤 |
| `ai-<32 位摘要>` | AI 分析结论，键 = `sha256(模型名 + prompt)` 前 32 位。prompt 由看板按登录人可见的数据生成，可见范围不同的人不会串用同一份结论 |

**`board_ai_call_log`** — 模型调用台账，只增不改，结构见上面的「调用台账」小节。

### 三条不能破的约定

1. **写基线一律带版本号或行锁**。这一条曾经是「基线只有整表导入才动、日常编辑走覆盖层」，
   现在不成立了：编辑直接改 `payload`，新增 / 删除项目也直接写基线。并发改靠 `version`
   比对（对不上 409）与 `FOR UPDATE`，不再靠「基线不动」。覆盖层只剩兜底作用，正常是空的。
2. **展示的数字从行现算，不从快照读**。能由底单行推出来的汇总一律现算
   （`derive_totals()`），`meta` 里存着的同名字段只当历史遗留。唯一的例外是
   `yearBudget`——财务给的盘子，没有任何一张表能推出它。
3. **先绑定稳定行身份，再排序和分页**。`GET /api/ui-context` 的行、`rowKeys`、`rowVersions` 顺序一致；新前端在任何显示排序前绑定它们。缺失或重复映射使整表只读，禁止通过显示下标猜主键。

## 装载底单

首次部署时把一份完整的底单模板灌进 MySQL。

> 看板 HTML 里原来自带的那份内置数据**已于 2026-09-18 清空**，现在模板要用
> `restore_snapshot.py` 导出的快照。模板里没有种子时脚本会直接报错并指路，不会写半套。
> 装载还有一道守卫：模板里某张表是空的而库里有行，在写第一张表之前就整体中止。

```bash
cd board
python scripts/load_board_data.py --template <已有完整历史模板.html>            # 预检，不写库
python scripts/load_board_data.py --template <已有完整历史模板.html> --apply    # 实际装载，写完回读核对行数
```

装载是「先删该 dataset 再整表写入」的单事务操作，重复执行是幂等的。

## 本地运行

前端要求 Node 22、npm 11（锁文件使用 npm 11.21.2），服务端使用项目 Python 环境。以下命令相对 `05-驾驶舱/` 执行：

```powershell
# 终端一：后端，读取根目录 .env
cd board
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000

# 终端二：前端开发服务，同源代理 /api、/auth 等路径到8000
cd frontend
npm ci --no-audit --no-fund
npm run dev
```

访问开发服务的 `/static/ui/`。真实登录还需根 `.env` 中正确的回调与 MySQL 配置。Python 入口要求已生成 `board/static/ui/index.html`；正式镜像由 Linux 构建阶段自动生成和复制。开发状态下用 Vite 页面访问；本机 Node 写出的生产产物可能被 DLP 加密，不能直接复制进镜像。

## 测试

```powershell
# 05-驾驶舱/frontend
npm run typecheck
npm run test -- --maxWorkers=2
npm run build

# 05-驾驶舱/board
python -m pytest tests -q -p no:cacheprovider
# 自动新建临时MySQL，固定隔离库，结束后移除；包含两浏览器会话，需先启动前端
python tests/ant_mysql_check.py
# 前端已在5196启动时，运行全部新界面合成API浏览器验收
python tests/ant_browser_check.py
```

普通测试不连接业务库、不请求真实模型或钉钉；数据库用例需显式配置隔离库，否则跳过。浏览器使用本机 Edge 和 Python Playwright，覆盖1440/1280/768宽度。完整命令和真实输出见 [实施与验证记录](openspec/changes/refactor-frontend-ant-design/implementation-notes.md)，截图在本地 `output/ant-design-frontend/`。

## 前端构建与应用版本回退

`05-驾驶舱/Dockerfile` 的 Node 阶段执行锁文件安装、类型检查和 Vite 构建；最终 Python 镜像只包含构建资源，通过 `/static/ui/assets/...` 与 API 同源提供服务，无 Node 运行服务。入口 HTML 与上下文 JSON 使用 `no-store`，带内容哈希资源使用长期 immutable 缓存；入口或资源缺失不会回退到旧页面。`.dockerignore` 排除本机 `node_modules`、`dist`、本机构建资源与环境配置。

```powershell
# 05-驾驶舱/
docker build -t pm-board-ant-design:<应用版本> .
```

本次不修改业务表结构、迁移文件或数据口径。上线前保留上一版完整镜像；应用回退时使用上一镜像及原环境/挂载重建容器，不需要回滚业务数据。新前端没有旧页面兼容路由、V6副本或切换开关。生产部署、提交和推送需按实际发布安排另行执行。

## 部署

```bash
# 服务器上，仓库根目录已配好 .env 后：
05-驾驶舱/deploy.sh

# 前端重构使用现有MySQL数据，不运行初装/财务重装载脚本。
```

手动启动等价于：

```bash
cd 05-驾驶舱 && docker compose --env-file ../.env up -d --build
```

### 三个部署时容易踩的点

| 点 | 说明 |
|---|---|
| **端口必须与回调地址一致** | `.env` 的 `DINGTALK_SSO_REDIRECT_URI` 里写的是哪个端口，`BOARD_PORT` 就得是哪个，否则钉钉登录回调打不回来。当前是 8000 |
| **compose 的 `${}` 插值不读 `env_file:`** | 它只读 shell 环境或 compose 同目录的 `.env`。所以命令要带 `--env-file ../.env`，否则 `BOARD_PORT` 会退回默认值 |
| **容器内的项目根是 `/`** | `config.py` 按相对路径往上推两级，容器里 WORKDIR 是 `/app/board`，推出来的根就是 `/`。token 缓存已在 compose 里显式指到 `/app/.dingtalk_token.json` |

日志按 `INFO` 出到容器 stdout，`docker compose logs -f board-web` 能看；要降噪设
`BOARD_LOG_LEVEL=WARNING`。注意 `uvicorn` 只配置自己那几个 logger、**不管 root logger**，
`main.py` 里那句 `logging.basicConfig` 是必需的——删掉之后全项目的 `LOGGER.info` 会静默消失，
不报错、也没有任何提示，AI 调用记录会跟着一起没了。

数据库账号需要建表权限；成员表 `board_access_grants` 与角色策略表 `board_role_policies` 均由服务启动时幂等建表，角色策略必须在切换前装载。
权限不足时 `deploy.sh` 的第 4 步会直接报错停下，不会带着半套表继续启动。

## 接口

| 路径 | 说明 | 需要的权限位 |
|---|---|---|
| `GET /` | 未登录→登录壳页；无权限→403 页；已授权→React应用壳，按授权读取JSON快照 | 任一查看权限 |
| `GET /whoami` | 权限自检页，排查权限问题用 | 同上 |
| `GET /api/bootstrap` | 当前登录人的角色、权限位、可见范围 | 同上 |
| `GET /api/datasets` | 底单数据，按页面依赖及项目范围裁剪 | 至少一个业务页面 |
| `GET /admin/permissions`、`/api/admin/roles*`、`/api/admin/permissions/*` | 按角色管理统一权限与成员归属 | Admin 角色 |
| `GET /api/permissions/summary` | 按角色汇总 MySQL 当前授权及页面 | 当前有效授权 |
| `POST /api/edits` | 行编辑（增量，patch 为空表示撤销） | 编辑/导出 |
| `POST /api/rows` | 新增一行底单 | 编辑/导出 |
| `PUT /api/datasets/{name}` | 整表导入（覆盖前自动存快照） | 编辑/导出 |
| `DELETE /api/rows/{dataset}/{rowKey}` | 软删除一行（仅 issues / risks） | 编辑/导出 |
| `POST /api/projects` | 新建项目：代码查重，且必须落在自己的可见范围内 | 编辑/导出 |
| `GET /api/projects/impact?code=` | 删除预演，只读；确认框上的数字来自它 | 编辑/导出 |
| `DELETE /api/projects?code=` | 删除项目，级联软删关联底单与台账 | 编辑/导出 |
| `POST /api/files` | 导出留档 | 按 category |
| `GET /api/files`、`GET /api/files/{id}` | 留档列表与下载（默认 xlsx，`?fmt=csv` 取原文） | 编辑/导出 |
| `PUT /api/shared/directives` | 批示 | 下达批示 |
| `POST /api/import/xlsx` | .xlsx → CSV 文本，交回前端走原来那条导入管线（浏览器解不了 zip） | 编辑/导出 |
| `GET /api/ai/analysis` | 只读上次的 AI 结论，**不调模型**（面板渲染走这条） | 任一查看权限 |
| `POST /api/ai/analyze` | AI 分析（服务端代调模型，结果带缓存），只有「重新分析」会打 | 任一查看权限 |
| `POST /api/ai/chat` | AI 助手对话，SSE 流式，不缓存 | 任一查看权限 |
| `PUT /api/user-state` | 个人页面状态 | 无（按人隔离） |
| `POST /api/log` | 操作日志 | 无（actor 取自会话） |
| `GET /auth/dingtalk/start`、`/callback`、`POST /auth/dingtalk/login`、`POST /auth/logout` | 钉钉登录 | — |
| `GET /healthz`、`/readyz` | 探针 | 无需登录 |

## 导入怎么落库

### 按主键增改在桥接层，服务端是整表替换

服务端 `PUT /api/datasets/{name}` 是**先删后插**，覆盖整张表；「文件里没有的行原样保留」
是桥接层做的——它把文件按各表的自然主键合并进内存里的全量行，再整表推上去。
所以整表导入还要求调用人**看得到这张表的全部行**，否则推上去的就只有他可见的那部分。
判定规则见 [`datasets/import`](openspec/specs/datasets/import/spec.md)。

各表的自然主键：

| 底单 | 主键 | 唯一性（实测） |
|---|---|---|
| projects | `code` | 75/75 |
| goals | `code+goal` | 96/96 |
| tasks | `code+ms+work` | 134/134 |
| cost | `code` | 201/201 |
| depts | `dept` | 6/6 |
| people | 工号 | 148/148 |
| issues | `code+cat+desc` | 66/66 |
| risks | `code+type+desc` | 31/31 |
| monthly | `code+ym` | 214/214 |
| nodes | `code+seq` | 265/265 |
| deviation | `code` | 21/21 |
| achieve | `goal+big` | 7/7 |

空值不覆盖已有值（与看板项目主数据那条合并路径同口径）。代价是**没法用导入把某一格清空**，
要清空请在页面上改。

### 还有两道校验

整表导入会覆盖整张底单，所以桥接层在放行前先看「这份 CSV 到底长得像哪张底单」：

| 情况 | 行为 |
|---|---|
| 别的底单**严格更像**这份 CSV | **拦死**，弹窗说明它更像哪一张、各对上几列 |
| 打平（同时像几张） | 放行——只改几列的部分导入很常见，由人来定 |
| 类型选对但**缺列** | 弹确认，点名缺哪几列，说明「缺的列导入后是空值，不会报错但相关功能不生效」 |

## 误导入之后怎么回退

每次整表导入前，服务端会自动把覆盖前的全量行存进 `board_files`（快照存不下就取消导入）。
页面那颗「恢复内置数据」帮不上忙——它只对管理员展示，且只会提示数据在服务器上。

**三步：**

```bash
cd 05-驾驶舱/board

# 1. 找快照。误导入那一刻会有一对同时间戳的记录：
#    kind=import 是导进去的那份，kind=snapshot 就是覆盖前的原样
python scripts/restore_snapshot.py --list

# 2. 预检，不写库。确认「恢复后将变成 N 行」是你要的数
python scripts/restore_snapshot.py --id 25

# 3. 执行。恢复本身也会先存一份当前数据的快照，判断错了还能再翻回来
python scripts/restore_snapshot.py --id 25 --apply
```

**恢复之后必须核对这三样**：

| 核对项 | 怎么看 |
|---|---|
| 行数 | 脚本会打印「已恢复 N 行，回读 N 行：一致」 |
| 编辑有没有连带丢失 | 整表导入会同时清掉该底单的编辑覆盖层（见上文）。若覆盖层还没并进底单行，需要从 `合并覆盖层前快照_row_edits.json` 里取回，**并跳过快照时间点之后又被编辑过的行**——那些行的新值已经在底单行里，重新套旧 patch 会把人家的改动顶回去 |
| 页面 | 打开看板，确认项目数、KPI 这些对得上 |

> 事故当天的实际情况：11 行覆盖层逐个比对下来**值全部一致**，一条没丢——
> 因为 11:51 跑过一次 `merge_edits_into_rows.py`，覆盖层早就并进底单行了，
> 快照里本来就是最新值。

**还要记得补做那次没成功的导入**：回退只是把底单还原，你原本想导的数据一行都没进去。
留档还在（`board_files` 里 kind=import 那条的 `content_text` 就是原始 CSV），改对底单类型重导即可。

### 其它回退路径


```bash
cd board
python scripts/restore_snapshot.py --list       # 列出可用快照
python scripts/restore_snapshot.py --id 4       # 预检
python scripts/restore_snapshot.py --id 4 --apply
```

## 问题闭环周提醒（钉钉机器人推送）

每周一上午给未闭环问题的责任人推一条钉钉工作通知，催更新「进度」与「进度详情」，直至问题闭环。
行为契约见 [`notify/issue-reminder`](openspec/specs/notify/issue-reminder/spec.md)。

### 怎么跑

```bash
cd 05-驾驶舱/board
python scripts/push_issue_reminder.py                                # 预演：列名单、报条数，一条不发
python scripts/push_issue_reminder.py --show-text                    # 预演，另打印消息正文样例
python scripts/push_issue_reminder.py --commit                       # 真发
python scripts/push_issue_reminder.py --redirect <你的userid> --commit      # 全部改发给自己，试样式
python scripts/push_issue_reminder.py --redirect <你的userid> --commit --limit 3   # 只发前 3 条
python scripts/push_issue_reminder.py --refresh-roster               # 强制重拉全公司花名册（约 3 分钟）
```

**默认不发**——消息发出去收不回，所以先看名单再 `--commit`。`--redirect` 走独立的
kind（`issue-reminder-test`），自己试多少遍都不会占掉正式推送的按周去重名额。

| 参数 | 干什么 |
|---|---|
| `--commit` | 实际发送；不加永远是预演 |
| `--show-text` | 预演时打印消息正文样例 |
| `--redirect USERID` | 所有消息改发给这个人（自测用） |
| `--limit N` | 只发前 N 条，配合 `--redirect` 免得一次收十几条 |
| `--week` | 覆盖周标识，默认当前 ISO 周 |
| `--refresh-roster` | 强制重拉花名册 |

### 推送口径（2026-09-28 定）

| 情形 | 处理 |
|---|---|
| 责任人在化学药物研究所 | 推给本人 |
| 有责任人、不在所内（含查不到、同名多人） | 汇总一条发给兜底收件人代转（邓敏、张飘飘、罗洪浪）；文案不出现「兜底」字样 |
| 没填责任人 | 不推送，预演时单独报数 |
| 进度已 100% | 不推送——活干完了，哪怕状态还没改「已闭环」 |

一名收件人一条汇总：名下问题按 高→中→低 排序（没填优先级殿后），列出描述、目标闭环月、
当前状态与进度，末尾带驾驶舱链接。同一周同一收件人只发一次，**只有成功才算发过**，
失败的下次重跑补发（去重靠 `board_push_log` 的 `once_key` 生成列，只对成功行非空）。正式发送的成功或失败记录都保留当次提交给钉钉的标题和完整 Markdown 正文；旧记录的这两列为空。

### 服务器定时

花名册由每日 02:00 的任务刷新到 MySQL 结构化表 `board_roster_members`，每行记录账号、姓名、部门 ID/名称、是否所内和快照时间。刷新成功后在一笔事务内替换旧行；刷新失败保留旧快照。周提醒从 PM 内部接口读取已保存的花名册，不在推送时拉钉钉通讯录。表中没有快照时接口返回 503，推送停止。内部接口沿用项目根目录 `.env` 的 `PM_API_KEY`，请求头为 `X-API-Key`。

| 内部接口 | 行为 |
|---|---|
| `GET /internal/roster` | 只读已保存的花名册，不触发刷新 |
| `POST /internal/roster/refresh` | 拉取钉钉通讯录并在一笔事务内更新结构化表，不发送通知 |
| `POST /internal/issue-reminders` | `{}` 或 `{"week":"2026-W41"}` 只预演；显式传 `{"commit":true}` 才发送；成功发送按周、按收件人去重 |

Postman 测试时，直接设置请求头 `X-API-Key: <PM_API_KEY>`；不需要计算额外令牌。

以下命令每次从项目根目录 `.env` 读取 `PM_API_KEY`，通过标准输入交给 curl 作为请求头，不另存密钥文件。先直接请求一次刷新接口和推送预演接口（两次都不会发通知）：

```bash
cd /home/hy/project-PM/05-驾驶舱 && /usr/bin/docker compose --env-file ../.env exec -T board-web python -c 'import config,datetime,http.client,sys; print(datetime.datetime.now().isoformat(),flush=True); c=http.client.HTTPConnection("127.0.0.1",8000,timeout=1800); c.request("POST","/internal/roster/refresh",headers={"X-API-Key":config.PM_API_KEY}); r=c.getresponse(); print(r.status,r.read().decode()[:512]); sys.exit(r.status!=200)'
/usr/bin/sed -n 's/^PM_API_KEY=\(.*\)$/header = "X-API-Key: \1"/p' "$HOME/project-server/project-PM/.env" | /usr/bin/curl -fsS --max-time 930 --config - -H 'Content-Type: application/json' --data '{}' http://127.0.0.1:8000/internal/issue-reminders
```

以 `hy` 用户运行 `crontab -e`，删掉旧推送行，再加入以下两行。这里以 `BOARD_PORT=8000` 为例；如服务器端口不同，替换 URL 中的端口：

```cron
0 2 * * * ( cd /home/hy/project-PM/05-驾驶舱 && /usr/bin/docker compose --env-file ../.env exec -T board-web python -c 'import config,datetime,http.client,sys; print(datetime.datetime.now().isoformat(),flush=True); c=http.client.HTTPConnection("127.0.0.1",8000,timeout=1800); c.request("POST","/internal/roster/refresh",headers={"X-API-Key":config.PM_API_KEY}); r=c.getresponse(); print(r.status,r.read().decode()[:512]); sys.exit(r.status!=200)' ) >> "$HOME/board_roster.log" 2>&1
0 10 * * 1 ( /usr/bin/sed -n 's/^PM_API_KEY=\(.*\)$/header = "X-API-Key: \1"/p' "$HOME/project-server/project-PM/.env" | /usr/bin/curl -fsS --max-time 930 --config - -H 'Content-Type: application/json' --data '{"commit":true}' http://127.0.0.1:8000/internal/issue-reminders ) >> "$HOME/board_push.log" 2>&1
```

日志写到 `hy` 用户可写的家目录。原有 `/var/log/board_push.log` 对该用户不可写；仓库改动不会自动修改服务器的 crontab。

## 项目周度未更新提醒

每周一 10:30 检查北京时间的上一自然周（周一 00:00 起，至本周一 00:00 前）。例如 2026-10-19 执行时检查 2026-W42，即 2026-10-12 至 2026-10-18；周中重跑仍检查同一周。本周一补填不算上周更新。

逐项目判断：项目总览、进度计划、年度目标、关键节点、问题、风险、偏离分析及已登记的 14 类关键指标主台账在整周没有写入记录时，列入提醒。新增、编辑、删除及整表导入均算写入，重复导入相同内容也算。更新范围沿用现状：财务底单、组织数据、系统自动重算，以及处方档案、稳定性子项、FDA 检查信息和附件不纳入检查。

按项目负责人汇总，一人一条钉钉工作通知。同名多人或花名册找不到时，汇总代为跟进；未填负责人的项目只列在任务输出。标题、正文和预演摘要显示被检查周及周一至周日日期。成功发送按被检查周、提醒类型与收件人去重，失败可以重跑补发；以后补跑同一周也不会再次发送已有成功记录的收件人，下一周仍未更新则可再次提醒。

使用现有 `board_row_history` 判断更新；`board_push_log` 保存每条实际发送尝试的标题、完整 Markdown 正文与成败。无需改表或迁移，旧月度推送记录保留原样，不阻挡新的周提醒。

```bash
cd 05-驾驶舱/board
python scripts/push_project_inactivity.py --show-text                   # 预演上一自然周，不发送
python scripts/push_project_inactivity.py --week 2026-W42 --show-text   # 预演指定周，不发送
python scripts/push_project_inactivity.py --commit                     # 发送上一自然周提醒
```

内部接口 `POST /internal/project-inactivity-reminders` 沿用 `X-API-Key`；`{}` 默认预演，`{"commit":true}` 发送上一自然周提醒，`{"week":"2026-W42"}` 可指定检查周，补发时同时传 `commit=true`。响应包含 `week`、`committed` 和 `output`。`week` 使用有效 ISO 周年/周数；例如 2026-W53 有效，2025-W53 无效。

兼容性：CLI 不再接受 `--month`，HTTP 不再接受 `month`（包括与 `week` 同传）；旧参数明确报错，HTTP 返回 422，且不执行推送。调用方读取响应周期也需由 `month` 改为 `week`。现有只传 `{"commit":true}` 的 cron 请求无需调整。

服务器 `hy` 用户的 crontab 保持每周一 10:30 触发；部署仓库代码不会自动安装或修改这条 cron：

```cron
30 10 * * 1 ( /usr/bin/sed -n 's/^PM_API_KEY=\(.*\)$/header = "X-API-Key: \1"/p' "$HOME/project-server/project-PM/.env" | /usr/bin/curl -fsS --max-time 930 --config - -H 'Content-Type: application/json' --data '{"commit":true}' http://127.0.0.1:8000/internal/project-inactivity-reminders ) >> "$HOME/board_project_inactivity.log" 2>&1
```

### 配置与依赖

| 项 | 说明 |
|---|---|
| `DINGTALK_AGENT_ID` | 发通知用的应用 AgentId（SSO 应用 `dinghm…`，`4946145885`）。**宜搭应用发不了工作通知，两者别混** |
| `PUSH_FALLBACK_USER_IDS` | 兜底收件人 userid，逗号分隔 |
| `PUSH_INSTITUTE_DEPT_ID` | 化学药物研究所根部门 id，默认 `70254028` |
| `PUSH_BOARD_URL` | 消息里「打开驾驶舱」的链接 |
| `PM_API_KEY` | 内部花名册与周推送接口沿用的密钥，请求头为 `X-API-Key` |


## 新增页面的权限同步要求

新增、拆分、重命名或分组业务页面时，必须同步检查页面注册、权限管理的中文名称及勾选项、权限自检、菜单可见性和服务端页面/底单授权。共用权限的子页面必须在管理界面写明覆盖范围；验收同时检查管理页和业务入口，覆盖授权、撤权及无权角色，不能只增加菜单。

## IT项目总览与工程底单

左侧“IT项目”分组下有“IT项目总览、IT工程”两个子页面；工程页与数据中心的“IT工程底单”共用 `it_projects` 数据。每个项目一行，保留 IT 源表的14个业务字段，另有汇报月份与独立项目状态；记录标识由系统生成，日常新增无需填写。综合优先级为高/中/低，整体进度填写0–100，完成时间可填具体日期或“11月”这类文本；当月完成、次月计划及备注支持多行文本。工程页与数据中心的同一底单均支持所属基地“全部／成都／内江”和整体进度“全部／<100%／100%”组合筛选，与搜索、排序、分页共同生效；未填进度只在全部中显示。网格隐藏源表“序号”列，仅保留默认#行号，源序号仍完整保存在标准导入导出、历史和新增表单中。

汇报月份由人员明确维护：2026-12 对应当月完成与2027-01次月计划，不随系统日期自动变化。旧月份和旧内容从每行“修改历史”查看，历史只读。编辑、删除均带行版本；遇到冲突先刷新确认他人的改动，再重新填写。删除为二次确认软删，不影响研发项目及其其他底单。

当前阶段新填或主动修改时按“需求与方案 → 开发与实施 → 测试与验证 → 上线试运行 → 验收”选择。历史自由文本保留原文，在下拉中标明历史值，在总览中按明确关键词归并；改其他字段不强制改阶段。项目状态独立选择“正常、项目暂停、项目终止”，任一阶段均可切换，保留原阶段、进度、完成时间及月份；没有状态字段的历史行按正常展示，不在读取时批量补写。标准导入导出增加“项目状态”列，旧文件缺列时保留已有状态；历史阶段仅能按同一记录标识保持原值回导，新填自由文本仍会被拒绝。

总览从当前已保存、已获准读取的未软删项目现场聚合，页头可切换“全部／内江／成都”，联动所有卡片、图表、全景、风险和明细。先按所属基地精确筛选，再分正常、暂停、终止三组；历史未填状态按正常处理。六项主指标与所有主图表只统计正常状态项目，完成及滞后占比以正常项目总数为分母；页头另外显示区域全部数=正常数+暂停数+终止数。暂停、终止各自另列，保留原始进度、日期、阶段和月度内容，不计入主统计、滞后原因和任何三级风险；恢复正常并保存后按当日基准日重新判定，不自动顺延完成时间。两个子页面沿用既有 `it` 授权，不增加独立权限项；个人子视图保存在原页面状态内，旧状态默认进入工程。父菜单只展开收起，不丢弃草稿；离开有未保存编辑的工程页或数据中心网格时继续确认，取消则保留内容，确认离开也不自动保存。

| 总览口径 | 规则 |
|---|---|
| 基准日 | 页面计算时 Asia/Shanghai 当日，页头明示；只有完整有效 YYYY-MM-DD 日期参与天数计算 |
| 已完成 | 整体进度100%；阶段不自动等同于完成 |
| 已滞后 | 正常状态下有效进度不足100%且计划完成日早于基准日；当天到期不滞后，0%且已过计划日也只计滞后 |
| 进行中、未启动 | 排除完成和滞后后，分别为进度大于0%、等于0%；日期不完整时注明滞后待确认，不能据此说未到期 |
| 进度待补齐 | 未填或无效值单列，不当作0；平均进度只用有效样本并显示样本数 |
| 日期待补齐 | “11月”“待定”、空值等不推算具体日期或滞后天数，保留原文 |
| 滞后原因 | 仅从当月完成、次月计划、备注的具体词组辅助归类，保留原文证据；不命中则为未填写原因，不写回底表 |
| 三级提示 | 严重：正常项目滞后，或高优先级正常项目进度不足100%且0–7天内到期；警示：数据待补齐；关注：正常滞后项目原因未填。暂停、终止不进入任何级别的提示，安排在各自分组核对。风险按项目去重并列出全部依据 |

图表沿用其他驾驶舱的原生悬停提示：环图与图例显示状态、数量和占比，部门分段按本部门计算占比，阶段和原因按各自统计范围计算；正常及暂停、终止的进度条均追加汇报月份、本月完成、次月计划的完整多行原文，月份取每条记录的汇报月份，跨年按自然月递推；未填或无效月份明示，不按当前月份代填。正常项目提示实际滞后天数，暂停、终止注明不纳入滞后。

阶段颜色的深浅只表示先后。正常项目进度全景直接标注原始百分比、滞后优先排序，暂停与终止各自另列；窄屏的下方明细仍能读取天数和原因证据，不依赖鼠标悬浮。总览纯逻辑和组件测试位于 `frontend/src/domain/itOverview.test.ts` 与 `features/it/ItOverview.test.tsx`；新的浏览器验收覆盖1440/1280/768宽度。

工程筛选以已保存值判定归属，修改50%为100%时保存前仍留在原筛选中；切换条件不自动保存、不丢弃隐藏行草稿，保存仍提交全部待保存行。导出包含当前基地、进度、搜索条件下全部分页的匹配记录及标准字段，有草稿时仍导出保存前内容。工程筛选与总览区域互不串用；同一次页面重绘保留条件，重新打开底单或刷新总览回到全部，不跨用户持久化。

本次优化的测试命令、真实结果、覆盖位置与归档信息见[IT项目视图优化验证记录](openspec/changes/archive/2026-10-26-optimize-it-project-views/verification.md)。

IT项目总览、IT工程及底单可授权给 IT部、Admin 和查看全部项目的董事长。总览和工程共用权限管理中的“IT项目（总览、工程）”勾选项（页面代码仍为 `it`），权限自检使用同名展示；维护还需“编辑/导出”权限。其他角色即使可查看全部项目也无法访问。Admin通过现有权限管理将需要使用的人员加入IT部角色；不会根据源表负责人姓名自动加人。IT部问题闭环原有类别和跨项目权限保持，数据中心仅展示它可维护的问题与IT工程底单。取消角色策略中的“IT项目（总览、工程）”后，两个子页面、底单接口和文件访问同时关闭；数据和修改历史保留。

IT工程操作日志与其他底单一样保留具体操作、行标识和字段修改前后值；长文本沿用日志摘要格式，完整前后内容从单项目“修改历史”查看。已有系统日志权限的 Admin 可查看这些日志明细及导出已加载日志。已保存为“业务操作 / IT工程维护”的旧日志保持原样。

在 `05-驾驶舱/board` 下执行以下命令。默认仅预演；实际启用应先部署本次服务端权限代码。

```powershell
# 源表预演：预期23条，月份2026-09；显示缺序号及日期/进度转换说明
python -m scripts.load_it_projects
# 当前IT部及Admin角色策略预演：仅增补IT工程、数据中心及编辑/导出权限
python -m scripts.activate_it_engineering

# 确认预演后实际初装、启用；仅在目标业务库明确时执行
python -m scripts.load_it_projects --apply
python -m scripts.activate_it_engineering --apply
```

默认源文件是仓库 `assets/IT信息技术室在建项目汇总.xlsx`，可用 `--source <路径>` 指定该格式的文件。初始化按工作簿日期系统转换数值日期，将源表0–1进度乘100，保留空序号、月份文本和换行；只处理Sheet1的A–N业务列。初装只在空IT底单执行，已有任何记录（含软删）时返回 `already_initialized`，不覆盖人工修改或恢复软删行。写入23条与初始历史是同一事务。两个角色策略在同一事务启用，先检查各自版本并备份至 `board/_work/permissions/it-engineering-before-*.json`，保留原项目范围、问题类别及成员归属；重复启用不增加变更，不在服务启动时自动运行。

日常导入使用系统标准导出格式，保留“记录标识”和“汇报月份”；原始双行表头Excel使用上述专项初装流程。“整体进度(%)”在标准导出中已是0–100，回导不再乘100。没有标识的行会作为新记录分配标识；按标识合并后，文件未提到的行及空白格对应的原值保留，清空内容请直接编辑单元格。导入携带底单指纹，过期会被拒绝，覆盖前保留IT专属快照。IT导出、留档和快照也仅向获准IT部或Admin成员开放，其他角色不能下载这些内容。

新的界面验收使用 `tests/ant_business_browser_check.py`；IT数据库用例由 `tests/ant_mysql_check.py` 显式指向临时隔离库执行。截图在根目录 `output/ant-design-frontend/`；这些本地结果不代表生产部署或真实账号已验收。


## 工程部工作清单

左侧“工程部”与数据中心“工程部工作清单”维护同一份记录。日常维护序号、重要等级、项目、负责部门、负责人、预计完成时间、完成比例和进度说明8个业务字段，区域及项目名称不再出现在表格、新增表单、历史弹窗和标准导入导出中；已有初装原文及历史保留；新增只要求“项目”内容，其他字段可空。源序号不重复显示在网格中，表单、历史和标准文件仍保留。完成比例使用0–100，时间可填日期或TBD文本，负责人姓名原样保存。每个工作项持续维护一行，旧内容查看修改历史；编辑和软删带版本，冲突不覆盖他人。

权限独立于IT：仅限工程部、Admin 和查看全部项目的董事长，获“工程部”页面授权时可读，维护及导出还需“编辑/导出”；从数据中心进入另需数据中心授权。Admin通过现有角色管理手工加入人员，不按Excel姓名或钉钉部门自动授权。工程部不会因此获得IT或其他底单维护权。权限管理、权限自检与菜单使用同一“工程部”名称；撤页或转出角色后，下一请求同时失去清单、历史及文件访问。

在 `05-驾驶舱/board/` 下执行，默认仅预演：

```powershell
python -m scripts.load_engineering_worklist
python -m scripts.activate_engineering_worklist

# 只有在目标库明确、核对预演并获准实际启用后执行
python -m scripts.load_engineering_worklist --apply
python -m scripts.activate_engineering_worklist --apply
```

默认源为 `assets/成都研发基地工程项目工作清单（成都工程部）.xlsx`，工作表“2#楼施工详细计划表”第3–5行共3条，完成比例由0–1换算为50、0、0；空区域、序号、项目名称及TBD文本不补造。原“进度（10.23）”列名记入初装来源审计。已有记录（含软删）时初装返回 `already_initialized`，不重置人工数据。权限首次启用备份在 `board/_work/permissions/engineering-worklist-before-*.json`；不修改成员，重复运行不会恢复后续人工撤销的权限。

日常使用系统标准格式导出及回导，含8个业务字段及记录标识（共9列），完成比例已为0–100，不再乘100。按ID合并，空格不清空已有内容，文件未提及行保留，无ID作为新行，重复/未知/软删ID拒绝。导入先核对底单指纹并在同一事务中留存快照、写行和历史；旧指纹须刷新后重试，不覆盖并发修改。

本地浏览器验收命令 `python -m tests.engineering_worklist_browser_check` 只允许本机 `pm_engineering_test` 隔离库，使用模拟会话并自行管理18778端口服务；截图及结果在 `board/_work/engineering-worklist/`，不能据此认定生产部署、真实账号或业务初装已完成。

## 2026年1–9月年度财务覆盖与项目编辑

项目主数据底单顶部可“新增项目”，每行有“编辑”按钮，Admin 继续使用原有“删除”确认流程。有未保存的网格改动时，先保存或主动放弃；焦点尚未移出的输入也计入待保存。编辑弹窗的项目代码不可改，保存携带打开时的行版本；失败或409冲突时保留填写内容，可先记录新值再刷新核对。新建项目先填基本信息，建好后可从编辑弹窗补年度预算。

本批工具只读仓库 `assets/2026年1-9月一所各研究室研发项目预算执行汇总表.xlsx` 的第二个sheet“1-9月预算执行”，单位万元。完整代码精确匹配优先，明确别名为CR287、CA288→CR287/CA288，MT002-2→MT002-2/3；MT002-3独立认领。跨科室同码求和，找不到的源行归机动；现有项目缺源时2026年度预算、支出归零，保留项目和其他字段。年度预算独立维护，不从月度投入计算。

| 金额 | 本批覆盖后的口径 |
|---|---|
| 年度支出 | 2026年1–9月已确认基数＋2026年10月起的本年各月投入；2027年度只计2027投入 |
| 项目累计支出 | 原期初结转pre＋已确认基数＋截止月后的全部投入 |
| 月度底单 | 本批软删全部有效旧行并清理其编辑覆盖层，原行、审计和完整快照保留 |
| 后续导入 | 项目代码、月份(YYYY-MM)、本月投入(万元)，从2026-10开始；按项目代码＋月份合并，重导更新该月，不重复相加，不删除其他月 |
| 来源字段保护 | 有已确认基数（含0）或月度来源的项目，yrS/totS由服务端计算；网格、弹窗和伪造请求均不能手改 |
| 可见范围 | 原始成本基数仅留服务端；按科室/本人过滤后的页面、AI和普通导出不包含该映射 |

**执行顺序：先部署本次配套应用版本，再重新预检和覆盖。** 旧版本不认识基数，后续导月度可能把年度支出覆盖掉。该工具不自动部署、不自动改表；源文件相同且截止月相同时先判定已完成，后续10月投入不会被重复清空。

在 `05-驾驶舱/board` 下运行，目标库沿用根目录 `.env` 的 `PM_MYSQL_*`：

```powershell
# 默认只读预检，打印逐项目差异、未匹配清单、拟清空行数和源哈希
python scripts/refresh_annual_finance.py
# 配套版本就绪后执行，事务中先留完整快照和源文件再覆盖、清空
python scripts/refresh_annual_finance.py --apply
# 用实际输出的快照ID整体恢复，先预检再显式执行
python scripts/refresh_annual_finance.py --restore <快照ID>
python scripts/refresh_annual_finance.py --restore <快照ID> --apply
```

快照包含projects/monthly/meta全部原行（含软删）、版本信息和相关编辑覆盖层，存于原有board_files并带SHA256；实际覆盖和恢复使用同一财务锁和单连接事务，任何步骤失败均回滚。恢复只接受本批完整快照，核对覆盖后指纹；已有后续业务改动时拒绝覆盖它们。恢复后行版本继续递增，保留历史和恢复审计。此批不能用普通单表恢复工具拆开拼接回退。

测试命令、真实输出及业务库是否已执行见 [本批验证记录](openspec/changes/refresh-annual-finance-and-project-edit/verification.md)。本地测试通过不等于已部署、已覆盖或业务验收。


## 多位项目负责人和关键指标编辑入口

项目主数据底单的负责人、新增项目及项目编辑弹窗均支持勾选多人，原单人值继续兼容。存储仍为顿号分隔文本（如“张三、李四”），不需要改表或迁移。本人范围按姓名逐人精确匹配，多位负责人都能查看该项目及关联底单、关键指标；原有团队成员可见规则继续保留。保存时团队去重汇总，人员效率中的负责目标逐人统计；移除一位负责人且其不再属于团队时，该人不再因本项目获得可见范围。

关键指标14个专项台账每行最左侧提供“编辑”按钮，横向滚动时操作列保留，单击进入该行原编辑弹窗，保存后刷新台账。不再需要寻找双击入口。仍要求“关键指标”页面授权、对应项目可见范围及“编辑/导出”权限；只读人员没有编辑、新增和保存按钮，直接构造请求仍会在服务端拒绝。本次不改变角色策略或扩大项目范围。

本地回归与真实浏览器验证见 [负责人多选与关键指标编辑验证](openspec/references/history/2026-10-23-project-owners-and-km-edit-verification.md)。应用版本需重新部署后生效，无专项数据执行命令。


## 关键指标周度更新通知

每周一北京时间 10:30，按**具体关键指标条目**检查上一完整自然周的更新记录，仅提醒当前有日期/进度预警且未更新的事项。预警包括逾期、临期、停滞/跳步和缺少主日期；不适用、已完成或已有有效实际完成证据的执行事项按现有规则排除。到货已完成时，不再催交期，但尚未完成的后续进度及有效期风险继续独立判断。

通知要求在**通知当周周日 23:59 前完成信息更新**，不是要求研发事项本身当周结束。例如 2026-11-09 执行时检查 2026-W45（11 月 2 日至 11 月 8 日），要求 11 月 15 日 23:59 前更新。

| 更新判定 | 处理 |
|---|---|
| 上周已写入该专项的该条目 | 跳过 |
| 本周任务快照前已补填该条目，含其他人员代填 | 跳过 |
| 只更新了项目主数据、年度目标、同项目其他专项/条目 | 不抵扣该条目 |
| 只有独立章节、处方档案、稳定性子项或附件更新 | 不抵扣主台账条目；这些独立数据不在本次检查范围内 |
| 空台账、无日期锚点且没有其他预警、无预警条目 | 不凭空生成催办任务 |

按项目负责人汇总，一人每个通知周一条。共同负责的项目分别进入各负责人的消息；无法唯一匹配账号时沿用现有代转收件人。未填负责人、无法关联在管项目的条目只在任务输出列出。默认预演可核对每条 `dataset|row_key`、项目、专项和预警原因；通知正文按项目/专项汇总，提供已配置的驾驶舱链接。

### 预演和正式调用

服务器先部署包含新脚本与接口的版本。仓库部署不会自动安装 cron。先在服务器仓库运行默认预演：

```bash
cd "$HOME/project-server/project-PM/05-驾驶舱"
docker compose --env-file ../.env exec -T board-web python scripts/push_km_weekly_update.py --show-text
```

也可从内部接口预演；以下命令仅从现有 `.env` 读取请求头，不发送通知：

```bash
/usr/bin/sed -n 's/^PM_API_KEY=\(.*\)$/header = "X-API-Key: \1"/p' "$HOME/project-server/project-PM/.env" | /usr/bin/curl -fsS --max-time 930 --config - -H 'Content-Type: application/json' --data '{}' http://127.0.0.1:8000/internal/km-weekly-update-reminders
```

CLI 仅显式传 `--commit`、HTTP 仅传布尔值 `{"commit":true}` 才正式发送。请求不接受历史周、月份、自定义截止时间或字符串形式的 `commit`。CLI/HTTP 结果都包含 `week`（通知周）、`checked_week`（检查周）、`deadline`（北京时间截止时间）、`committed`、`output`。CLI 的 `--show-text` 会在 `output` 中包含汇总消息正文；默认预演不调用发送接口、不写推送记录。

```bash
# 正式发送，执行前先核对预演名单和截止日期：
docker compose --env-file ../.env exec -T board-web python scripts/push_km_weekly_update.py --commit
```

### 每周一 10:30 的 cron

表达式为 `30 10 * * 1`，按服务器时区解释。当前服务器为北京时间（UTC+08:00）。以 `hy` 执行 `crontab -e`，新增以下**独立一行**，保留原项目提醒和问题提醒任务：

```cron
30 10 * * 1 ( /usr/bin/sed -n 's/^PM_API_KEY=\(.*\)$/header = "X-API-Key: \1"/p' "$HOME/project-server/project-PM/.env" | /usr/bin/curl -fsS --max-time 930 --config - -H 'Content-Type: application/json' --data '{"commit":true}' http://127.0.0.1:8000/internal/km-weekly-update-reminders ) >> "$HOME/board_km_weekly_update.log" 2>&1
```

`BOARD_PORT` 与 8000 不同时，替换 URL 端口。停用时在 `hy` 的 `crontab -e` 中仅注释或删除这条关键指标任务行。服务器代码和定时任务需要分别确认，单有上述文档不表示任务已经启用。

正式发送使用独立类型 `km-weekly-update`，按**通知周 + 类型 + 收件人**成功去重，不占用原项目和问题提醒的名额。同周重跑只处理尚未成功且仍有待办的收件人，下一周仍符合条件可再次通知。并发占用时 CLI 返回 75、HTTP 返回 409；HTTP 子进程超时返回 504，任务失败返回 500。

### 服务器只读验收与发送留痕

| 验收项 | 查看方式与通过条件 |
|---|---|
| 运行版本 | 核对实际运行容器内的新脚本、接口及发布版本，不能以本机文件代替 |
| 候选准确性 | 对照默认预演逐条核对预警原因、完成/不适用排除样本，以及 `(dataset,row_key)` 的上周/本周历史；用物理主表的 `project_code` 确认项目归属 |
| 写入时间交叉检查 | 比对 `board_row_history.created_at` 与对应主表的 `updated_at`，发现历史缺失时先核对，不把业务实际变化强行推断成数据库写入 |
| 周期与正文 | 同一业务快照下 CLI 与接口的通知周、检查周、截止日期及候选一致；核对最长汇总消息和驾驶舱链接 |
| 预演没有发送 | 核对 `committed=false`，并确认预演没有新增该类型发送记录；空候选和未填负责人不能产生空通知 |
| 首次正式运行 | 核对 `$HOME/board_km_weekly_update.log`、完整原文、涉及条目标识和实际成功/失败数；同周重跑应跳过成功账号 |

发送台账可按如下只读查询核对：

```sql
SELECT week, ok, COUNT(*) AS n, MIN(sent_at) AS first_sent, MAX(sent_at) AS last_sent
FROM board_push_log
WHERE kind = 'km-weekly-update'
GROUP BY week, ok
ORDER BY last_sent DESC;
```

成功表示钉钉接口受理，不能证明已读或已完成更新。发送与数据库留痕无法作为一个事务原子提交；出现“结果没记进库”时，先核对实际受理情况再重跑，以免重复通知。任务取得快照后刚发生的更新，可能尚未反映在本次消息中。候选数随运行快照变化，规划阶段观察到的 227 条预警不作为固定验收数量。


## 人员效率：人效比

侧边栏保留单入口“人员效率”。原“各科室×项目阶段人员投入”表替换为人效比科室总表和项目工作量分表，继承现有 `staff` 页面授权。下方人数/在研项目图使用总表的现有总人数和在研项目数，人效比图使用总表的“人数÷综合项目数”；两图可点击定位分表，保存后同步更新。双表及两图共用区域内的项目负责人筛选，按当前授权范围展示，不受上方原主项目筛选影响。表格沿用其他页面的浅蓝表头、白底与隔行底色。原“科室效率明细”中的人效比改名为“人均完成目标数”，仍按已完成年度目标数÷科室人数计算。

| 内容 | 规则 |
| --- | --- |
| 初始来源 | `assets/各室人效比情况-9月-表1已统计（公式版）.xlsx` 的“人效比”页，只取表1、表2；4室、66条项目明细 |
| 固定字段 | 科室、编制人数、现有人数、项目代码/名称、阶段归类保持底稿值，不随项目主数据和名册更新 |
| 分表可编辑 | 项目阶段（多行文字说明）、阶段系数、项目难度系数、项目工作量系数、项目人员（制剂/合成/纯化）、项目人员（质量）、项目总人数、备注 |
| 项目阶段说明 | 在分表编辑弹窗中手工维护，允许多行及清空；不自动同步主项目阶段，也不改变只读“阶段归类”、项目数或工作量汇总，沿用现有权限与行版本校验 |
| 总表可编辑 | 仅“目前可承接新项目情况”；Admin可改全部，科室主任只改本科室，项目负责人只读，还须具备“编辑/导出”权限；本期仅人工维护，不提供自动预测 |
| 数据范围 | 管理员看全部、科室主任看底稿本科室、项目负责人看当前可见主项目匹配的底稿项目；读取、写入、汇总均在服务端按同一集合裁剪 |
| 人员填写 | 人数允许0.2、0.3、2.5等非负小数，空值保持为空；项目总人数独立手填，后续修改两个人员分列不会自动覆盖它，也不用于计算科室现有人数 |
| 交互 | 点击总表科室、人效比或总跟进项目数定位本科室分表，点击阶段数定位对应阶段；合计行总跟进项目数显示当前范围全部明细，保留负责人筛选；可清除定位或返回总表，保存后保持定位并同步更新两表 |
| 负责人筛选 | 双表上方下拉选择项目负责人，默认全部；按当前已授权项目主数据确切关联负责人，多人项目可分别筛到，合并项目沿用现有映射。两表及两图同步筛选，科室人数仍为底稿固定值，项目数和工作量只统计所选负责人的可见项目；未匹配负责人项目只在全部时显示 |
| 并发 | 按稳定行键与版本增量保存；缺版本拒绝，旧版本返回409。冲突时保留弹窗输入，刷新核对后重填；修改前后值和操作人写入既有历史 |

综合项目数＝该科室可见项目工作量系数之和，四舍五入保留1位；人效比＝底稿现有总人数÷综合项目数，保留2位。合计综合项目数累加各室已取到1位的值，合计人效比用人数合计除综合项目数合计，不平均各室人效比。阶段系数、难度系数和项目人员数不再乘入工作量。工作量为0的静息项目仍计入项目数；分母为0显示“—”，缺少工作量时提示缺失并使相关汇总不可计算。

项目负责人总表标明“本人项目范围”：科室人数仍取底稿，分母仅含本人可见项目，计算值不表示完整科室效率。项目代码保留原文，权限只接受确切代码、已登记合并/拆分关系及明确的末尾市场说明；无法匹配的项目仅管理员和对应科室主任可见，不用前缀或近似名称放行。复合代码行必须所有关联项目均可见才对项目负责人下发。

在 `05-驾驶舱/board` 目录执行，目标连接读取根目录 `.env` 的 `PM_MYSQL_*`：

```powershell
# 默认只读预演：输出目标库、来源摘要、匹配/未匹配代码与四室复算结果
python -m scripts.load_staff_efficiency

# 首次装载：仅两份新底单都没有记录时才写入
python -m scripts.load_staff_efficiency --apply
```

初装在同一事务写入 `staff_efficiency_depts` 的4室基础行及1条全所承接说明，和 `staff_efficiency_projects` 的66条明细，共71条输入记录；同时记录初装来源和行历史。存在任一底单记录时返回 `already_initialized` 并保留所有人工值，不覆盖、删行或重置。初装失败两份底单一起回滚，不新增物理表或迁移文件。人效比不提供新增、删除、整表替换、通用文件导出入口。

验收命令同样在 `05-驾驶舱/board` 执行：

```powershell
python -m pytest tests/test_staff_efficiency.py tests/test_page_access.py tests/test_visibility.py tests/test_state_routes.py -q -p no:cacheprovider
npm --prefix ../frontend run test -- staff.test.ts fields.test.ts --maxWorkers=2

# 需预先配置本机隔离MySQL，测试库固定为pm_staff_efficiency_test
# PM_ACCESS_TEST_HOST=127.0.0.1，PM_ACCESS_TEST_PORT与PM_ACCESS_TEST_PASSWORD取隔离实例配置
python -m pytest tests/test_staff_efficiency_mysql.py -q -p no:cacheprovider

# 另一个终端先启动Vite（5196端口）；浏览器使用合成接口，无需数据库配置
python tests/ant_business_browser_check.py
```

数据库验收只允许本机 `pm_staff_efficiency_test`；浏览器使用合成接口与账号，不指向业务库。浏览器截图与结果保存在根目录 `output/ant-design-frontend/business/`，不代表生产部署或真实钉钉账号验收。若停用此功能，回退应用代码并保留新增底单与历史，不通过删除数据回退。

## 驾驶舱年度管理、项目预算与承接预测

对应 OpenSpec 变更 `integrate-rd-dashboard-v13`，依赖 `add-rd-annual-management` 的年度目标与年度财务。正式切换需业务确认。以下命令在 `05-驾驶舱/board` 下执行，连接使用当前环境的 PM_MYSQL 配置。先核实库名、主机和操作人。

| 区域 | 操作和口径 |
| --- | --- |
| 年度 | 年份只筛选年度目标和当年正式财务。项目代码、立项累计和已归档报告保留。往年未完成目标从原年跟进。新月报按所选报告月取数，月末后才完成的目标不计入当月完成。 |
| 导入 | 目标文件可用“归属年度”列。选择年度后按项目代码和目标合并，年度冲突整批拒绝。项目主档跨年共用，年度预算、归属和可手填的年度支出按业务年维护。受财务基数或月度投入保护的支出不能用项目导入覆盖。 |
| 项目进度 | 默认按计划日展示前 80 条。可切到科室或立项管理部发布的数字名次。并列保留原名次，未排名置后，筛选不重排编号。前十按名次 1 至 10 判断。 |
| 项目预算 | 负责人填本人项目直接费用和人天，分摊由获授权的 Admin 维护。元录入，季度和阶段各自加总后逐行比较到分，万元汇总。药理支持费填写已包含在直接费用中的部分，无归属留空待核对。草稿、退回和已提交金额只在预算页及本页导出中出现。 |
| 审定 | 主任和副主任须有对应页面和编辑权限才能审定本科室。Admin 可在授权范围代填、退回和审定。退回必须写原因。审定同时更新申请、当年正式值、来源和历史。发起调整会保留已审定版本。出现版本冲突先核对新值，再处理旧稿。 |
| 成本 | 维持全年和立项口径。同期只用已审定的季度拆分及匹配月份。科目明细示例表头为“项目代码,年月,科目编号,金额（元）”，数据行如“A001,2026-06,s100,90000”。一次提交同项目同月的全部明细，须与月度投入相等，只登记结构，不重复增加支出。 |
| 人效 | 固定明细仍只开放原八列，承接说明由原授权人填写。年度填报按科室独立保存。确认占用名额的经理、岗位和阶段后，预测页按在研配额减负荷计算。无在研的余量列待确认，其他阶段不折算。未完成目标取最后计划月，提前三个月预告，过期未完成不释放。调整配额只用于本次推演。 |
| 授权 | 原角色不会自动获得新菜单。Admin 为指定人员分配角色并显式勾选页面和必要的操作权限。副主任须限定已确认本科室。所长、董事长和项目管理在两个新页只读。项目管理可单独授权承接预测，其他角色还需人员效率权限。项目负责人仅可查看本人负责的项目。工程部和 IT 部不开放两个新增页。 |

### 初始化与回退

1. 核实旧目标批次和年度财务来源，停写并做数据库全备。按已确认批次指定初始年。混年或有歧义时提供 UTF-8 JSON 归属文件，例如 `{"旧目标行键A":2025,"旧目标行键B":2026}`。归属依据由业务确认，不能只凭计划日或完成日判断。
2. 运行 `python scripts/rd_year.py 2026 --actor 操作人 --assignments mapping.json`，只读预检。核对行键、归属、冲突、支出差异、已明确金额和全所预算。无例外文件时可省略 `--assignments mapping.json`。有错误或金额差异未解释时停止。保存预检结果。
3. 业务确认后，使用相同参数追加 `--confirm 预检token`。旧行保留行键，年度财务、申请、明细和人效写入现有底单存储的独立数据集。初始化保存切换前快照并返回切换后指纹。失败整笔回滚。复核当年和相邻年、项目预算、机动余额及历史月报，最后按授权开启新页面。
4. 切换后尚无新数据或副主任授权变动时，可执行 `python scripts/rd_year.py 2026 --actor 操作人 --mode rollback --confirm 切换后指纹`，核对数据后回退应用包。若指纹变化则禁止直接回退，先备份新增业务、在隔离库演练全备恢复和增量核对，另行确认切换。仅恢复最近一次指定年目标导入时先用 `--mode goals` 预览，再用预览指纹确认。保留操作日志、备份和历史。
5. 验证 HTML 仅在开发机生成。项目根目录运行 `python -X utf8 05-驾驶舱/board/scripts/build_rd_preview.py`，输入为前端执行 `npm.cmd run build -- --outDir ../../output/integrate-rd-dashboard-v13/candidate` 生成的候选包。离线文件的模拟身份和数据不进入正式前端构建。
