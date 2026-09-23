# 项目管理驾驶舱（新版）

V6 看板的服务端版本：钉钉登录、宜搭管权限、MySQL 管底单、单容器部署。
设计与分期见 [openspec/references/design/V6驾驶舱后端改造方案.md](openspec/references/design/V6驾驶舱后端改造方案.md)。

本文件在仓库根目录；下表及正文里的 `board/...` 一律相对 `05-驾驶舱/`。

## 行为契约看 spec，本文件看怎么用

系统「必须做到什么」以 [`openspec/specs/`](openspec/specs/) 下的 16 份 spec 为准，
它们是可校验的 Requirement / Scenario，改行为要先改 spec。
本文件保留 spec 不承载的部分：**为什么这么做**、实测数据、字段与接口清单、以及运维操作。
两边冲突时以 spec 为准。

| spec | 对应本文章节 |
|---|---|
| [`auth/dingtalk-sso`](openspec/specs/auth/dingtalk-sso/spec.md) | 钉钉身份如何对上宜搭里的人 |
| [`auth/permissions`](openspec/specs/auth/permissions/spec.md) | 宜搭权限表与钉钉身份 |
| [`auth/field-level-access`](openspec/specs/auth/field-level-access/spec.md) | 支出两列置灰 |
| [`board/visibility`](openspec/specs/board/visibility/spec.md) | 不挂项目号的那几张表也要收口；展示的数字一律现算 |
| [`board/payload`](openspec/specs/board/payload/spec.md) | 截止月跟着导入的数据走 |
| [`board/bridge`](openspec/specs/board/bridge/spec.md) | 桥接层怎么工作；后台重绘不能踩正开着的弹窗 |
| [`board/grid`](openspec/specs/board/grid/spec.md) | 删除一行 |
| [`datasets/registry`](openspec/specs/datasets/registry/spec.md) | 数据库表 |
| [`datasets/row-edit`](openspec/specs/datasets/row-edit/spec.md) | 一条记录只有一个当前值；并发：行版本号 |
| [`datasets/import`](openspec/specs/datasets/import/spec.md) | 导入怎么落库 |
| [`datasets/rollback`](openspec/specs/datasets/rollback/spec.md) | 装载底单；误导入之后怎么回退 |
| [`projects/lifecycle`](openspec/specs/projects/lifecycle/spec.md) | 新增与删除项目 |
| [`projects/derived-fields`](openspec/specs/projects/derived-fields/spec.md) | 月度支出：每月导当月投入，服务端加和 |
| [`projects/priority`](openspec/specs/projects/priority/spec.md) | 见 `openspec/references/history/版本迭代.md` 的 2026-09-22 批次 |
| [`km-ledger`](openspec/specs/km-ledger/spec.md) | 关键指标台账（V8） |
| [`ai/insight`](openspec/specs/ai/insight/spec.md) | AI：两条互不干扰的路 |

## 目录

| 路径 | 说明 |
|---|---|
| `board/config.py` | 环境变量装载 |
| `board/auth/permissions.py` | 读宜搭「FZ-权限配置表维护」→ 角色 + 权限位 + 可见范围 |
| `board/auth/session.py` | HMAC 签名的会话 Cookie（只存身份，不存权限结论） |
| `board/auth/dingtalk_sso.py` | authCode → 企业 userId（含 unionId 映射） |
| `board/auth/identity.py` | 登录人 → 看板 role / dept / person |
| `board/yida/client.py` | 宜搭 OpenAPI 客户端 |
| `board/ai/client.py` | 私有化大模型调用（**仅服务端**，前端拿不到模型地址）：`chat()` 一问一答、`stream_chat()` 流式 |
| `board/dingtalk/directory.py` | 钉钉部门路径 → 「化学研究X室」 |
| `board/data/datasets.py` | 13 张底单的定义、row_key 规则、字段值域，以及**按角色锁列**的 `ROLE_LOCKED_FIELDS` |
| `board/data/spend.py` | 月度投入 → 项目支出的服务端加和（纯计算，不碰库，方便单测） |
| `board/data/projects.py` | 新增 / 删除项目的纯逻辑：字段清洗、关联代码展开（拆分项目子代码的认领规则）；另有 `DERIVED_FROM_PROJECT`（派生列跟随规则）与 `SOURCE_CODE_ALIASES`（上游表代码 → 库内代码） |
| `board/data/visibility.py` | **服务端可见范围过滤**（数据隔离的唯一防线）：按项目裁剪 + `restrict_org_wide()` 收口无项目号的表 + `derive_totals()` 现算汇总 |
| `board/data/board_html.py` | 把底单注入看板的 `window.__DATA__` |
| `board/data/payload.py` | 组装首屏三件套：数据 + 行主键 + 行版本号，按可见范围过滤后交给前端 |
| `board/data/km.py` | 14 张关键指标台账的字段定义（与 V6 底单分开注册，见「关键指标台账」一节） |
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
| `board/scripts/normalize_enums.py` | 枚举列的存量值清洗 |
| `board/scripts/migrate_from_8765.py` | 旧端口那一版的数据迁移（一次性） |
| `board/scripts/render_probe*.js` | **整页装配探针**：真 board.html + 全部 bridge 文件，看页面真的渲染成什么、改一格真的往服务端发什么。抓的是单测的桩抓不到的那类问题（列名对不上、数据中心 HTML 结构变了接不进去） |
| `board/scripts/e2e_edit.py` | 编辑保存回写的端到端脚本 |
| `board/scripts/sync_derived_from_projects.py` | 派生列（owner/name/big/sub）对齐项目主数据。**不加参数就是体检**，列出所有漂移；加 `--commit` 才写 |
| `board/scripts/load_priority.py` | 导入《化学药物研究所研发优先顺序表》→ 项目优先度五列 |
| `board/scripts/load_deviation.py` | 导入《年度计划偏离分析及纠编措施落实进度表》→ 纠偏措施底单 |
| `board/scripts/migrate_node_keys.py` | 关键节点主键迁移：行序号 → `项目代码\|节点序号`（一次性） |
| `board/static/board.html` | **V6 看板副本**，业务代码一行未改 |
| `board/static/bridge-core.js` | **桥接层核心**：共享状态（`window.__PMB__`）、预载、拦截写入、权限覆盖、启动顺序表 |
| `board/static/bridge-ai.js` | AI 分析面板与 AI 助手抽屉 |
| `board/static/bridge-import.js` | 导入前校验、按主键增改、月度支出口径 |
| `board/static/bridge-projects.js` | 问题 / 风险删除按钮、数据中心的项目主数据管理 |
| `board/static/bridge-ui.js` | 显示层修补：文案、换行、置灰、筛选多选、科室排序、截止月、派生列跟随项目主数据 |
| `board/static/bridge-grid.js` | **底单详情页**（类 Excel 网格）：逐格改、攒着一次保存、新增与删除、导入导出 |
| `board/static/bridge-log.js` | 系统操作日志页 |
| `board/static/km.js` | 关键指标台账的页签与渲染（不改看板 HTML，往 `NAV` 塞页签 + 包 `render`） |
| `board/api/` | FastAPI 路由与页面 |

## 宜搭权限表与钉钉身份

权限的唯一来源是宜搭表单「FZ-权限配置表维护」`FORM-42361F205E6C4C0690367A1D374FE47CXA6L`：

| 中文标签 | fieldId | 组件 | 读取要点 |
|---|---|---|---|
| 被授权用户 | `employeeField_mt6o071d` | EmployeeField | **读 `employeeField_mt6o071d_id` 才是钉钉 userId**；基字段是「姓名(userId)」展示值 |
| 权限 | `checkboxField_mu296clj` | CheckboxField | 多选，8 个选项值就是权限位，**逐字匹配**，改一个字即静默失效 |
| 角色 | `radioField_mu296clk` | RadioField | 单选，6 个角色；角色是分组标签，权限位才是判据 |

