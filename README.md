# 项目管理驾驶舱（新版）

V6 看板的服务端版本：钉钉登录、宜搭管权限、MySQL 管底单、单容器部署。
设计与分期见 [02-架构设计/V6驾驶舱后端改造方案.md](02-架构设计/V6驾驶舱后端改造方案.md)。

本文件在仓库根目录；下表及正文里的 `board/...` 一律相对 `05-驾驶舱/`。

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
| `board/data/datasets.py` | 12 张底单的定义与 row_key 规则 |
| `board/data/visibility.py` | **服务端可见范围过滤**（数据隔离的唯一防线）：按项目裁剪 + `restrict_org_wide()` 收口无项目号的表 |
| `board/data/board_html.py` | 把底单注入看板的 `window.__DATA__` |
| `board/db/engine.py` | MySQL 连接、建表与行读写 |
| `board/data/spreadsheet.py` | 留档的 CSV → xlsx 转换 |
| `board/scripts/load_board_data.py` | 一次性把看板内置数据装载进 MySQL |
| `board/scripts/restore_snapshot.py` | 从覆盖前快照回滚一张底单 |
| `board/scripts/sync_cost_from_projects.py` | 把成本底单的金额列对齐到项目主数据底单 |
| `board/static/board.html` | **V6 看板副本**，业务代码一行未改 |
| `board/static/bridge.js` | **桥接层**：预载服务端状态、拦截写入、按权限位覆盖看板函数、AI 分析面板与 AI 助手抽屉 |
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

看板所有持久化都走 localStorage，`bridge.js` 在不改看板代码的前提下把它接到后端：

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

### 编辑之后，四个地方必须是同一个值

| 位置 | 怎么拿到编辑后的值 |
|---|---|
| 看板页面 | 桥接层把覆盖层预载进 `pmc_edits_v4`，看板自己的 `applyEdits()` 合并 |
| 导出的 CSV / 底单 | `csvForType()`、`expCsv()` 读的都是 `D[...]`，已经合并过 |
| `GET /api/datasets` | 服务端用 `build_merged_board_data()` 合并后再下发 |
| MySQL | 基线在 `board_dataset_rows`，**编辑在 `board_row_edits`**，两张表分开 |

最后一行是有意的：基线不动，「撤销本条修改」才能还原，整表导入也才有东西可回退。
代价是**直接查 `board_dataset_rows` 看不到编辑**——要一份「当前值」请走 `/api/datasets`
或用 `build_merged_board_data()`，别直接读基线表。

> 曾经的 bug：`/api/datasets` 只下发基线。页面上改完的值在接口里查不到，
> 同一条数据在看板上是新值、在接口里是旧值。现在合并后再下发，有用例盯着。

### 后台重绘不能踩正开着的弹窗

看板 `render()` 的第一行是 `REG = {}`，而弹窗里每颗按钮的 `onclick` 都是 `fire('rNNN')`
——从 `REG` 取回调。所以**弹窗开着的时候 render 一次，弹窗上的「保存」「撤销本条修改」
就全成了哑巴**：`fire()` 取不到回调，静默什么都不做，连 toast 都不弹，用户以为存上了其实没有。

桥接层引入的 AI 读缓存是异步的，返回后要重绘面板，正好会撞上这个。所以重绘统一走 `repaint()`：
弹窗开着就先记账，等 `closeModal()` 时再补画。

**「恢复内置数据」按钮只对管理员展示**（`BOOT.role === 'Admin'`）。底单已经在服务器上，
这个按钮对别人只剩下误导——点下去只会提示「数据已存放在服务器」，留着像个人人都能按的清库开关。
看板没给这颗按钮 id，所以桥接层在页函数 `pgData()` 的出口把这一段摘掉，而不是渲染完再扫 DOM；
同一行「导入」等按钮不受影响。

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
| `GET /api/ai/analysis?page=&asOf=` | **只读**上次的结论，任何情况下都不调模型；没有就返回 `{content: null}` | 面板渲染（`bridge.js` 的 `loadCached`） |
| `POST /api/ai/analyze` | 拼 prompt、调模型、写缓存；`refresh=false` 时先看缓存 | 只有「重新分析」按钮，恒带 `refresh=true` |

面板的六种状态都由此决定：读缓存中有结论→正文；还没结论→规则引擎兜底 + 「点右侧重新分析生成」；
模型报错→规则引擎兜底 + 「AI 分析暂不可用」；未识别页签→沿用看板原样。

