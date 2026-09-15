# 驾驶舱权限：宜搭权限表单 + 钉钉身份打通

面向新版 HTML 驾驶舱后端开发。记录当前（feature_aitalk 分支）已跑通的两条链路：**宜搭「后台推送人ID」表单怎么读写**、**钉钉登录身份怎么和表单里的人对上**。新版换 MySQL 做数据底单后，这两条链路可以原样搬走。

---

## 一、宜搭权限表单

### 1.0 两张表：现役 vs 新版

| 表单名 | formUuid | 角色 |
|---|---|---|
| 后台推送人ID | `FORM-83D030CFDE59496E92E0A916E2B5CF37NK7L` | **现役**。`dashboard` 行控制驾驶舱入口，另含 4 类推送/命令路由（1.1–1.6） |
| FZ-权限配置表维护 | `FORM-42361F205E6C4C0690367A1D374FE47CXA6L` | **新版权限源**，2026-09-15 指定，见 1.7 |

新表结构上是「被授权用户 + 权限(多选) + 角色(单选)」，已经比旧表的单一 `dashboard` 类型行前进一代，但**目前 0 条实例，选项值未定**。机器人推送/命令路由是否也一并迁过去，同样待定。

### 1.1 现役表：后台推送人ID — 表单坐标

| 项 | 值 | 位置 |
|---|---|---|
| 表单名 | 后台推送人ID | 宜搭 |
| formUuid | `FORM-83D030CFDE59496E92E0A916E2B5CF37NK7L` | [recipients.py:10](../dingtalk/recipients.py#L10) 硬编码 |
| 是否在 forms_def.py | **否** | `all_schema_summary.json` 只含 F1–F6/F8/F9，权限表单和 F7 都不在里面 |

> 注意：该表单不走 `yida/forms.py` 的 `TABLES` 抽象，UUID 和字段 ID 直接写死在 `dingtalk/recipients.py` 和 `scripts/sync_f7_recipient_routes.py` 两处。改表单要同步改这两个文件。

### 1.2 字段

| 业务含义 | 字段 ID | 类型 | 读取要点 |
|---|---|---|---|
| 推送人 | `employeeField_mt6o071d` | EmployeeField | **读 `employeeField_mt6o071d_id` 才是钉钉 userId**；基字段是展示姓名，发消息/比权限都不能用 |
| 项目 | `selectField_mt6s9n3w` | SelectField | 项目代码（如 `PA280-A`）；值可能是 `str` 或 `{"value": ...}`，用 `_value()` 归一 |
| 类型 | `radioField_mt6s9n3x` | RadioField | 路由开关，见下表 |

### 1.3 类型取值 = 权限语义

| 类型值 | 用途 | 项目字段 | 消费方 |
|---|---|---|---|
| `dashboard` | **驾驶舱页面访问权限** | 忽略（一行 = 授权一个人进驾驶舱） | `resolve_dashboard_user_ids()` |
| `AI-week-report` | 周报单聊推送名单 | 忽略 | `resolve_recipient_routes()` |
| `AI-month-report` | 月报单聊推送名单 | 忽略 | 同上 |
| `甘特图` | 甘特图图片推送名单 | **必填**，按项目分组 | 同上 |
| `导出F7` | 机器人 `导出F7` / `导出甘特图` 命令权限 | **必填**，按项目分组 | 同上 + `command_service.py` |

类型值做大小写不敏感比较的只有 `dashboard`（`casefold()`），其余是精确字符串匹配 —— 宜搭里选项值改一个字，路由就静默失效。

### 1.4 读取链路

```
config.py（APP_KEY/APP_SECRET/APP_TYPE/SYSTEM_TOKEN/USER_ID）
  → etl.build_client() → yida.client.YidaClient
    → client.fetch_all(FORM_UUID)          # POST /v1.0/yida/forms/instances/search，分页 100
      → recipients.resolve_dashboard_user_ids()   # 过 dashboard 行
      → recipients.resolve_recipient_routes()     # 过其余 4 类，返回 RecipientRoutes
```

API 细节（[yida/client.py](../yida/client.py)）：

| 项 | 内容 |
|---|---|
| token | `POST https://api.dingtalk.com/v1.0/oauth2/accessToken` body `{appKey, appSecret}` → `accessToken` |
| token 缓存 | `.dingtalk_token.json`（根目录，gitignore），按 `fetched_at + expireIn - 60s` 判过期 |
| 鉴权头 | `x-acs-dingtalk-access-token: <token>` |
| 查询 | `POST /v1.0/yida/forms/instances/search`，body 必带 `formUuid / appType / systemToken / userId / currentPage / pageSize` |
| 分页终止 | 返回条数 < pageSize |
| 重试 | 400/401 → 强刷 token 重试一次；429 → 退避重试；网络错误退避 3 次 |

**`DINGTALK_USER_ID` 是宜搭 API 的调用者上下文**（一个对该表单有权限的固定账号），跟"当前登录的人"没有任何关系。两者不要混。

### 1.5 写入要点（新版若要在 HTML 里维护权限表）

参考已跑通的实现：[sync_f7_recipient_routes.py:193-230](../scripts/sync_f7_recipient_routes.py#L193-L230)（默认 dry-run，`--apply` 才写）。

| 坑 | 做法 |
|---|---|
| `ignoreEmpty=false` 时批量更新接口会**清空未提交字段** | `update = dict(当前完整 formData)`，改完再整体 PUT，不能只提交要改的两个字段 |
| EmployeeField 写入格式 | 传 **userId 数组**；同时 `update.pop("employeeField_mt6o071d_id")` —— 展示名和 `_id` 由宜搭自动生成，提交显示文本会静默丢弃 |
| Select/Radio 写入 | 基字段和 `_id` 配对字段**都要写**同一个值 |
| PUT 返回 200 ≠ 写成功 | 必须 `fetch_inst()` 回读比对；本项目做法是首条回读失败立即抛错停止，避免批量静默覆盖 |
| 节流 | 每条 PUT 后 `sleep(0.4)` |

### 1.6 缓存

`DashboardPermissionChecker`（[dashboard/auth.py](../dashboard/auth.py)）持有一份 `frozenset[str]`，**TTL 60 秒**。宜搭改完权限最多 1 分钟生效。读表单失败抛 `DASHBOARD_PERMISSION_UNAVAILABLE` → HTTP 503（不是 403，避免宜搭抖动被误判成无权限）。

### 1.7 新版表：FZ-权限配置表维护

formUuid `FORM-42361F205E6C4C0690367A1D374FE47CXA6L`。以下字段由 `GET /v1.0/yida/forms/definitions/{appType}/{formUuid}` 实读（2026-09-15）：

| 中文标签 | fieldId | 组件类型 | 备注 |
|---|---|---|---|
| 被授权用户 | `employeeField_mt6o071d` | EmployeeField | **与旧表推送人字段 ID 完全相同**（表是从旧表复制的）。读 userId 仍取 `employeeField_mt6o071d_id` |
| 权限 | `checkboxField_mu296clj` | CheckboxField | 多选，值为数组；配对 `_id` 字段 |
| 角色 | `radioField_mu296clk` | RadioField | 单选 |

容器 `formContainer_mt6o05ea`，表内无其他字段（无项目字段）。

**两个 ID 相同的字段是坑**：`employeeField_mt6o071d` 在两张表里都存在，光看字段 ID 无法判断代码在读哪张表，务必通过 formUuid 常量区分，不要跨表复用解析函数时只传字段 ID。

#### 实现前必须先确定（当前读不出来）

| 待定项 | 现状 |
|---|---|
| 「权限」多选的选项值 | 表内 0 条实例，`fetch_definition` 不返回 options，**只能由人给出或先在宜搭填 1–2 条样例再读** |
| 「角色」单选的选项值 | 同上 |
| 权限 vs 角色的关系 | 是「角色决定默认权限、权限做覆盖」，还是两者独立取并集？判定逻辑完全不同 |
| 无项目字段 | 新表没有项目维度，意味着权限是全局的；若新版要按项目授权，需加字段或另建路由表 |
| 旧表是否退役 | 周报/月报/甘特图/导出F7 四类路由目前只在旧表；两表并存期要明确谁是驾驶舱入口的唯一判据，避免双写 |

选项值一旦定下并填入宜搭，就会成为代码里的精确匹配字符串（与旧表同样的失效风险，见 1.3 节末），改名等于静默断权限。

---

## 二、钉钉身份打通

两条独立通道，共用同一张权限表。

### 2.1 通道 A：浏览器 / H5 登录（驾驶舱用这条）

```
GET /pipeline
  ├─ 无 session → 返回登录壳页 render_pipeline_auth_page(clientId, corpId)
  │    ├─ 钉钉容器内：dingtalk.open.js → dd.requestAuthCode({clientId, corpId}) → authCode
  │    │                              → POST /auth/dingtalk/login {authCode}
  │    └─ 普通浏览器：GET /auth/dingtalk/start
  │                → 302 https://login.dingtalk.com/oauth2/auth
  │                   ?client_id&corpId&redirect_uri&response_type=code
  │                   &scope=openid corpid Contact.User.Read&state=<随机>&prompt=consent
  │                → 回调 GET /auth/dingtalk/callback?authCode&state
  ├─ 有 session 但无权限 → 403 + render_pipeline_denied_page
  └─ 有 session 且有权限 → 渲染页面，payload 带 viewer.{userId, displayName}
```

authCode 换身份（[DingTalkSSOClient.exchange_auth_code](../dashboard/auth.py)）：

| 步 | 调用 | 说明 |
|---|---|---|
| 1 | `POST /v1.0/oauth2/userAccessToken` `{clientId, clientSecret, code, grantType: authorization_code}` | 拿 **用户级** token |
| 2 | `GET /v1.0/contact/users/me` header `x-acs-dingtalk-access-token` | 返回 `nick / unionId / openId`，**没有企业 userId** |
| 3 | `POST /v1.0/oauth2/accessToken` `{appKey, appSecret}` | 拿 **应用级** token |
| 4 | `POST https://oapi.dingtalk.com/topapi/user/getbyunionid?access_token=…` `{unionid}` | **关键一步**：`unionId → result.userid`，这才是宜搭 EmployeeField 里存的那个 ID |

> **这是整条链路最容易踩的地方**：SSO 返回的 unionId/openId 和宜搭存的企业 userId 不是同一个命名空间，不做 getbyunionid 映射，权限永远匹配不上。
> 兜底设计：`DashboardPrincipal.identifiers` 同时装 `[企业userId, userId, unionId, openId]`，权限判定用 `set(identifiers) & allowed_ids` 求交集，任一命中即通过。

### 2.2 会话

| 项 | 值 |
|---|---|
| Cookie 名 | `pm_dashboard_session` |
| 结构 | `base64url(json).hmac_sha256_hex`，payload `{v:1, uid, name, ids[], iat, exp}` |
| 密钥 | `DASHBOARD_SESSION_SECRET`（未配置 → `DASHBOARD_SESSION_NOT_CONFIGURED` → 503） |
| 有效期 | `DASHBOARD_SESSION_MAX_AGE_SECONDS`，默认 8h |
| Cookie 属性 | `httponly` + `secure`(`DASHBOARD_SESSION_SECURE`) + `samesite=lax` + `path=/` |
| 校验 | `hmac.compare_digest`；任何畸形输入一律返回 `None`，不抛错 |
| OAuth state | 另一个 cookie `pm_dingtalk_sso_state`，5 分钟，回调用 `compare_digest` 比对，防 CSRF |

注意：**session cookie 里不存权限结论**，只存身份。每次请求都走一遍 `has_permission()`（读 60s 缓存），所以宜搭里删掉一个人，最迟 1 分钟后其 session 即失效。

### 2.3 鉴权挂载点

| 位置 | 函数 | 行为 |
|---|---|---|
| 页面 | [routes_pages.py `/pipeline`](../api/routes_pages.py) | 无 session → 登录页 200；有身份无权限 → 403 HTML |
| API | [deps.py `_require_dashboard_api_principal`](../api/deps.py) | 无 session → 401；无权限 → 403 `当前人员没有 dashboard 访问权限。` |
| 自查 | `GET /auth/me` | 返回 `{userId, displayName}`，前端判断登录态 |
| 登出 | `POST /auth/logout` | 只清 cookie，不回收钉钉 token |

错误码 → HTTP 映射在 `deps._auth_error_status()`：配置缺失 / 上游不可用 / 权限源不可用 → **503**，其余 → **401**，无权限 → **403**。

`DASHBOARD_AUTH_ENABLED=false` 时整条链路短路，返回固定身份 `local-development` —— **仅限本地开发**，生产必须 true。

### 2.4 通道 B：机器人单聊命令

| 项 | 内容 |
|---|---|
| 接入 | 钉钉 Stream 模式（`dingtalk_stream` SDK），[stream_bot.py](../dingtalk/stream_bot.py) |
| 发送人身份 | `incoming_message.sender_staff_id` → **直接就是企业 userId，不需要 unionId 映射** |
| 权限判定 | `resolve_recipient_routes().f7_export_recipient_user_ids_by_project[project_code]` 里有没有该 sender |
| 额外白名单 | `DINGTALK_F7_COMMAND_USER_IDS`（可选，逗号分隔，与项目权限取交集） |
| 权限源不可读 | 抛 `F7PermissionUnavailableError` → 回复"稍后重试"，**不放行** |
| 主动推送 | `POST /v1.0/robot/oToMessages/batchSend`，body `{robotCode, userIds[], msgKey, msgParam}` |

### 2.5 环境变量清单

| 变量 | 用途 | 必填 |
|---|---|---|
| `DINGTALK_APP_KEY` / `DINGTALK_APP_SECRET` | 宜搭 OpenAPI + 机器人 + SSO 应用凭据 | 是 |
| `DINGTALK_APP_TYPE` / `DINGTALK_SYSTEM_TOKEN` | 宜搭应用标识 | 是 |
| `DINGTALK_USER_ID` | 宜搭 API 调用者上下文（固定人） | 是 |
| `DINGTALK_CORP_ID` | SSO 授权必须带，否则 `openid` 授权在回调前就失败 | 是 |
| `DINGTALK_SSO_REDIRECT_URI` | 必须与钉钉开发者后台登录回调域**逐字一致** | 是 |
| `DINGTALK_SSO_APP_KEY` / `_SECRET` | 单独建 H5 应用时填；留空自动回落到上面的应用 | 否 |
| `DASHBOARD_SESSION_SECRET` | 会话签名密钥 | 是 |
| `DASHBOARD_SESSION_SECURE` | 生产 true（HTTPS） | 是 |
| `DASHBOARD_AUTH_ENABLED` | 生产 true | 是 |
| `DINGTALK_ROBOT_CODE` | 机器人单聊推送 | 机器人功能需要 |

---

## 三、新版（HTML 行内编辑 + MySQL 底单）复用结论

| 模块 | 新版处置 |
|---|---|
| `dashboard/auth.py`（SSO + session + PermissionChecker） | **原样复用**，不依赖任何业务数据 |
| `dingtalk/recipients.py` `resolve_dashboard_user_ids()` | **需改写**：换表（1.7）、换判定字段（从 `radioField_mt6s9n3x == dashboard` 改为读「权限/角色」），返回结构要从 `tuple[userId]` 扩成带权限位的映射。`_user_ids()` / `_value()` 两个归一化函数可原样留用 |
| `api/routes_auth.py` 四个路由 | **原样复用**（`/auth/dingtalk/callback` 里跳转的 `/pipeline` 改成新页面路径） |
| `api/deps.py` `_require_dashboard_api_principal` | **原样复用**，新版所有读写接口挂这个依赖 |
| 权限源表单 | 切到「FZ-权限配置表维护」`FORM-42361F...XA6L`（1.7）。旧表「后台推送人ID」是否保留机器人推送/命令路由，待定 |
| `DashboardPermissionChecker` | 骨架（60s TTL + 失败转 503）复用，`_load()` 换成读新表；`has_permission()` 要从布尔扩成返回权限集 |
| `yida/client.py` | 若新版底单完全迁到 MySQL，宜搭客户端只剩读权限表一个用途，可保留不动 |
| 数据底单读写 | 新建，走 MySQL；与权限链路无耦合 |

### 已知缺口（新版要做行内编辑，必须先定）

旧表只有 **"能不能进驾驶舱"** 一个粒度。新表（1.7）已经把「权限(多选) + 角色(单选)」两个维度建出来了，剩下的是口径问题：

| 问题 | 说明 |
|---|---|
| 「权限」多选放哪些项 | 至少要能区分：查看 / 单行编辑 / 导入 / 导出。导出 = 批量带走全量数据，建议独立成项而不是并进"编辑" |
| 「角色」单选放哪些项 | 若角色只是标签（管理员/负责人/成员）而判定仍看「权限」，要在代码里写死"角色不参与鉴权"，否则后人会误以为角色也是判据 |
| 两字段同时存在时谁说了算 | 角色→默认权限 + 权限字段覆盖，还是两者取并集？必须二选一并写进文档 |
| 行级授权 | 新表无项目字段，权限是全局的；若要"只能改自己负责的项目"，得加字段或在 MySQL 侧按 `principal.user_id` 匹配项目负责人 |
| 编辑审计 | MySQL 侧记录 `updated_by = principal.user_id`（企业 userId，与权限表同一命名空间，可直接落库） |

前三条不定，前端做完行内编辑后端会被迫临时拍板。定完请先在宜搭里填 1–2 条样例，代码侧才有实值可对照（选项值是精确匹配字符串，改名即静默断权限）。