一个人可能出现在多行，此时权限位取并集、角色按 `ROLE_PRIORITY` 取优先级最高的一个。
常量定义见 `board/auth/permissions.py`。

### 钉钉身份如何对上宜搭里的人

| 步 | 调用 | 说明 |
|---|---|---|
| 1 | `POST /v1.0/oauth2/userAccessToken` | authCode 换用户级 token |
| 2 | `GET /v1.0/contact/users/me` | 返回 `nick / unionId / openId`，**没有企业 userId** |
| 3 | `POST /v1.0/oauth2/accessToken` | 取应用级 token |
| 4 | `POST https://oapi.dingtalk.com/topapi/user/getbyunionid` | **关键一步**：unionId → 企业 userId |

> 第 2 步返回的 unionId/openId 与宜搭 EmployeeField 存的企业 userId **不是同一命名空间**，
> 不做第 4 步的映射权限永远匹配不上。兜底：`Principal.identifiers` 同时装企业 userId、unionId、openId，
> 判权限时求交集，任一命中即通过。

看板数据里的人是中文姓名（`owner: "杨琳"`），姓名取自权限表的展示值——钉钉里就是「张瑜1」这种带重名后缀的写法，
与看板数据同源。科室取自钉钉通讯录，由 `dingtalk/directory.py` 归一成「化学研究X室」再与看板 `depts` 对齐。

## 桥接层怎么工作

### 五个文件，一个共享面

桥接层原本是一个 2750 行的 `bridge.js`，自带 14 个编号分段。2026-09-18 按功能拆成五个：

| 文件 | 管什么 | 行数 |
|---|---|---|
| `bridge-core.js` | 共享状态、预载、拦截写入、权限覆盖、**启动顺序表** | ~470 |
| `bridge-ai.js` | AI 分析面板 + AI 助手抽屉 | ~860 |
| `bridge-import.js` | 导入校验、按主键增改、月度支出 | ~405 |
| `bridge-projects.js` | 删除问题 / 风险、项目主数据管理 | ~260 |
| `bridge-ui.js` | 显示层修补（文案、换行、置灰、筛选、排序、截止月） | ~850 |

**core 必须第一个加载**——它建 `window.__PMB__`，其余四个都从上面取共享状态，并把自己的启动函数挂回 `PMB.init`。清单在 `data/board_html.py` 的 `BRIDGE_SCRIPTS`。

两件容易踩的事：

* **启动顺序是承重的，而且不由 script 标签决定。** 各文件只负责注册，真正的调用顺序写在
  core 的 `INIT_ORDER` 里，与拆分前那张表逐字一致：`fixStaleHints` 必须早于
  `addProjectAdmin`（后者往 `pgData()` 追加的内容不该再过一遍文案清洗），
  `applyPermissions` 必须早于 `km.js` 的监听器，`render()` 必须最后。
  改这张表之前先想清楚谁包谁。
* **可变的共享状态必须挂在 `PMB` 上，不能各拿一份局部副本。** `holdOverride` 与
  `lastImport` 是 `bridge-import.js` 写、`bridge-core.js` 读的，用 `var` 各存一份
  就成了两个互不相干的变量——导入期间的 persist 扣不住，留档也拿不到原文。

`bridge.test.js` 按同样的顺序把五个文件拼起来丢进一个 vm 上下文，与浏览器等价；
`test_api.py` 有一条用例盯着两份清单别漂——漂了测试照样全绿，只是绿的那份不是线上跑的。

### 三层：预载 / 拦截 / 后置

看板所有持久化都走 localStorage，桥接层在不改看板代码的前提下把它接到后端：

| 阶段 | 时机 | 做什么 |
|---|---|---|
| 预载 | 看板脚本**之前** | 把服务端的状态/编辑/日志写进 localStorage，看板顶层的同步初始化直接读到正确数据；清掉本地残留的导入覆盖层 |
| 拦截 | 安装后持续 | 包装 `localStorage.setItem`，把写入按键分发到对应接口 |
| 后置 | `DOMContentLoaded` | 按宜搭权限位覆盖 `isAll/canEdit/canDirect`，角色选择器换成只读文本 |

localStorage 键与接口的对应：

| 键 | 接口 | 需要的权限位 |
|---|---|---|
| `pmc_edits_v4` | `POST /api/edits`（按行增量） | 填报任务 / 问题 |
| 新增行（下标越界） | `POST /api/rows` | 填报任务 / 问题 |
| `pmc_ov_<表>` | `PUT /api/datasets/<表>`（连同原始 CSV 留档） | 导入 / 导出底单 |
| 导出（`dl()`） | `POST /api/files` | 按文件名前缀：底单类走「导入 / 导出底单」，月报类走「导出月度报告」 |
| `pmc_directives` | `PUT /api/shared/directives` | 下达批示 |
| `pmc_state_v4` | `PUT /api/user-state` | 无（按人隔离） |
| `pmc_log` | `POST /api/log`（只补发新增条目） | 无（actor 由服务端认定） |

**操作日志按可见范围下发**，口径与项目一致：有「查看全部项目」看全所；科室主任看本科室的人
（按人员名册的姓名匹配，日志里存的就是姓名），再并上自己；项目负责人只看自己。
误导入这类事故要靠日志倒查是谁在什么时候动了哪张底单，只能看自己等于查不了。

身份展示一律按登录人改写，不看板把 `S.role` 当人名用：页头把「角色」二字换成登录人姓名
（紧跟其后的徽章已经写明角色，标签再写「角色」是重复的）；批示弹窗的「批示人」预填登录人姓名；
操作日志的「操作人」改写成登录人姓名，列标题也从「角色」改成「操作人」。

「批示人 / 反馈人」两个输入框一律锁成只读（`readOnly`）。这两个值会随批示记录落到
`board_shared_state`，能编辑就等于谁能手写谁署名。看板对「反馈人」只在角色是项目负责人时才预填，
其余角色是空，所以锁之前会先补上登录人；已经有值的是历史记录，保留原值不改写。

> `#btnDv` 的 `onclick` 是 `boot()` 按**函数值**绑的，只换 `window.dvModal` 改不到它，
> 包装完必须重新绑一次；`aiBox` 之类由 `render()` 按名字查全局的则不用。
> `feedback()` 三个入口（批示卡片按钮、两处历史表格的行点击）都是按名字查全局，直接换 `window.feedback` 即可。

**编辑一律按行增量提交**，不整表覆盖——否则并发编辑时后提交的人会用自己的快照抹掉别人刚写的其它行。
看板对 issues/risks 用数组下标做编辑键，而每个人看到的数组是裁剪过的，所以服务端会一并下发
`rowKeys` 映射表，由桥接层在下标与 row_key 之间换算。

### 写入的三道校验

每个写接口都独立校验**权限位**（这一条一直有），从第 13 期起再加两道：

| 校验 | 拦什么 | 失败码 |
|---|---|---|
| 可见范围 | 这一行在不在你看得见的集合里 | 403 |
| 字段白名单 | `EDITABLE_FIELDS`（`data/datasets.py`）——只收该底单的表单真会写的字段 | 422 |
| 引用完整性 | 问题 / 风险的 `code` 指向的项目在不在你可见范围内 | 403 |

可见集合直接复用 `build_board_payload()`，和页面下发的是同一份，**「看得见」与「改得了」
永远是同一个判定**，不会各算各的。算不出来时（数据库抖动）一律 503 拒绝，不放行。

> 修之前实测：以「科室主任·化学研究一室」身份 POST 改写化学研究二室的项目，
> 服务端回 `200 {"saved":1}` 并真的落库——**读有隔离，写完全没有**。
> 同一批探针还证实能塞进不存在的字段名、把 `totB` 写成字符串、改掉 `projects` 的 `code`
> （row_key 的来源，改了这条编辑下次加载就凭空消失）、往根本不存在的 row_key 建孤儿行。