所以底单改了、双击编辑了一行，进页面读到的仍是上次那份结论，不会重新调模型；
点「重新分析」才真的重算并覆盖同一个键。面板抬头标了「分析于 09-16 14:03」，
结论是哪天算的一眼能看出来。

两处细节值得记着：

- 面板切回同一页不会反复读缓存（读完在 `AI_STATE` 里记成 `none` / 清除），但**换截止月会重读**——
  缓存键里带 `asOf`，看板切月时也会把 `AICACHE` 清空，桥接层的状态得跟着一起清，
  否则新月份永远停在旧状态上。
- 从缓存捞回来的正文要按看板 `runAI` 的同一口径格式化（`esc()` + 换行转 `<br>`）。
  这条路径绕过了 `runAI`，不格式化的话换行会塌成一段，模型输出里的尖括号还会被当标签渲染。

> 早先的键是 `sha256(模型名 + prompt)`。prompt 里带着本页数据，任何一处改动都会换一个键，
> 等于每次进页面都重算一遍；副作用是缓存行无上限地涨（换键时库里已经堆了 39 行死数据）。
> 现在的键是有限集合：6 个页签 × 月份 × 可见范围。

可见范围一律由服务端从会话认定（`board_identity`），**前端送什么都不参与键的计算**——
否则改个参数就能读到别人范围内的结论。这条有专门的测试用例。

### prompt 怎么拼（`bridge.js` 第 4 节）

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
筛选条件一变两边一起变，也不存在两处取数逻辑对不上的问题。数据段限 4000 字符，超了截断并注明。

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

| 页 | 明细内容 | 实测行数 / 长度 |
|---|---|---|
| 总览 / 进度 / 成本 | 项目号\|名称\|科室\|负责人\|阶段\|目标完成率%\|立项预算使用率%\|年度预算使用率% | 75 行，约 4,000 字 |
| 问题闭环 | 项目号\|类别\|优先级\|责任人\|责任科室\|状态\|目标闭环月\|问题描述（截 45 字） | 66 行，约 5,300 字 |
| 风险预警 | 项目号\|风险类型\|等级\|概率%\|影响\|责任人\|科室\|处置状态\|说明（截 30 字） | 31 行，约 1,500 字 |
| 人员效率 | 科室表（科室\|人数\|主任）+ 人员表（姓名\|科室\|岗位\|计入人效分母） | 约 156 行 |

明细有两条硬约束：

1. **必须走看板的可见范围函数**（`visProjects()` / `visIssues()` / `visRisks()`），不能直接读
   `D.projects`。科室主任、项目负责人的可见集合是这几个函数过滤出来的，读原始数组等于
   把全所数据塞进 prompt。人员页还要再按科室主任的本科室过滤一次（看板人员页就是这么做的）。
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

## 数据库表

库和账号取自 `.env` 的 `PM_MYSQL_*`。看板只用下面 7 张 `board_*` 表，全部由 `db/engine.py`
的 `ensure_schema()` 在启动时幂等创建（`CREATE TABLE IF NOT EXISTS` + 需要时显式补列），
所以部署账号得有建表权限。库里其余 `pipeline_*` / `v1_*` / `f7_*` 等表属于旧系统，看板不读不写。

| 表 | 存什么 | 谁在写 |
|---|---|---|
| `board_dataset_rows` | 12 张底单的**基线行**，全表一张，用 `dataset` 区分 | 只有首次装载和整表导入 |
| `board_row_edits` | 行编辑**覆盖层**，对应 V6 的 `EDITS` | 行内编辑（增量） |
| `board_row_history` | 每次编辑的改动前后值，只增不改 | 编辑时自动留痕 |
| `board_user_state` | 每人的页签 / 月份 / 筛选 | `PUT /api/user-state` |
| `board_action_log` | 填报操作日志 | `POST /api/log`（只补发新增条目） |
| `board_files` | 导入 / 导出原文、覆盖前快照 | 导入、导出、`restore_snapshot.py` |
| `board_shared_state` | 批示、AI 结论缓存这类全体共用的小块状态 | 批示、AI 分析 |

### 各表结构

**`board_dataset_rows`** — 底单基线。看板全程只读它，唯一的写入口是整表导入
（`PUT /api/datasets/{name}`，先删该 `dataset` 再整表写入，单事务）和首次装载脚本。

