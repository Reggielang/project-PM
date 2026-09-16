# 项目管理驾驶舱（新版）

V6 看板的服务端版本：钉钉登录、宜搭管权限、MySQL 管底单、单容器部署。
设计与分期见 [../02-架构设计/V6驾驶舱后端改造方案.md](../02-架构设计/V6驾驶舱后端改造方案.md)。

## 目录

| 路径 | 说明 |
|---|---|
| `board/config.py` | 环境变量装载 |
| `board/auth/permissions.py` | 读宜搭「FZ-权限配置表维护」→ 角色 + 权限位 + 可见范围 |
| `board/auth/session.py` | HMAC 签名的会话 Cookie（只存身份，不存权限结论） |
| `board/auth/dingtalk_sso.py` | authCode → 企业 userId（含 unionId 映射） |
| `board/auth/identity.py` | 登录人 → 看板 role / dept / person |
| `board/yida/client.py` | 宜搭 OpenAPI 客户端 |
| `board/ai/client.py` | 私有化大模型调用（**仅服务端**，前端拿不到模型地址） |
| `board/dingtalk/directory.py` | 钉钉部门路径 → 「化学研究X室」 |
| `board/data/datasets.py` | 12 张底单的定义与 row_key 规则 |
| `board/data/visibility.py` | **服务端可见范围过滤**（数据隔离的唯一防线） |
| `board/data/board_html.py` | 把底单注入看板的 `window.__DATA__` |
| `board/db/engine.py` | MySQL 连接、建表与行读写 |
| `board/data/spreadsheet.py` | 留档的 CSV → xlsx 转换 |
| `board/scripts/load_board_data.py` | 一次性把看板内置数据装载进 MySQL |
| `board/scripts/restore_snapshot.py` | 从覆盖前快照回滚一张底单 |
| `board/static/board.html` | **V6 看板副本**，业务代码一行未改 |
| `board/static/bridge.js` | **桥接层**：预载服务端状态、拦截写入、按权限位覆盖看板函数 |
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

> `board/static/board.html` 是 `assets/项目管理驾驶舱_V6.html` 的副本。换新版看板时重新复制一份即可，
> 服务端只认 `window.__DATA__=` 这一个注入点，不依赖其它结构。

## AI 分析

六个页签各有一个「AI 分析结论」面板，打开页面就自动出结论，不需要点按钮。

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

结论按 `sha256(模型名 + prompt)` 缓存在 `board_shared_state`（键前缀 `ai-`）。
prompt 由看板按**当前登录人可见的数据**生成，所以可见范围不同的人不会串用同一份结论；
范围相同的人只算一次，第一个人等 2 秒左右，后面的人直接命中。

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
cd board && python -m pytest tests/ -q      # 服务端 104 个用例
cd board && node tests/bridge.test.js       # 桥接层 37 个用例（需要 node）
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
| `POST /api/ai/analyze` | AI 分析（服务端代调模型，结果带缓存） | 任一查看权限 |
| `PUT /api/user-state` | 个人页面状态 | 无（按人隔离） |
| `POST /api/log` | 操作日志 | 无（actor 取自会话） |
| `GET /auth/dingtalk/start`、`/callback`、`POST /auth/dingtalk/login`、`POST /auth/logout` | 钉钉登录 | — |
| `GET /healthz`、`/readyz` | 探针 | 无需登录 |

## 误导入之后怎么回退

整表导入会覆盖整张底单。服务端在覆盖前自动存一份快照（快照存不下就取消导入），回退用：

```bash
cd board
python scripts/restore_snapshot.py --list       # 列出可用快照
python scripts/restore_snapshot.py --id 4       # 预检
python scripts/restore_snapshot.py --id 4 --apply
```