主键与引用的区别要记住：`projects`/`goals` 的 `code` 是**主键**，建行时可写、建完锁死；
`issues`/`risks` 的 `code` 是**引用**（这条问题挂在哪个项目），随时可改，但不能指向看不见的项目，
留空则是全所级事项（与 V6 的 `fCode()` 语义一致）。

**新建项目是这三道校验都够不着的地方。** 行还不存在，可见范围无从判；`projects` 的 `code`
是主键，引用完整性那道直接跳过；字段白名单拦得住字段名，拦不住「谁能往全所项目池里塞行」。
剩下的就只有权限位——所以它单开一个接口、要的是「导入 / 导出底单」而不是「填报任务 / 问题」，
见下面的「新增与删除项目」。

**批示只能新增与回填，不能删除。** 它存的是整个数组、一次 PUT 覆盖全部，
发一个空数组就能把全所的批示历史清光；而看板里根本没有删除入口。
所以服务端钉死：只许变长，已有条目的「批示内容 + 日期」不许变，否则 409。

### 一条记录只有一个当前值

编辑直接改 `board_dataset_rows` 的 `payload`。数据库、`GET /api/datasets`、页面、
导出的 CSV 看到的是同一个值，没有第二个来源。

> 原来是两层：基线 `board_dataset_rows` + 覆盖层 `board_row_edits`，合并在浏览器里由
> 看板的 `applyEdits()` 做。不符合表单系统的常识——直接查底单表看到的是旧值，
> 整表导入只换基线、旧覆盖层会把导入的新值盖回去，「撤销本条修改」这种按钮也是它的产物。

| 位置 | 现在 |
|---|---|
| `board_dataset_rows.payload` | **当前值**，编辑直接落这里 |
| `board_row_history` | 每次改动的整行前后值 + 操作人（列名仍叫 `patch_before/after`） |
| `board_row_edits` | **历史遗留**，不再写。读取时仍会合并（兜底），每次编辑顺手清掉该行那条 |
| 页面下发的 `edits` | 恒为空——合并已在服务端做完，再发一份会被前端叠第二次 |

**自愈**：写入时把该行的残留覆盖层一并吸收进 payload 再删掉，所以老数据随编辑自然排空。
`scripts/merge_edits_into_rows.py` 可以一次性排干（默认预检，`--apply` 才写，写前存快照）。

### 并发：行版本号

`board_dataset_rows.version` 每次写入 +1。页面下发 `rowVersions`（与 `rowKeys` 同序），
提交编辑时带上「我读到这一行时它是第几版」，对不上就 **409**，前端提示并刷新。

不做这件事的后果很具体：两个人同时打开同一个项目的编辑弹窗，**各自提交的是整张表单**
（`saveProject()` 会把 26 个字段全写一遍），后保存的人会用自己那份过期快照
把前一个人的全部改动抹掉，双方都不知情。

实测：

```
甲、乙同时读到 version=1
甲先保存 -> {"name": "甲改的名字", "owner": "甲"} version = 2
乙后保存 -> 被拦下：已被其他人修改
乙刷新拿到 version=2 重填 -> 正常保存，甲的改动还在
```

### 月度支出：每月导当月投入，服务端加和

**2026-09-18 改的口径。**原来月度底单每行存的是累计数（`cum` 年度累计 / `tcum` 项目累计），
浏览器加载时跑 `applyMonthly()`，取当月那一行盖到项目的 `yrS` / `totS` 上——
**只改内存不落库**。于是直接查 `board_dataset_rows`、走 `/api/datasets`、AI 读到的
都还是 V6 交付时的 6 月数，跟页面上看到的对不上；导出项目主数据底单导的是内存里那份，
导出成本底单导的是库里那份，两个文件同一个项目不一样。

现在：

| | |
|---|---|
| 底单每行 | 某项目**某月的当月投入**（`code` + `ym` + `amt`），不是累计数 |
| 年度支出 `yrS` | Σ 本年度各月的 `amt` |
| 项目累计支出 `totS` | `pre`（期初，上年末的累计，从成本底单搬进项目主数据） + Σ 底单里的全部月份 |
| 立项预算使用率 `totR` | `totS / totB × 100` |
| 谁算 | 服务端 `data/spend.py`，导入月度底单或项目主数据时触发，**算完写回 `projects`** |
| 成本页顶上的 `meta` | 一起重算：`spendProj`（挂得上在管项目的）+ `nonProj`（挂不上的）= `spendAll`，`asOf` 取最新月份 |

为什么非要在服务端算：加和要看**全部**月度行。放在浏览器里算，一个科室主任只看得到
自己科室的项目，别的科室的钱在他那儿就等于不存在；而这个结果是要写回底单的。

`projects` 与 `monthly` 的项目代码对不齐的两种情况，都在 `spend.py` 里显式处理：

- 项目主数据把两个立项合成一个代码（`CR287/CA288`、`MT002-2/3`），月度底单按财务的成本
  代码分开记。`MERGED_CODES` 写死这两条——按 `/` 拆是不行的，`MT002-2/3` 的第二段不是完整代码。
  不摊的话这两个项目的支出永远是空的，页面上看就是「这个项目没花钱」。
- 月度底单里有、却挂不到任何项目上的代码（139 个，637.11 万，像已获批的老品种和
  `一所立项非引进` 这类归集科目）：算进 `meta.nonProj`，并在服务端日志里报出来
  （`board_spend_orphan_codes`）。这些钱不会出现在任何一张项目表上，静默丢掉比数字错更难发现。

一次性迁移：`scripts/migrate_monthly_to_amounts.py`。它用财务给的 `项目1-8月累计投入.xlsx`
重建月度行（每个代码两行：`2026-07` = 1-7 月合计的一笔补录，`2026-08` = 8 月投入），
把成本底单的 `pre` 搬进项目主数据，再重算落库。默认只看不写，加 `--commit` 才写，
写前自动存 monthly / projects 两份快照。

> `2026-07` 那行是「1-7 月合计」，没有更细的分月数据。以后真要导 7 月的当月数，
> 会按 `code+ym` 把它盖掉——导入前的「覆盖已有月份」确认就是拦这个的。

### 支出两列置灰：值是服务端算出来的

「年度支出」「项目累计支出」由上面那套加和写进底单，手填进去，下次导月度支出就被重算顶掉，
不报错也不提示。所以只要这个项目在月度底单里**有行**（合并代码按子代码判），这两格一律
置灰（`readOnly` + 灰底 + 标签旁注「按月度投入加和」）；一行都没有的项目（`AM059-A` 这种）
照旧能手填。

> 用 `readOnly` 不用 `disabled`：`saveProject()` 要读这一格的值，
> `disabled` 会让提交上去的那份表单缺这一列。

### 筛选多选与科室排序

项目进度 / 成本分析 / 人员效率三页的筛选下拉，V6 是单选 `<select>`：想看一室和二室合起来
的情况只能来回切。桥接层把这三页**整函数替换**（过滤条件、KPI 小字、清除筛选都写在函数体里，
包一层改不动），下拉换成勾选式多选：`S.f` 里科室 / 年度目标 / 大类 / 子类 / 项目阶段这几个键
从字符串变成数组，`''` 仍是「不过滤」，老状态里存的单值按一项兼容。科室沿用 V6 的子串匹配
语义，其余沿用精确匹配。「导出当前视图」走的 `viewRows()` 一起换，导出的行和页面看到的
一致。月度/季度/年度是视图切换不是筛选，保持原样；问题闭环页没在需求里，也没动。

多选控件是桥接层自绘的（`.msel` 按钮点开 `.mpop` 勾选面板）：勾一项就 `save()` + `render()`
一次，`MS_OPEN` 记着哪个面板开着、重画后撑回去；点到面板外面直接收起、不走 `render()`，
免得踩到正开着的弹窗。