| 列 | 类型 | 说明 |
|---|---|---|
| `dataset` | varchar(32) | 底单名：`projects` `tasks` `goals` `achieve` `cost` `depts` `people` `issues` `risks` `nodes` `directives` `monthly`，外加 `meta`（数据截止时间等看板元信息） |
| `row_key` | varchar(191) | 行主键，规则见下 |
| `row_index` | int | 导入顺序，**下发顺序靠它** |
| `payload` | json | 整行数据 |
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

### 成本底单的金额列以项目主数据为准

`projects`（项目主数据底单）和 `cost`（成本底单）都存了同一个项目的四个金额：
`totB` 立项总预算、`totS` 累计支出、`yrB` 年度预算、`yrS` 年度支出。两份源数据独立，
历史数据里成本底单这四列有缺口——14 个项目缺立项总预算、6 个缺年度预算，
导致「导出成本底单」和「导出项目主数据底单」同一个项目对不上。

**口径定为项目主数据为准**，落在两处：

| 位置 | 作用 |
|---|---|
| `scripts/sync_cost_from_projects.py` | 一次性把库里的缺口补齐。默认预检不写库，加 `--apply` 才写，写前自动存覆盖前快照 |
| `bridge.js` 的 `csvForType` 包装 | 导出成本底单时按项目代码再对齐一次 |

为什么两处都要：页面双击改预算改的是**编辑覆盖层**（只落 `D.projects`），
导入项目主数据底单换掉的也只有 `projects` 那张表，`cost` 都不会跟着动。
只补库数据，下一次编辑或导入就又岔开了；导出时对齐才是那条保证两边永远一致的。

两种行**不动**：

- 成本底单里项目主数据没有的成本代码（129 个，像 `CR287`、`MT002-1`、`HY-2003-X1`）原样保留——
  它们是财务按更细的口径记的成本行。
- 项目主数据独有的 3 个代码（`AM059-A`、`MT002-2/3`、`CR287/CA288`）**不往成本底单补行**。
  项目主数据把 `CR287/CA288`、`MT002-2/3` 合并成一个代码，成本底单里是拆开记的，
  补行会和已有的分行重复计数。

### 两条不能破的约定

1. **基线只有整表导入才动**。日常编辑、新增行都走覆盖层，这是并发不互相覆盖的前提。
2. **`row_index` 决定下发顺序**。V6 对 `issues` / `risks` 用数组下标做编辑键，服务端下发时
   按 `(dataset, row_index)` 排序，并由桥接层用 `rowKeys` 映射表在下面与 `row_key` 之间换算。
   顺序变了，编辑就会写到别的行上。

## 装载底单

看板 HTML 自带一份内置数据，首次部署时把它灌进 MySQL：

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
cd board && python -m pytest tests/ -q      # 服务端 125 个用例
cd board && node tests/bridge.test.js       # 桥接层 84 个用例（需要 node）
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

数据库账号需要建表权限（首次会 `CREATE TABLE` 7 张 `board_*` 表，之后每次部署只做幂等加列）。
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
| `POST /api/files` | 导出留档 | 按 category |
| `GET /api/files`、`GET /api/files/{id}` | 留档列表与下载（默认 xlsx，`?fmt=csv` 取原文） | 导入 / 导出底单 |
| `PUT /api/shared/directives` | 批示 | 下达批示 |
| `GET /api/ai/analysis` | 只读上次的 AI 结论，**不调模型**（面板渲染走这条） | 任一查看权限 |
| `POST /api/ai/analyze` | AI 分析（服务端代调模型，结果带缓存），只有「重新分析」会打 | 任一查看权限 |
| `POST /api/ai/chat` | AI 助手对话，SSE 流式，不缓存 | 任一查看权限 |
| `PUT /api/user-state` | 个人页面状态 | 无（按人隔离） |
| `POST /api/log` | 操作日志 | 无（actor 取自会话） |
| `GET /auth/dingtalk/start`、`/callback`、`POST /auth/dingtalk/login`、`POST /auth/logout` | 钉钉登录 | — |
| `GET /healthz`、`/readyz` | 探针 | 无需登录 |

## 误导入之后怎么回退

整表导入会覆盖整张底单。服务端在覆盖前自动存一份快照（快照存不下就取消导入）。
页面那颗「恢复内置数据」帮不上忙——它只对管理员展示，且只会提示数据在服务器上。回退用：

```bash
cd board
python scripts/restore_snapshot.py --list       # 列出可用快照
python scripts/restore_snapshot.py --id 4       # 预检
python scripts/restore_snapshot.py --id 4 --apply
```