科室排序：`D.depts` 的行序来自装载顺序（库里是 三室/一室/二室/四室/药理室），`sortDepts()`
在预载后按 化学研究一室→二室→三室→四室→药理室 排，兜底行（未分配·所级）垫底。
只动展示顺序不碰库——科室下拉、人员效率的科室表、编辑表单里的所属科室都吃这一份顺序。

### 截止月跟着导入的数据走

页头原来有个「截止」下拉，可以手动切月份。撤掉了：数据是按月累积的，看板该永远停在最新
那一个月，留着下拉只会有人切到旧月份忘了切回来，对着过期数据下判断。

现在月份由服务端算：`_latest_month()` 取月度累计支出底单里最大的 `ym`，随 `/api/board`
下发到 `B.defaultMonth`，桥接层预载时写进 `S.asOf`。**优先级是服务端的值压过个人状态**——
`state.asOf` 是上次会话存下来的旧月份，新数据导进来之后还沿用它，页面就一直显示旧口径。
月度底单里一行 `ym` 都没有时（还没导过），退回 `meta.asOf`。

左下角那行写的是**「财务数据截止 2026-08」**，不是「数据截止」：这个月份取自月度累计支出
底单，是财务口径；进度、问题、风险并不按它截止，写「数据截止」会被读成「整个看板只到这个月」。

页面上「截止 X」原来有五六处：页头下拉、左下角、人员/问题/数据中心三页的 KPI 小字。
月份只有一个值，重复报同一个日期是噪音，**只留左下角一处**，KPI 小字整块删掉
（`cleanHTML()` 里的 `ASOF_SUB`，同时包掉 `pgStaff`/`pgIssues`/`pgData` 三个页函数）。
甘特图上那句「截止 X」不动——那是红虚线的标注，图上的标尺。

数据中心那张卡原来写的是「截止 2026-06（成本）/ 2026-08（进度）」：V6 交付时成本只到 6 月，
所以两个口径分开报。月度支出导进来之后是同一个月了，这句话只会让人以为成本数据落后两个月。

### 成本底单下架

成本底单（`cost`，201 行）**页面上没有任何地方读它**——只有数据中心那张清单统计了一下行数。
它的四个金额列是从项目主数据现算的，导出时还要 `alignCost()` 再对齐一次才不会岔开。
现在月度支出的加和是服务端做的，这张表更没有存在的理由了。

下架方式：桥接层 `retireCostLedger()` 把它从 `IMPMAP` 里删掉（导入下拉是
`Object.keys(IMPMAP)` 生成的，跟着就没了），数据中心那张清单的行和那颗导出按钮是写死的
字符串，在 `cleanHTML()` 里按正则摘掉。

**库里那 201 行不动。**它唯一不可再生的字段是 `pre`（期初，上年末的项目累计，164 行有值）——
迁移脚本已经把它搬进项目主数据当项目累计支出的基线了，但原始行留着，
`board_files` 里也有 09-18 的全量导出留档。

### 删除一行

`DELETE /api/rows/{dataset}/{rowKey}?version=N`，**软删除**（置 `deleted_at`，所有读取带
`deleted_at IS NULL`）。留着行本身，是因为 `board_row_history` 的留痕和导出的历史文件
都还指向它，真删之后这些引用就断了。

这条路只管 `issues` / `risks`——它们是人在页面上建出来的，误建一条原本永远去不掉，
只能靠改描述遮盖。`goals` 来自整表导入，要去掉就重导底单，服务端也这么判（422）。
`projects` 走下面专门的那套。
入口是桥接层往问题 / 风险编辑弹窗里注入的「删除这条…」按钮，点了要二次确认。

### 新增与删除项目

入口在**底单详情页的网格**里（原先单挂在数据中心页的「项目主数据管理」一节，已并入网格），
权限位是**导入 / 导出底单**，没有这个权限位连这一节都不渲染。

选这个权限位不是因为它更严，而是因为**这个能力本来就在它手里**：导入走的是「按主键增改」，
文件里出现的新代码会直接 push 成新行——持有该权限的人导一份单行 CSV 一直都能建项目，
加个按钮不放大任何人的能力。反过来，挂到「填报任务 / 问题」上就是实打实的放开：
那个权限位科室主任和项目负责人都有，而新建项目没有第二道防线（见上一节）。

服务端另外要求**新项目必须落在自己的可见范围内**，判定直接复用 `project_predicate()`：
科室主任只能建本科室的，弹窗里科室那一格干脆锁死。

| 接口 | 做什么 |
|---|---|
| `POST /api/projects` | 只收 6 个字段（代码 / 名称 / 大类 / 科室 / 负责人 / 阶段），其余到项目总览双击补 |
| `GET /api/projects/impact?code=` | 删除预演，只读 |
| `DELETE /api/projects?code=` | 级联软删 |

**项目代码走查询参数，不走路径段。** 库里有 `CR287/CA288` 和 `MT002-2/3` 这两个带斜杠的代码，
放进路径里 `%2F` 会在路由之前被还原成分隔符，这两个项目永远命不中。

删除的级联范围：

| 存储 | 处理 |
|---|---|
| `board_dataset_rows` 的 `projects` | 软删，只认 `row_key == code` 精确匹配 |
| 同表的 `tasks` / `goals` / `nodes` / `issues` / `risks` | 按 `payload.code` 归属，软删 |
| `board_km_*` 14 张台账 | 按 `project_code` 归属，软删 |
| 同表的 `cost` / `monthly` | **不动**（见下） |
| `board_row_edits` | 删掉这些行的覆盖层 |
| `board_row_history` | 不动，且每删一行补一条 `patch_before` 快照 |

**财务底单不跟着删。** `cost` / `monthly` 是财务的账，看板不替财务销账：删了它全所年度支出会
跟着变小，而下次财务导月度底单这些行又原样回来，期间的数字对不上财务账。留下的行成为孤儿，
`refresh_project_spend()` 本来就会把孤儿报出来（当前库里已有 139 个这样的代码）。
确认框里会把「保留不动：月度累计支出 N 条」一并列出来。

**拆分项目的子代码要认领，但认领得有边界。** `CR287/CA288` 的台账是挂在 `CA288` 名下的
（`PROJECT_SPLITS`），不认领这些行就成了永远删不掉的孤儿。可是主数据里 `MT002-2/3` 与
`MT002-3` 是**并存的两个项目**（同名、同科室、同负责人），认领子代码会把后者的进度、目标、
节点一起删掉。所以 `related_codes()` 展开之后要减去其它在管项目的代码，而且这个「其它」
必须拿**全量项目**算——只拿可见范围内的算，别科室的同名子代码会被当成不存在而误删。

删除前会先调预演接口，把「一并移除 X 条、保留不动 Y 条」摊在确认框里。没有具体数字的
确认框等于没有确认框。全部是软删，`board_row_history` 里有每一行的改动前快照，
但**页面上没有恢复入口**，要找回只能从数据库捞。

删过的项目代码可以重新建：唯一键是 `(dataset, row_key)`、**不看 `deleted_at`**，
所以 `create_dataset_row()` 撞到软删过的同名行时走复活路径（改 payload、清 `deleted_at`、
顺手清掉它当年的覆盖层）。不这么做的话，删掉 P1 之后 P1 这个代码就永久不可用，
而用户只会看到「新增失败，请稍后重试」。

新增与删除之后都会调一次 `refresh_project_spend()`：新代码可能正好接上月度底单里
原本挂不上的孤儿行，删除则反过来，两边的 `spendProj` / `nonProj` 都要跟着挪。

删掉项目之后，「已明确到项目」的预算与年度目标计划数都会跟着变小——这两个数现在是
每次组装 payload 时按库里的行现算的，见「展示的数字一律现算，不读快照」。
只有 `yearBudget`（财务盘子）不动，因为没有任何底单能推出它。

### 后台重绘不能踩正开着的弹窗

看板 `render()` 的第一行是 `REG = {}`，而弹窗里每颗按钮的 `onclick` 都是 `fire('rNNN')`
——从 `REG` 取回调。所以**弹窗开着的时候 render 一次，弹窗上的「保存」「撤销本条修改」
就全成了哑巴**：`fire()` 取不到回调，静默什么都不做，连 toast 都不弹，用户以为存上了其实没有。

桥接层引入的 AI 读缓存是异步的，返回后要重绘面板，正好会撞上这个。所以重绘统一走 `repaint()`：
弹窗开着就先记账，等 `closeModal()` 时再补画。

**「撤销本项目修改」按钮已摘掉**。它紧挨着「保存」，字面像是撤销刚才那一次改动，
实际是 `delete EDITS.projects[code]` —— 把该项目**历史上所有**编辑一次清光再整页重载，
而且没有二次确认。年度目标弹窗的「撤销本条修改」**后来也一并摘掉**了——表单系统里没有
「退回我的全部修改」这个动作。摘法：`bridge-ui.js` 的 `DROP_BUTTONS` 登记按钮文字，在 `modal()` 出口按文字摘掉——
看板这些按钮既没 id 也没类名，`onclick` 又是每次都变的 `fire('rNNN')`。
有用例盯着这些文字在 `board.html` 里还存不存在，换新版副本时会先红。

**「恢复内置数据」整颗摘掉**，对所有角色都不再出现（同在 `DROP_BUTTONS` 里）。
它原本会清掉全部导入覆盖层和编辑再整页重载——那是单机版的语义，数据在浏览器里。
服务端版数据在库里、所有人共用，这个动作做不到也不该做。误导入走 `restore_snapshot.py`
的快照，改错几行直接在页面上改回来。

`window.resetImport` 仍然被替换成一个说明框：按钮没了，但控制台、以后换新版看板副本
都可能再摸到这个函数，得让它不去清浏览器里的东西。

> `board/static/board.html` 是 `assets/项目管理驾驶舱_V6.html` 的副本。换新版看板时重新复制一份即可，
> 服务端只认 `window.__DATA__=` 这一个注入点，不依赖其它结构。

### 不挂项目号的那几张表也要收口

`filter_datasets()` 按可见项目裁剪，靠的是行上的 `code`。`depts` / `people` / `achieve` / `meta`
上没有 `code`，裁不到，原样下发就等于把全所名册、各科室编制、全所预算盘子发给只该看本科室的人。
`restrict_org_wide()` 补这一刀（`scope == all` 时什么都不做）：

| 表 | 科室主任拿到什么 |
|---|---|
| `depts` | 只有本科室那一行。`deptList()` 靠它渲染筛选下拉，所以三个页面的「科室」下拉也跟着只剩本科室 |
| `people` | 本科室的人 ∪ **可见项目团队里的外室成员**。后者的名字本来就在 `projects[].team` 里，不给他们的名册行只会让人员页的科室/岗位列空着 |
| `achieve` | `planN` 按可见目标重算。看板的 `achieveNow()` 只从这张表取 `planN`，其余现算 |
| `meta` | 金额按可见项目重算：`yearBudget`/`namedBudget` = Σ`yrB`，`spendAll`/`spendProj` = Σ`yrS`；`otherBudget`（机动）与 `nonProj`（非项目归集）是所级池子，落不到科室头上，记 0；`directors` 只留本科室 |

> **踩到的实际后果**：`achieve.planN` 是全所计划数，配上本科室完成数算出来的达成率是混口径的。
> 化学研究一室的「完成发补(制剂)」原本显示 4/7 = 57.1%，实际应是 4/5 = **80.0%**——把科室业绩报低了。

前端的 `visProjects()` 之类只是二次过滤，**真正的隔离必须在服务端做完**；
`window.__DATA__` 是注入到页面里的，F12 一开就是全部。

### 展示的数字一律现算，不读快照

页面拿到的 `window.__DATA__` 整个来自数据库：`render_board()` 把模板里那一行赋值**整行替换**
成当前登录人可见的数据，看板 HTML 里原本内置的 287KB 种子已于 2026-09-18 清空。
localStorage 也不是数据源——桥接层 `preload()` 每次用服务端的值无条件覆盖页签、编辑、
日志、批示，并清掉本地残留的导入覆盖层。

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
| `directors` / `msName` / `subtypes` / `issueCats` / `generated` | 参照与枚举，不是指标 | 人工维护 |

> 修之前实测（2026-09-18）：库里 `namedBudget` = 9548.56，而当时 76 个在管项目的
> `Σ yrB` = 11919.63，**差 2371.07 万元**。那个数是首次装载时写死的快照，项目的年度预算
> 在页面上改了两个月，它一次都没跟着动。
>
> 更隐蔽的是口径分裂：`restrict_org_wide()` 一直在给「看不到全部项目」的人现算这两个数，
> 而它 `scope == all` 时第一行就 return——于是**科室主任看到的是现算值，所长看到的是存量值**。
> `achieve.planN` 是同一个毛病，只是当时还没漂（71 = 71）；项目删除会级联删年度目标，
> 不提出来现算的话，删一个项目全所的完成率分母不变、当场虚高。
>
> 现算之后：`namedBudget` 11919.63、`otherBudget` 5940.89、`yearBudget` 17860.52 不变，
> 成本页使用率仍是 60.9%。库里 `meta` 那两个存量值不再被读，但也没去清，留着不影响。

行上也有几列是「装载时算好存下来」的，逐个查过：

| 行字段 | 谁读 | 结论 |
|---|---|---|
| `projects.totR` 立项预算使用率 | 页面多处 | `refresh_project_spend()` 每次导入 / 项目增删都重算，实测 76 个项目 **0 个对不上** |
| `projects.teamN` 团队人数 | 科室钻取表 | `saveProject()` 保存时重算；整表导入不重算，靠导入的文件自带 |
| `projects.cr` 完成度 | **只有 AI 提示词** | 存量快照，**实测 12/76 对不上**（CA214 存 100 / 现算 0）。已改成调 `projStat()` 现算 |
| `projects.score` / `nodeN` / `yrBelong` | 无人读 | 死列，页面走 `projScore()` / 现算，留着不影响 |
| `achieve` 的 `rate` `onRate` `finN` `dataN` `unfinN` `lateN` `onN` | 无人读 | `achieveNow()` 只从这张表取 `planN` 与标签，其余七列全部现算 |

> `projects.cr` 那条是这次查出来最实的一个：页面表格与项目详情走的都是 `projStat(code)`
> （按当前 `goals` 现算），**只有喂给模型的明细段读的是行上的存量值**——于是模型会说
> 「CA214 完成率 100%」，而人在页面上看到的是 0%。项目删除会连带删年度目标，只会更歪。

`yearBudget` 是唯一一个没有维护入口的数——一年只变一次，目前直接改库。
项目侧不需要入口：`yrB` 在项目总览双击就能编辑，改完 `namedBudget` 下次打开页面自动跟着变。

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

**和 V6 的底单分开注册，不进 `DATASETS`**（`data/km.py`）。两点理由：

1. 那 13 张是整块注入 `window.__DATA__` 的，关键指标一律**按需拉取**——进哪个项目的哪个专项
   才发哪个请求。混在一起的话 `build_board_payload` 会把 191 行台账也塞进首屏。
2. 写入不走 `board_row_edits` 覆盖层。这些台账没有「导入底单 + 人工改几格」的二元结构，
   行本身就是数据，直接写 `board_dataset_rows.payload`，但仍逐次写 `board_row_history` 留痕。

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
**必须包 render**——看板 `render()` 里那句页面映射是硬编码的，新页签的 key 不在里面会直接抛
TypeError，只往 `NAV` 里 push 不够。

> 删项目时这 14 张台账跟着级联软删，见 `engine.delete_project_cascade`。

## AI：两条互不干扰的路

| 入口 | 是什么 | 接口 | 缓存 |
|---|---|---|---|
| 六个页签的「AI 分析结论」面板 | 系统替你把本页数据看一遍 | `GET /api/ai/analysis` 读、`POST /api/ai/analyze` 算 | 有，按页签 + 截止月 + 可见范围 |
| 页头右上角的「🤖 AI 助手」抽屉 | 你自己就全部可见数据提问 | `POST /api/ai/chat`（SSE 流式） | 无，同一个问题不会问第二遍 |

两者共用同一份可见数据，都只读、都不写业务数据、都不需要额外权限位（有任一查看权限即可）。

## AI 分析（面板）

六个页签各有一个「AI 分析结论」面板。**渲染面板本身从不调模型**——面板只读上次的结论，
没结论就先用本页规则引擎的结论兜底，并提示点「重新分析」。唯一会调模型的是那颗
「重新分析」按钮。看板每次 `render()` 都会走一遍 `aiBox()`（切页签、切筛选、切月份，
甚至一次双击编辑后的重绘都算），在那儿发起分析就等于「切一次页面算一次」，所以这条边界
必须由桥接层把住。

**模型调用一律走服务端**（`POST /api/ai/analyze`），前端只拿结论文本。看板原本是
浏览器直连模型服务，那条路走不通——内网模型服务不返回 `CORS` 头，浏览器 `fetch`
会被直接拦掉，所以面板永远只显示规则引擎的兜底文本。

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
| `GET /api/ai/analysis?page=&asOf=` | **只读**上次的结论，任何情况下都不调模型；没有就返回 `{content: null}` | 面板渲染（`bridge-ai.js` 的 `loadCached`） |
| `POST /api/ai/analyze` | 拼 prompt、调模型、写缓存；`refresh=false` 时先看缓存 | 只有「重新分析」按钮，恒带 `refresh=true` |

面板的六种状态都由此决定：读缓存中有结论→正文；还没结论→规则引擎兜底 + 「点右侧重新分析生成」；
模型报错→规则引擎兜底 + 「AI 分析暂不可用」；未识别页签→沿用看板原样。

所以底单改了、双击编辑了一行，进页面读到的仍是上次那份结论，不会重新调模型；
点「重新分析」才真的重算并覆盖同一个键。面板抬头标了「分析于 09-16 14:03」，
结论是哪天算的一眼能看出来。

两处细节值得记着：

- 面板切回同一页不会反复读缓存（读完在 `AI_STATE` 里记成 `none` / 清除）。缓存键里带 `asOf`，
  页头的月份下拉撤掉之后没人能手动切月，但**导入新一月的月度支出会让 `asOf` 跟着变**，
  旧月份的结论自然失效、重新算一份，不用手动清。
- 从缓存捞回来的正文要按看板 `runAI` 的同一口径格式化（`esc()` + 换行转 `<br>`）。
  这条路径绕过了 `runAI`，不格式化的话换行会塌成一段，模型输出里的尖括号还会被当标签渲染。

> 早先的键是 `sha256(模型名 + prompt)`。prompt 里带着本页数据，任何一处改动都会换一个键，
> 等于每次进页面都重算一遍；副作用是缓存行无上限地涨（换键时库里已经堆了 39 行死数据）。
> 现在的键是有限集合：6 个页签 × 月份 × 可见范围。

可见范围一律由服务端从会话认定（`board_identity`），**前端送什么都不参与键的计算**——
否则改个参数就能读到别人范围内的结论。这条有专门的测试用例。

### prompt 怎么拼（`bridge-ai.js`）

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

要点是规则引擎的**结论**，名单都被 `slice` 过——「9 个项目年度预算使用率超 100%：CA026、
LA114、FC181、SU083、PA023」只列了 5 个，模型把列出的 5 个当成了全部，产出的结论里
就把 9 说成 5（实测）。所以 prompt 里再接一段 `【明细】`，一行一条原始记录：

| 段 | 明细内容 | 实测行数 |
|---|---|---|
| 项目主数据 | 项目号\|名称\|科室\|负责人\|阶段\|**优先度**\|**排序类别**\|**大类**\|**子类**\|**申报市场**\|目标完成率%\|立项预算使用率%\|年度预算使用率% | 76 行 |
| 年度目标 | 项目号\|名称\|**优先度**\|科室\|负责人\|年度目标\|计划完成日\|实际完成日\|是否按期\|状态\|计入考核 | 96 行 |
| 问题闭环 | 项目号\|类别\|优先级\|责任人\|责任科室\|状态\|**提出月**\|目标闭环月\|**完成进度%**\|问题描述（截 45 字） | 50 行 |
| **纠偏措施** | 项目号\|延迟时间\|原因大类\|优化责任部门\|措施责任人\|预计完成\|落实进度%\|落实情况 | 21 行 |
| **进度计划** | 项目号\|里程碑\|工作内容\|责任人\|原计划完成\|最新计划完成\|完成时间\|是否按期\|状态\|推迟原因 | 134 行 |
| **关键节点** | 项目号\|序号\|关键节点\|计划开始\|计划完成\|状态\|节点预算\|节点累计支出 | 265 行 |
| 风险预警 | 项目号\|风险类型\|等级\|概率%\|影响\|责任人\|科室\|处置状态\|说明（截 30 字） | 31 行 |
| 人员效率 | 科室表（科室\|人数\|主任）+ 人员表（姓名\|科室\|岗位\|计入人效分母） | 约 154 行 |

六个分析面板各取其中一段；对话抽屉按上表顺序尽量都带（额度不够时后面的段整段跳过，
所以顺序就是优先级）。加粗的列是 2026-09-22 补进去的。

明细有两条硬约束：

1. **必须走看板的可见范围函数**（`visProjects()` / `visGoals()` / `visIssues()` / `visRisks()` /
   `visTasks()` / `visNodes()` / `visDeviation()`），不能直接读 `D.projects`。科室主任、项目负责人的
   可见集合是这几个函数过滤出来的，读原始数组等于把全所数据塞进 prompt。
   人员页还要再按科室主任的本科室过滤一次（看板人员页就是这么做的）。

   **取不到就给空，不回退到原始数组。** 2026-09-22 实测：新加的纠偏 / 进度计划 / 关键节点
   三段还没配可见范围函数时，`pick()` 回退读了 `D.deviation`，科室主任的对话上下文里出现了
   别的科室的项目号。少给数据是遗漏，多给是越权，两者不对等。
2. **只取字段、拼行，不做任何聚合**。聚合是规则引擎的事，这里再算一遍就是两套口径，
   模型看到的数和用户看到的数会对不上。

明细按剩余额度给：服务端 `MAX_PROMPT_CHARS = 8000`，超了返回 **422 而不是截断**，整个面板
直接失败。所以先算已有段落 + 输出要求占多少，剩下的才给明细，按整行截断并注明
「（明细共 66 行，此处到第 62 行为止）」。实测六页 prompt 2,508–6,279 字。

对应地，输出要求里加了两条：数量一律以要点段的「N 个」为准、不要按名单长度改写；
需要完整名单去明细段查，明细是**用来点名的，不是用来抄的**。

效果（成本页）：模型从明细里挖出了要点没给的 NE284(94.4%)、AM161(93.4%)、PA280-A(90.4%)
这些预警项目和 31 个无预算项目的具体项目号，同时把「9 个项目年度超支」的数量说对了。

**模型不可用时**：徽章显示「规则引擎」（能拿到本页要点）或「AI 不可用」，面板直接展示本页
规则引擎结论，底下加一句说明。看板的 `runAI` 只在成功时 `render()`，失败不刷，面板会一直卡在
「分析中…」，所以桥接层在自己的 `catch` 里补了一次 `render()`。失败后不再自动重试
（`AI_STATE[key]` 记成 `failed`，`aiBox` 只在完全没有状态时才发起），要重试点「重新分析」。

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

安全边界：前端只送得出它本来就看得见的行，所以这条路没有新增数据出口；送假数据只骗到它自己。
服务端卡 `MAX_CONTEXT_CHARS = 60000`、问题 1000 字、历史 12 条，且历史只收 `user` / `assistant`
两种角色——不然可以靠历史塞一条 `system` 进去。

### 为什么不做 tool-calling

旧版（`04-数据处理代码`）是 3 轮只读工具取数。实测私有模型**确实支持** `tool_calls`，
但新版全量数据压成竖线明细才约 2 万字，而 `deepseek-v4.1-flash` 的 `max_model_len` 是
**1048576**——一次性把全量给它更简单，还省掉 3 轮往返和一整套工具参数白名单。

### 流式

模型服务支持 `stream: true`，实测**首块 0.10s**。一段完整回答要十几秒，等全好再显示会让人以为卡死。
两个细节：

- 流一旦开始就改不了 HTTP 状态码，所以模型中途断了只能补一条 `error` 事件；前端把已生成的部分留在
  气泡里，末尾缀一句「本次回答未完整生成」，**并且不把这半截答案写进历史**——带进下一轮模型会顺着错的往下说。
- 当前是 uvicorn 直接对外没有反代。响应里仍带了 `X-Accel-Buffering: no`，以后挂 nginx 时
  不会因为响应缓冲把流式变成「一次性吐完」。

回答用 markdown 渲染（小标题、要点、加粗、表格），一律 `createElement` + `textContent` 拼，
**不碰 `innerHTML`**——问题描述这类原始数据里带尖括号很常见，不该有机会变成标签。

### 两个实测踩过的坑

| 坑 | 说明 |
|---|---|
| **默认开着思考链** | DeepSeek-V4.1-Flash 默认是思考模型，同一条分析 12.6s、1700 多个 token 花在思考上。请求体里带 `chat_template_kwargs: {"thinking": false}` 后降到 2.1s；顶层写 `enable_thinking` 会被忽略 |
| **`max_tokens` 卡小了会拿到空正文** | 额度被思考吃光时 `content` 直接返回 `null`。看板的解析链里有 `\|\| JSON.stringify(j)` 兜底，`null` 会让它把整个响应体糊在面板上。服务端已把空正文当成错误抛出，不写缓存 |

### 调用台账：每次真调模型记一行

`board_ai_call_log` 记下每一次真打模型的调用。分析面板读缓存的那次**不记**——这张表按
「一次模型调用一行」看用量，把缓存命中算进去用量就虚高了。

关键是别再出现「模型没答完却记成成功」：流式的 token 数在末尾那个 `choices` 为空的块里，
而**流结束的依据是 `data: [DONE]`，不是连接读到 EOF**。连接被掐断时那个 `for` 循环也会
正常走完，早先没有这道判断，半截答案会一路当成完整回答返回、台账上还记一笔成功。
现在没等到 `[DONE]` 就抛 `stream_broken`，前端照常显示「本次回答未完整生成」。

**行在开始吐字之前就落下来**（`finished=0`），答完再回填。这不是保险起见：对话跑在
SSE 生成器里，客户端半路关掉页面时 Starlette 把生成器直接丢掉、**不会 `close()`**，
生成器里的 `finally` 根本不执行（实测，长短回答都一样）。等答完再写一整行，那条路径
上就等于什么都没记。现在断线的停在 `finished=0`，`WHERE finished = 0` 就是「发起过、
没收尾」的调用。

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

`system_prompt` 存全文是刻意的：光有问题看不出模型当时手上是哪份数据，倒查一次回答
必须连上下文一起看。代价是那 60KB 看板上下文（底单派生、按可见范围裁过）会原样落进
这张表，而台账本身不受可见范围约束——能查台账就等于能看到别人范围内的底单，**这张表
的查询权限要按底单本身的密级管**。

写台账失败只记一条 warning，不影响这次调用——模型答得出来才是主路径。

## 数据库表

库和账号取自 `.env` 的 `PM_MYSQL_*`。看板用下面 8 张公共 `board_*` 表，外加 14 张
`board_km_*` 关键指标台账表（一个专项一张，列由 `db/km_schema.py` 从 `data/km.py` 的字段
定义生成）。全部由 `db/engine.py` 的 `ensure_schema()` 幂等创建（`CREATE TABLE IF NOT EXISTS`
＋需要时显式补列；台账表走 `ensure_km_schema()` 的自动补列，后加的列不必手写 DDL），
所以部署账号得有建表权限。库里其余 `pipeline_*` / `v1_*` / `f7_*` 等表属于旧系统，看板不读不写。

| 表 | 存什么 | 谁在写 |
|---|---|---|
| `board_dataset_rows` | 13 张底单的**基线行**，全表一张，用 `dataset` 区分 | 只有首次装载和整表导入 |
| `board_row_edits` | 行编辑**覆盖层**，对应 V6 的 `EDITS` | 行内编辑（增量） |
| `board_row_history` | 每次编辑的改动前后值，只增不改 | 编辑时自动留痕 |
| `board_user_state` | 每人的页签 / 月份 / 筛选 | `PUT /api/user-state` |
| `board_action_log` | 填报操作日志 | `POST /api/log`（只补发新增条目） |
| `board_files` | 导入 / 导出原文、覆盖前快照 | 导入、导出、`restore_snapshot.py` |
| `board_shared_state` | 批示、AI 结论缓存这类全体共用的小块状态 | 批示、AI 分析 |
| `board_ai_call_log` | 每次模型调用的台账：谁、哪页、耗时、token、两条 prompt 与回答全文 | `/api/ai/analyze`、`/api/ai/chat` |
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
`row_key` 规则在 `data/datasets.py`：`projects` 用 `code`，`goals` 用 `code|srcGoal`，
`depts` 用 `dept`，其余没有业务主键的按行序号（`#0`、`#7`）；导入时若同一份数据里出现重复键，
第二个起补 `#1`、`#2` 后缀。

**`board_row_edits`** — 行编辑覆盖层。每人看到的是「基线 + 覆盖层」，基线不动。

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
CSV→xlsx 转换失败只记日志、不影响原文留档——原文才是可回溯的依据。
读取时 `GET /api/files` 只列元数据不下发正文，下载走 `GET /api/files/{id}`（默认 xlsx，
`?fmt=csv` 取原文）；带 `owner` 过滤时，别人创建的留档一律当作不存在。

**`board_shared_state`** — 全体共用的小块状态，`k` 为主键（varchar(64)）。目前两个键：

| `k` | 内容 |
|---|---|
| `directives` | 批示记录数组。**全所共用一份**，下发时按当前登录人的可见范围过滤 |
| `ai-<32 位摘要>` | AI 分析结论，键 = `sha256(模型名 + prompt)` 前 32 位。prompt 由看板按登录人可见的数据生成，可见范围不同的人不会串用同一份结论 |

**`board_ai_call_log`** — 模型调用台账，只增不改，结构见上面的「调用台账」小节。

### 成本底单与项目主数据的双份金额（已作废）

`projects` 和 `cost` 曾经各存一份同一个项目的四个金额，靠 `scripts/sync_cost_from_projects.py`
一次性补齐、再靠导出时 `alignCost()` 每次对齐。成本底单下架之后这条线整条撤掉：
金额只有项目主数据一份，由月度投入加和得出。脚本留着备查，但不该再跑。

### 三条不能破的约定

1. **写基线一律带版本号或行锁**。这一条曾经是「基线只有整表导入才动、日常编辑走覆盖层」，
   现在不成立了：编辑直接改 `payload`，新增 / 删除项目也直接写基线。并发改靠 `version`
   比对（对不上 409）与 `FOR UPDATE`，不再靠「基线不动」。覆盖层只剩兜底作用，正常是空的。
2. **展示的数字从行现算，不从快照读**。能由底单行推出来的汇总一律现算
   （`derive_totals()`），`meta` 里存着的同名字段只当历史遗留。唯一的例外是
   `yearBudget`——财务给的盘子，没有任何一张表能推出它。
3. **`row_index` 决定下发顺序**。V6 对 `issues` / `risks` 用数组下标做编辑键，服务端下发时
   按 `(dataset, row_index)` 排序，并由桥接层用 `rowKeys` 映射表在下面与 `row_key` 之间换算。
   顺序变了，编辑就会写到别的行上。

## 装载底单

首次部署时把一份完整的底单模板灌进 MySQL。

> 看板 HTML 里原来自带的那份内置数据**已于 2026-09-18 清空**，现在模板要用
> `restore_snapshot.py` 导出的快照。模板里没有种子时脚本会直接报错并指路，不会写半套。
> 装载还有一道守卫：模板里某张表是空的而库里有行，在写第一张表之前就整体中止。

```bash
cd board
python scripts/load_board_data.py            # 预检，不写库
python scripts/load_board_data.py --apply    # 实际装载，写完回读核对行数
```

装载是「先删该 dataset 再整表写入」的单事务操作，重复执行是幂等的。

## 本地运行

```bash
cd board
BOARD_AUTH_ENABLED=false BOARD_SESSION_SECRET=dev \
  python -m uvicorn api.main:app --host 127.0.0.1 --port 8123
```

`BOARD_AUTH_ENABLED=false` 会跳过钉钉登录并以全权限的「本地开发」身份运行，**仅限本地**。
真实登录需要在项目根 `.env` 中配置钉钉与宜搭凭据，见 `.env.example`。

## 测试

```bash
cd board && python -m pytest tests/ -q      # 服务端用例
cd board && node tests/bridge.test.js       # 桥接层用例（需要 node）
```

测试不触达钉钉、宜搭或 MySQL；若某个用例耗时明显变长或返回真实人数，说明打桩失效了。

## 部署

```bash
# 服务器上，仓库根目录已配好 .env 后：
05-驾驶舱/deploy.sh

# 首次部署还要装载底单（把看板内置数据灌进 MySQL）：
cd 05-驾驶舱 && docker compose --env-file ../.env run --rm board-web python scripts/load_board_data.py --apply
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

数据库账号需要建表权限（首次会 `CREATE TABLE` 8 张 `board_*` 表，之后每次部署只做幂等加列）。
权限不足时 `deploy.sh` 的第 4 步会直接报错停下，不会带着半套表继续启动。

## 接口

| 路径 | 说明 | 需要的权限位 |
|---|---|---|
| `GET /` | 未登录→登录壳页；无权限→403 页；已授权→注入数据与桥接层的 V6 看板 | 任一查看权限 |
| `GET /whoami` | 权限自检页，排查权限问题用 | 同上 |
| `GET /api/bootstrap` | 当前登录人的角色、权限位、可见范围 | 同上 |
| `GET /api/datasets` | 底单数据，已按可见范围过滤 | 同上 |
| `GET /api/permissions/summary` | 按角色汇总的授权总览，核对宜搭配置用 | 同上 |
| `POST /api/edits` | 行编辑（增量，patch 为空表示撤销） | 填报任务 / 问题 |
| `POST /api/rows` | 新增一行底单 | 填报任务 / 问题 |
| `PUT /api/datasets/{name}` | 整表导入（覆盖前自动存快照） | 导入 / 导出底单 |
| `DELETE /api/rows/{dataset}/{rowKey}` | 软删除一行（仅 issues / risks） | 填报任务 / 问题 |
| `POST /api/projects` | 新建项目：代码查重，且必须落在自己的可见范围内 | 导入 / 导出底单 |
| `GET /api/projects/impact?code=` | 删除预演，只读；确认框上的数字来自它 | 导入 / 导出底单 |
| `DELETE /api/projects?code=` | 删除项目，级联软删关联底单与台账 | 导入 / 导出底单 |
| `POST /api/files` | 导出留档 | 按 category |
| `GET /api/files`、`GET /api/files/{id}` | 留档列表与下载（默认 xlsx，`?fmt=csv` 取原文） | 导入 / 导出底单 |
| `PUT /api/shared/directives` | 批示 | 下达批示 |
| `POST /api/import/xlsx` | 编辑/导出 | .xlsx → CSV 文本，交回前端走原来那条导入管线（浏览器解不了 zip） |
| `GET /api/ai/analysis` | 只读上次的 AI 结论，**不调模型**（面板渲染走这条） | 任一查看权限 |
| `POST /api/ai/analyze` | AI 分析（服务端代调模型，结果带缓存），只有「重新分析」会打 | 任一查看权限 |
| `POST /api/ai/chat` | AI 助手对话，SSE 流式，不缓存 | 任一查看权限 |
| `PUT /api/user-state` | 个人页面状态 | 无（按人隔离） |
| `POST /api/log` | 操作日志 | 无（actor 取自会话） |
| `GET /auth/dingtalk/start`、`/callback`、`POST /auth/dingtalk/login`、`POST /auth/logout` | 钉钉登录 | — |
| `GET /healthz`、`/readyz` | 探针 | 无需登录 |

## 导入怎么落库

### 导入一律「按主键增改」，不会整表替换

看板原来的规则是 `if (cfg.id && missing.length) 合并 else 整表替换`——两个条件都满足才合并，
而 9 张底单里**只有项目主数据有主键**，所以其余 8 张永远整表替换。触发合并的还是「列不全」
而非「行少」，所以项目主数据导 3 行 21 列照样会清掉另外 72 个项目。实测：

| 场景 | 改之前 | 改之后 |
|---|---|---|
| 月度累计支出，导 3 行 | 214 → **3 行** | 214 → 按 `code+ym` 增改 |
| 项目主数据，导 3 行、21 列齐 | 75 → **3 行** | 75 → 按 `code` 增改 |
| 项目主数据，导 3 行、只给 2 列 | 按 code 合并 | 不变（看板原路） |

现在桥接层接管整表替换那条路，按各表的自然主键增改，**文件里没有的行原样保留**：

| 底单 | 主键 | 唯一性（实测） |
|---|---|---|
| projects | `code` | 75/75 |
| goals | `code+srcGoal` | 96/96 |
| tasks | `code+ms+work` | 134/134 |
| cost | `code` | 201/201 |
| depts | `dept` | 6/6 |
| people | 工号 | 148/148 |
| issues | `code+cat+desc` | 66/66 |
| risks | `code+type+desc` | 31/31 |
| monthly | `code+ym` | 214/214 |
| nodes | `code+seq` | 265/265 |
| deviation | `code` | 21/21 |

空值不覆盖已有值（与看板项目主数据那条合并路径同口径）。代价是**没法用导入把某一格清空**，
要清空请在页面上改。

### 还有两道校验



整表导入会覆盖整张底单，所以桥接层在放行前先看「这份 CSV 到底长得像哪张底单」：

| 情况 | 行为 |
|---|---|
| 别的底单**严格更像**这份 CSV | **拦死**，弹窗说明它更像哪一张、各对上几列 |
| 打平（同时像几张） | 放行——只改几列的部分导入很常见，由人来定 |
| 类型选对但**缺列** | 弹确认，点名缺哪几列，说明「缺的列导入后是空值，不会报错但相关功能不生效」 |

> 2026-09-17 的事故：把「月度累计支出底单」导进了「项目主数据底单」，
> 75 行项目主数据被 217 行月度数据整表覆盖。看板原本只在「一列都对不上」时才拦，
> 那份 CSV 对上了「项目代码」「项目累计支出」两列，于是放行。
> 现在同一份 CSV 会被拦下：`项目主数据底单 对上 2 / 21 列，月度累计支出底单 对上 3 / 4 列`。
>
> 另一个坑：`月份(YYYY-MM)` 是**字面量列名**，不是让你填真实月份的占位符。
> 那次有人把它改成了 `月份(2026-08)`，4 列只对上 3 列，`ym` 拿不到值——
> 导入「成功」但服务端加和时这些行挂不上任何月份，年度支出一点不涨。缺列确认就是为了堵这个。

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
