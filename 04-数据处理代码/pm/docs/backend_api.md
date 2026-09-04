# PM 大屏后端接口说明（Postman 版）

本文档中的示例全部按 Postman 的界面填写。

## 一、Postman 环境变量

在 Postman 创建一个 Environment，填写以下变量：

| 变量名 | 示例值 | 说明 |
| --- | --- | --- |
| `baseUrl` | `http://localhost:8000` | 后端服务地址；部署到服务器后改成服务器地址 |
| `apiKey` | `<PM_API_KEY>` | `.env` 中的 `PM_API_KEY` |
| `jobId` | 留空 | 运行创建任务接口后填写 |
| `reportId` | 留空 | 报告任务成功后填写 |
| `ganttJobId` | 留空 | 创建 F7 甘特图任务后填写 |
| `chartId` | 留空 | F7 甘特图任务成功后，从图片清单中填写 |
| `reportPushJobId` | 留空 | 创建“生成并推送报告”任务后填写 |
| `ganttPushJobId` | 留空 | 创建“生成并推送甘特图”任务后填写 |
| `deliveryRetryJobId` | 留空 | 创建钉钉失败投递重试任务后填写 |
| `f7ExportJobId` | 留空 | 创建指定项目 F7 Excel 导出任务后填写 |

后文 URL 中的 `{{baseUrl}}`、`{{apiKey}}`、`{{jobId}}`、`{{reportId}}`、`{{ganttJobId}}`、`{{chartId}}`、`{{f7ExportJobId}}` 都是 Postman 环境变量。

## 二、接口总览

| 方法 | 路径 | 请求体 | 鉴权 | 作用 |
| --- | --- | --- | --- | --- |
| GET | `/healthz` | 无 | 无 | 检查 API 进程是否存活 |
| GET | `/readyz` | 无 | 无 | 检查 API 配置和 MySQL 是否可用 |
| POST | `/api/v1/dashboard/refresh` | 无 | `X-API-Key` | 手动异步刷新宜搭数据、驾驶舱指标与研发管线快照（生产环境另有每小时定时刷新） |
| GET | `/pipeline` | 钉钉免登会话（`dashboard` 类型） | Cookie | 读取最新完整快照的研发管线动态看板；未登录先返回钉钉免登壳，无授权返回 403 |
| POST | `/pipeline/ai/stream` | 钉钉免登会话（`dashboard` 类型） | Cookie | 基于同一份已发布 Pipeline 快照的只读 SSE 分析；不写宜搭业务表 |
| POST | `/auth/dingtalk/login` | 无（请求体为一次性 H5 authCode） | Cookie | 用钉钉免登授权码换取当前人员身份，并在“后台推送人ID”中匹配 `dashboard` 类型 |
| GET | `/auth/me` | 钉钉免登会话（`dashboard` 类型） | Cookie | 返回当前登录人员，不返回钉钉访问令牌 |
| POST | `/auth/logout` | 无 | Cookie | 清除驾驶舱会话 Cookie |
| GET | `/api/v1/dashboard/snapshot/rows` | 无 | `X-API-Key` | 一次返回驾驶舱快照行，供宜搭自动化写入本地表 |
| POST | `/api/v1/reports` | JSON | `X-API-Key` | 先刷新数据，再生成报告 |
| GET | `/api/v1/jobs/{jobId}` | 无 | `X-API-Key` | 查询异步任务状态 |
| GET | `/api/v1/reports/{reportId}` | 无 | `X-API-Key` | 获取报告正文和钉钉载荷 |
| POST | `/api/v1/gantt-charts` | 可选 JSON | `X-API-Key` | 异步生成全部或指定 F7 项目甘特图 |
| GET | `/api/v1/gantt-charts/{ganttJobId}` | 无 | `X-API-Key` | 查询 F7 生成状态和图片清单 |
| GET | `/api/v1/gantt-charts/{ganttJobId}/images/{chartId}` | 无 | `X-API-Key` | 下载一张 PNG 甘特图 |
| POST | `/api/v1/f7/exports` | JSON：`projectCode` | `X-API-Key` | 只异步导出一个指定 F7 项目的固定格式 Excel；不支持全部 |
| GET | `/api/v1/f7/exports/{jobId}/file` | 无 | `X-API-Key` | F7 导出任务成功后下载 Excel |
| POST | `/api/v1/yida/f7-task-sync` | legacy JSON payload | `X-API-Key` | 已废弃，返回 `410 Gone`；F7/F8 由独立 `f7-sync` 服务定时对账 |
| POST | `/api/v1/yida/f7-task-sync/backfill` | JSON：`confirm=true` | `X-API-Key` | 受确认保护的全量回灌；与定时对账共用 MySQL 并发锁 |
| POST | `/api/v1/dingtalk/reports` | JSON | `X-API-Key` | 按 `period` 刷新、生成 AI 报告，并仅推送给对应周报/月报收件人 |
| POST | `/api/v1/dingtalk/gantt-charts` | 可选 JSON | `X-API-Key` | 生成 F7 甘特图，并仅推送给甘特图收件人 |
| GET | `/api/v1/dingtalk/deliveries/{jobId}` | 无 | `X-API-Key` | 查询一条钉钉投递任务的安全汇总状态 |
| POST | `/api/v1/dingtalk/deliveries/{jobId}/retry` | 无 | `X-API-Key` | 仅重试该任务中明确失败的投递行 |

除健康检查外，接口都建议配置 `Idempotency-Key` 请求头。自动化重试时使用同一个值，可以避免重复创建任务。

### 驾驶舱钉钉免登配置

驾驶舱使用企业内部 H5 应用的免登授权。现有“宜搭填表”应用的首页可以保持不变，不需要把首页改成驾驶舱：用户直接打开 `/pipeline` 后，可通过“普通浏览器使用钉钉登录”进入 OAuth 授权，回调地址固定为 `/auth/dingtalk/callback`。若希望在钉钉工作台单独显示“研发管线驾驶舱”图标，再新建一个 H5 应用，将它的首页指向 `/pipeline`；不要影响现有填表应用。生产环境使用 HTTPS；测试环境也可使用钉钉设备可访问的 HTTP 公网 IP（不能使用 `localhost`），并将 `DASHBOARD_SESSION_SECURE=false`。应用需在“权限管理 → 个人权限”开通 `Contact.User.Read`（通讯录个人信息读权限），并在应用权限中开通“成员信息读权限”（用于 unionId 转企业 userId）；浏览器 OAuth 的 scope 使用 `openid corpid Contact.User.Read`。前端通过钉钉容器获取一次性 `authCode`，后端调用钉钉用户令牌和用户信息接口，先将返回的 unionId 映射成企业 userId，再匹配宜搭“后台推送人ID”表中的 `radioField_mt6s9n3x=dashboard`。

部署环境需要增加：

```env
DINGTALK_CORP_ID=<企业 CorpId>
DINGTALK_SSO_API_BASE=https://api.dingtalk.com/v1.0
DINGTALK_SSO_APP_KEY=<可选：独立驾驶舱 H5 应用 AppKey>
DINGTALK_SSO_APP_SECRET=<可选：独立驾驶舱 H5 应用 AppSecret>
DASHBOARD_AUTH_ENABLED=true
DASHBOARD_SESSION_SECRET=<随机长字符串>
DASHBOARD_SESSION_MAX_AGE_SECONDS=28800
DASHBOARD_SESSION_SECURE=true
```

`DINGTALK_APP_KEY` 和 `DINGTALK_APP_SECRET` 仍用于现有宜搭/机器人后台接口；SSO 默认复用它们，也可以通过 `DINGTALK_SSO_APP_KEY`、`DINGTALK_SSO_APP_SECRET` 指向新建的独立驾驶舱 H5 应用。`DINGTALK_SSO_LEGACY_API_BASE` 默认是 `https://oapi.dingtalk.com`，用于把 SSO 返回的 unionId 转成宜搭人员字段使用的企业 userId。`DINGTALK_USER_ID` 仍只用于后台宜搭 API 上下文，不能作为当前驾驶舱访问人的身份。业务授权只需在“后台推送人ID”中选择人员、类型 `dashboard`，项目字段留空即可授予全驾驶舱访问权限。撤销时删除该行或修改类型。

## 三、接口请求示例

### 1. 检查 API 是否存活

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `GET` |
| URL | `{{baseUrl}}/healthz` |
| Authorization | `No Auth` |
| Headers | 无 |
| Body | `none` |

点击 **Send** 后，返回 `200`：

```json
{
  "status": "ok"
}
```

这个接口只检查 API 进程，不检查 MySQL。

### 2. 检查服务是否就绪

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `GET` |
| URL | `{{baseUrl}}/readyz` |
| Authorization | `No Auth` |
| Headers | 无 |
| Body | `none` |

点击 **Send** 后，返回 `200`：

```json
{
  "status": "ready"
}
```

`readyz` 会检查 `PM_API_KEY` 是否配置，以及 MySQL 是否可以连接。检查失败返回 `503`：

```json
{
  "detail": "Service is not ready."
}
```

### 3. 刷新宜搭数据

该接口不带请求体、不带业务参数，只创建一个刷新任务。真正的宜搭读取和数据库写入由 worker 异步执行。

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `POST` |
| URL | `{{baseUrl}}/api/v1/dashboard/refresh` |
| Authorization | `No Auth` |
| Body | `none` |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |
| `Idempotency-Key` | `dashboard-refresh-2026-08-20` | 否 |

点击 **Send** 后，返回 `202`：

```json
{
  "jobId": "6c3b8a2a-4f44-4d70-bf14-3d7c0c9b9e01",
  "status": "QUEUED"
}
```

除手动调用接口外，Compose 还会启动独立的 `dashboard-refresh` 定时服务。
该服务默认启动时执行一次，之后每小时执行一次同样的 `refresh_dashboard()`
逻辑；它仍读取宜搭 F1/F2/F3/F5 并将计算结果写入 MySQL，不占用 API 任务
worker。可在服务器 `.env` 中调整：

```dotenv
PM_DASHBOARD_REFRESH_INTERVAL_SECONDS=3600
PM_DASHBOARD_REFRESH_ON_START=true
```

查看定时刷新日志：

```text
docker compose logs -f dashboard-refresh
```

### 3.2 读取驾驶舱快照行

这个接口与刷新接口分开。宜搭自动化同步本地表时调用本接口，不要把
`POST /api/v1/dashboard/refresh` 的 `202 QUEUED` 响应当作驾驶舱数据。

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `GET` |
| URL | `{{baseUrl}}/api/v1/dashboard/snapshot/rows` |
| Authorization | `No Auth` |
| Body | `none` |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |

成功返回 `200`。`rows` 中每一项可按 `snapshotKey` 在宜搭本地快照表中更新或新增：

`servedAt` 是接口读取数据库的时间，不代表源宜搭表单最后修改时间；宜搭本地表可把
`snapshotTime` 保存下来用于标识本次同步批次。

```json
{
  "schemaVersion": 1,
  "servedAt": "2026-08-25T10:00:00+08:00",
  "rows": [
    {
      "snapshotKey": "kpi_overview:[1]:project_total",
      "snapshotTime": "2026-08-25T10:00:00+08:00",
      "dataset": "kpi_overview",
      "recordKey": "[1]",
      "metric": "project_total",
      "value": 139,
      "text": "139"
    }
  ]
}
```

把返回的 `jobId` 保存到 Postman 环境变量 `jobId`，后续使用任务查询接口。

#### 3.1 F1 项目主数据读取说明（后端内部服务）

F1 不是另一个供调用方直接访问的 HTTP 接口，而是本刷新任务在 worker 内部调用的宜搭数据源。调用方只需调用本节的刷新接口；后端读取 F1、F2、F3、F4、F5、F8、F9。原驾驶舱指标仍由 F1/F3 计算；研发管线动态看板额外把 F2 最新更新、F5 管线类型以及 F8/F9 跟进记录写入 MySQL 快照。

| 项目 | 内容 |
| --- | --- |
| 宜搭表单 | F1 项目主数据表 |
| 表单 UUID | `FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1` |
| 调用位置 | `dashboard/service.py` → `etl.fetch_df(client, "F1")` |
| 访问方式 | worker 通过 `yida/client.py` 分页读取宜搭 OpenAPI |
| 写入方向 | 只读 F1；不会通过刷新接口修改宜搭 F1 数据 |
| 主要输入字段 | 项目代码、项目名称、项目类型、产品类别、`制剂项目阶段`、`原料药项目阶段`、总体进度目标、项目负责人、项目负责科室、工艺人员、质量人员、药理人员、立项/年度预算 |
| 部门口径 | 项目负责科室仍按宜搭 `DepartmentSelectField` 展示；人员所属科室按 F1 EmployeeField 的 `*_id` 调钉钉通讯录，以部门路径提取“化学研究X室”，两者不混用 |
| 人员计算口径 | 工艺人员、质量人员、药理人员按 `userid` 跨角色去重；每次刷新按 `userid` 查询钉钉通讯录并写入 `pipeline_person_snapshots`，所属科室从该快照读取。项目负责人额外保存 `owner_user_id` 和 `owner_department_name`，用于项目台账/详情 |
| 处理结果 | 与 F3 预算使用数据合并，计算 KPI、制剂/原料药阶段分布、年度目标、滞后、科室负荷、成本及预警等指标表；同时生成 Pipeline 项目、节点、年度预算、人员和跟进快照 |

刷新任务现在会按同一个 `sync_id` 将 F1、F2、F3、F4、F5、F8、F9 的完整宜搭实例保存到 `yida_raw_snapshots`，同时生成展示所需的最小化研发管线快照。原始归档仅供服务端追溯和重算，不通过浏览器接口直接返回；若需更新科室、预算、阶段或进度目标等 F1 数据，应在宜搭 F1 表单中维护，再调用本节刷新接口。

#### 3.1.1 研发管线动态看板

在刷新任务成功后，内网打开：

```text
GET {{baseUrl}}/pipeline
```

该页面不需要也不能在浏览器中配置 `X-API-Key`。它只读取 MySQL 的最新 `PUBLISHED` 快照。组合总览页顶部展示核心指标，下方左侧依次展示高风险项目和项目明细，右侧展示成本健康度、类型预算和数据质量；成本分析页集中展示预警指标卡、成本指标和年度预算使用；项目进度页分别展示制剂与原料药/辅料的 F1 当前阶段条形统计及计划节点看板；人员负载页包含阶段投入人员。项目行、风险项目和阶段统计均支持点击联动查看详情。

项目状态口径：普通制剂只读取 F1 `制剂项目阶段`；API、原料药、辅料只读取 F1 `原料药项目阶段`。两套状态不合并，也不使用 F5 或旧的通用 `项目阶段` 作为回退。原料药/辅料阶段为空时显示“原料药项目阶段未配置”，并在数据质量提示中计数。

页面通过钉钉免登会话校验驾驶舱权限；批示意见通过 `POST /api/v1/pipeline/directives` 保存，并绑定提交时可见的 Pipeline 快照。

### 4. 先刷新再生成报告

该接口必须发送 JSON 请求体。报告任务一定先刷新宜搭数据，刷新失败时不会调用 KIMI。

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `POST` |
| URL | `{{baseUrl}}/api/v1/reports` |
| Authorization | `No Auth` |
| Body 类型 | `raw` |
| Body 格式 | `JSON` |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |
| `Idempotency-Key` | `weekly-report-2026-08-20` | 否 |
| `Content-Type` | `application/json` | 是 |

Body → **raw** → **JSON**：

```json
{
  "period": "weekly",
  "dryRun": false
}
```

月报请求只需将 `period` 改为 `monthly`；worker 会自动改用宜搭 `AI-month-report` 收件人，不会发送给 `AI-week-report` 名单：

```json
{
  "period": "monthly",
  "dryRun": false
}
```

字段说明：

| 字段 | 类型 | 必填 | 值 |
| --- | --- | --- | --- |
| `period` | string | 是 | `weekly` 或 `monthly` |
| `dryRun` | boolean | 否 | `false`；设为 `true` 时不调用 KIMI，但仍然先刷新数据 |

成功返回 `202`：

```json
{
  "jobId": "9d4ca9f6-8150-4e24-a2bf-5ba4bcb3de70",
  "status": "QUEUED"
}
```

生成月报时，Body 改为：

```json
{
  "period": "monthly",
  "dryRun": false
}
```

只做刷新和报告格式预览时，Body 改为：

```json
{
  "period": "weekly",
  "dryRun": true
}
```

### 5. 查询任务状态

这个接口使用创建任务时返回的 `jobId`，不带请求体。

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `GET` |
| URL | `{{baseUrl}}/api/v1/jobs/{{jobId}}` |
| Authorization | `No Auth` |
| Body | `none` |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |

点击 **Send** 后，返回示例：

```json
{
  "jobId": "9d4ca9f6-8150-4e24-a2bf-5ba4bcb3de70",
  "jobType": "REPORT",
  "status": "SUCCEEDED",
  "period": "weekly",
  "dryRun": false,
  "reportId": "d1ef3bb6-1574-49a7-95b4-7b4c2b1b6a12",
  "createdAt": "2026-08-20T10:00:00",
  "startedAt": "2026-08-20T10:00:02",
  "completedAt": "2026-08-20T10:01:15"
}
```

任务状态说明：

| status | 说明 |
| --- | --- |
| `QUEUED` | 已入队，等待 worker |
| `RUNNING` | worker 正在执行 |
| `SUCCEEDED` | 已完成；报告任务此时会有 `reportId` |
| `FAILED` | 执行失败；刷新失败时不会调用 KIMI |

### 6. 获取报告内容

只有报告任务为 `SUCCEEDED` 且返回 `reportId` 后，才能调用这个接口。

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `GET` |
| URL | `{{baseUrl}}/api/v1/reports/{{reportId}}` |
| Authorization | `No Auth` |
| Body | `none` |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |

点击 **Send** 后，返回示例：

```json
{
  "reportId": "d1ef3bb6-1574-49a7-95b4-7b4c2b1b6a12",
  "period": "weekly",
  "status": "ok",
  "dataAsOf": "2026-08-20T10:00:00",
  "modelName": "/home/prod/models/Kimi-K2.6",
  "createdAt": "2026-08-20T10:01:15",
  "markdown": "# 项目整体汇报\n\n……",
  "insights": {},
  "dingtalkPayload": {}
}
```

`status` 说明：

| status | 说明 |
| --- | --- |
| `ok` | KIMI 正常生成 |
| `fallback` | KIMI 不可用，使用确定性降级报告 |
| `preview` | `dryRun=true` 生成的预览报告 |

接口不会返回审计表中的 `snapshot_json` 原始数据快照，只返回报告正文和推送载荷。

### 7. 创建 F7 甘特图生成任务

该接口读取宜搭 F7「项目任务进度表」当前实例，按关联项目生成 PNG 甘特图和可交互 HTML 页面。HTTP 请求只创建任务；宜搭读取、绘图和 MySQL 写入由 worker 异步执行。PNG 正文保存在 MySQL `gantt_chart_artifacts.image_png`，HTML 正文保存在 `html_blob`，接口不会暴露服务器文件系统路径。

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `POST` |
| URL | `{{baseUrl}}/api/v1/gantt-charts` |
| Authorization | `No Auth` |
| Body | 可选 `raw` → `JSON`；不传表示全部项目 |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |
| `Idempotency-Key` | `f7-gantt-2026-08-21-001` | 否，建议 |

指定单个项目时，Body → **raw** → **JSON**：

```json
{
  "projectCode": "AC051"
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `projectCode` | string | 否 | F7「关联项目」中的项目代码；不传或传 `{}` 时生成全部 F7 项目 |

成功返回 `202`：

```json
{
  "jobId": "f87a4ea5-c214-4cbd-a609-e33333333333",
  "status": "QUEUED"
}
```

将 `jobId` 保存到 `ganttJobId`。自动化重试时必须复用相同的 `Idempotency-Key`，以免重复生成图片。

### 8. 查询 F7 甘特图状态和图片清单

| 项目 | 内容 |
| --- | --- |
| Method | `GET` |
| URL | `{{baseUrl}}/api/v1/gantt-charts/{{ganttJobId}}` |
| Authorization | `No Auth` |
| Body | `none` |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |

任务成功时返回示例：

```json
{
  "jobId": "f87a4ea5-c214-4cbd-a609-e33333333333",
  "status": "SUCCEEDED",
  "projectCode": "AC051",
  "sourceFormUuid": "FORM-7B5478F211FA4EE69A4B29F5EA71B2BAM89E",
  "chartCount": 1,
  "skippedRowCount": 1,
  "charts": [
    {
      "chartId": "aaaabbbb-cccc-dddd-eeee-ffffffffffff",
      "projectName": "PM-001",
      "taskCount": 6,
      "imageUrl": "/api/v1/gantt-charts/f87a4ea5-c214-4cbd-a609-e33333333333/images/aaaabbbb-cccc-dddd-eeee-ffffffffffff"
    }
  ]
}
```

仅当 `status=SUCCEEDED` 时返回 `charts`。`projectCode=null` 表示本次任务生成全部项目；有具体值时仅生成该项目。`skippedRowCount` 是因缺少任务名称、日期不完整、日期倒置或子表结构不匹配而未绘图的任务行数；指定项目时仅统计该项目的跳过行。

### 9. 下载一张 F7 甘特 PNG

| 项目 | 内容 |
| --- | --- |
| Method | `GET` |
| URL | `{{baseUrl}}/api/v1/gantt-charts/{{ganttJobId}}/images/{{chartId}}` |
| Authorization | `No Auth` |
| Body | `none` |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |

成功响应为 `200 OK`，`Content-Type: image/png`。在 Postman 中选择 **Send and Download** 保存图片。钉钉推送任务由 worker 直接读取 MySQL 中已校验的 PNG BLOB，不会再调用此受保护下载接口。

### 10. 生成并推送 AI 项目报告

这是**报告专用**接口：worker 固定按“刷新 F1/F2/F3/F5（其中 F1/F3 生成报告指标）→ 生成 KIMI 报告 → 向报告收件人逐人发送 Markdown”的顺序执行；不生成、不发送 F7 甘特图。

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `POST` |
| URL | `{{baseUrl}}/api/v1/dingtalk/reports` |
| Authorization | `No Auth` |
| Body | `raw` → `JSON` |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |
| `Idempotency-Key` | `dingtalk-report-weekly-2026-08-24-001` | 否，建议 |

Body 示例：

```json
{
  "period": "weekly",
  "dryRun": false
}
```

成功返回 `202`：

```json
{
  "jobId": "b2c3d4e5-f607-4801-9002-abcdef123456",
  "status": "QUEUED"
}
```

将 `jobId` 保存到 `reportPushJobId`。worker 会根据报告周期读取宜搭“后台推送人ID”表单（`FORM-83D030CFDE59496E92E0A916E2B5CF37NK7L`）：周报使用 `单选=AI-week-report`，月报使用 `单选=AI-month-report`。它不使用宜搭上下文的 `DINGTALK_USER_ID`，也不读取甘特图配置。

### 11. 生成并推送 F7 甘特图

这是**甘特图专用**接口：worker 只读取 F7、生成并持久化 PNG 与可交互 HTML，然后把 HTML 打包为 zip（钉钉文件消息仅支持 xlsx/pdf/zip/rar/doc/docx）逐人发送，收件人解压后浏览器打开即可交互（月/季/年缩放、分组折叠）；不会刷新看板、不会调用 KIMI、不会发送报告正文。

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `POST` |
| URL | `{{baseUrl}}/api/v1/dingtalk/gantt-charts` |
| Authorization | `No Auth` |
| Body | 可选 `raw` → `JSON`；不传表示全部项目 |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |
| `Idempotency-Key` | `dingtalk-gantt-2026-08-24-001` | 否，建议 |

指定单个项目时，Body 示例：

```json
{
  "projectCode": "AC051"
}
```

成功返回 `202`：

```json
{
  "jobId": "c3d4e5f6-a708-4902-9003-bcdef1234567",
  "status": "QUEUED"
}
```

将 `jobId` 保存到 `ganttPushJobId`。worker 会按每张图的项目代码读取宜搭“后台推送人ID”表单中 `单选=甘特图` 且“项目名称”相同的“推送人”。未配置收件人的项目直接跳过，不影响同一任务内其他已配置项目；一个项目生成一张图，每张图对每位收件人形成独立投递审计行，投递内容为 `项目代码-甘特图.zip`（内含同名自包含 HTML）。

### 12. 查询钉钉投递状态

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `GET` |
| URL | `{{baseUrl}}/api/v1/dingtalk/deliveries/{{reportPushJobId}}` |
| Authorization | `No Auth` |
| Body | `none` |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |

响应示例：

```json
{
  "jobId": "b2c3d4e5-f607-4801-9002-abcdef123456",
  "jobType": "REPORT_PUSH",
  "status": "SUCCEEDED",
  "sourceJobId": "b2c3d4e5-f607-4801-9002-abcdef123456",
  "reportId": "rpt-20260824-001",
  "delivery": {
    "status": "PARTIAL",
    "total": 3,
    "sent": 2,
    "failed": 1,
    "unknown": 0
  }
}
```

`delivery.status` 为 `SENT`、`PARTIAL`、`FAILED`、`UNKNOWN` 或 `EMPTY`。为保护个人标识和钉钉关联键，接口不会返回具体收件人、`processQueryKey`、报告正文或 PNG 数据。

### 13. 重试明确失败的钉钉投递

该接口不重新刷新、不重新调用 KIMI、不重新绘制甘特图；它只对原投递任务中状态为 `FAILED` 的收件人/图片组合重新发送。状态为 `SENDING` 的不自动重试，以免网络中断后造成重复消息。

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `POST` |
| URL | `{{baseUrl}}/api/v1/dingtalk/deliveries/{{reportPushJobId}}/retry` |
| Authorization | `No Auth` |
| Body | `none` |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |
| `Idempotency-Key` | `dingtalk-retry-2026-08-24-001` | 否，建议 |

成功返回 `202`：

```json
{
  "jobId": "d4e5f607-b819-4003-9004-cdef12345678",
  "status": "QUEUED"
}
```

将该 `jobId` 保存到 `deliveryRetryJobId`，然后用本节的查询接口查询 `{{deliveryRetryJobId}}`。查询结果的 `sourceJobId` 会指向原报告或甘特图投递任务。

### 钉钉运行配置

以下配置写在服务器仓库根目录 `.env`，不提交到 Git：

| 配置项 | 用途 |
| --- | --- |
| `DINGTALK_APP_KEY` / `DINGTALK_APP_SECRET` | 同一企业内部应用的鉴权凭据 |
| `DINGTALK_ROBOT_CODE` | 该应用机器人代码 |
| 宜搭“后台推送人ID”表单 | 报告与甘特图收件人来源；表单 ID 为 `FORM-83D030CFDE59496E92E0A916E2B5CF37NK7L` |

`AI-week-report` 行用于周报，`AI-month-report` 行用于月报；两类报告名单彼此独立。`甘特图` 行必须配置项目名称，仅用于该项目图片。三类名单完全独立；报告接口不会向甘特图名单发送，反之亦然。

## 四、Postman 调用顺序

1. 发送 **先刷新再生成报告** 请求，得到 `jobId`。
2. 将 `jobId` 保存到环境变量。
3. 每隔几秒发送 **查询任务状态** 请求。
4. 当 `status` 为 `SUCCEEDED` 时，将返回的 `reportId` 保存到环境变量。
5. 发送 **获取报告内容** 请求。
6. 如需后端直接推送，改用 **生成并推送 AI 项目报告** 接口；提交后查询投递状态，不需要再由 Postman 转发正文。

F7 甘特图查询/下载顺序：创建生成任务 → 查询 `ganttJobId` 状态 → 成功后从 `charts` 取得 `chartId` → 下载 PNG。直接推送时改用 **生成并推送 F7 甘特图** 接口 → 查询投递状态。

## 五、常见错误

| HTTP 状态码 | 返回原因 |
| --- | --- |
| `401` | 缺少 `X-API-Key` 或密钥不正确 |
| `404` | `jobId` 或 `reportId` 不存在 |
| `422` | 请求体格式错误，例如 `period` 不是 `weekly` 或 `monthly` |
| `503` | API 密钥未配置或 MySQL 尚未就绪 |
| `409` | F7 甘特图任务尚未完成，暂不能下载图片 |
| `500` | F7 图片记录损坏或校验和不一致；需查看受限服务日志 |

## 六、F7 指定项目固定格式 Excel 导出

外部填报页面、OAuth 会话、Excel 回写和私有浏览已经下线。现在只读宜搭 F7，导出一个明确指定的项目，并把 Excel 作为产物保存到 MySQL；不支持导出全部项目。

### 1. 创建指定项目导出任务

Postman 设置：

| 项目 | 内容 |
| --- | --- |
| Method | `POST` |
| URL | `{{baseUrl}}/api/v1/f7/exports` |
| Authorization | `No Auth` |
| Headers | `X-API-Key: {{apiKey}}`、`Content-Type: application/json`、`Idempotency-Key: f7-export-AC051-001` |
| Body | `raw` → `JSON` |

请求体：

```json
{
  "projectCode": "AC051"
}
```

成功返回 `202`：

```json
{
  "jobId": "11111111-2222-3333-4444-555555555555",
  "status": "QUEUED"
}
```

以下请求均返回 `422`，不会写入队列：

```json
{"projectCode":"全部"}
```

```json
{"projectCode":"AC051,FC181"}
```

### 2. 查询任务状态

```text
GET {{baseUrl}}/api/v1/jobs/{{jobId}}
Header: X-API-Key = {{apiKey}}
```

成功后返回 `jobType=F7_EXPORT`、`status=SUCCEEDED` 和安全的 `f7Export` 元数据：

```json
{
  "jobId": "11111111-2222-3333-4444-555555555555",
  "jobType": "F7_EXPORT",
  "status": "SUCCEEDED",
  "projectCode": "AC051",
  "f7Export": {
    "artifactId": "22222222-3333-4444-5555-666666666666",
    "projectCode": "AC051",
    "taskCount": 12,
    "skippedRowCount": 1,
    "fileName": "F7-AC051.xlsx"
  }
}
```

### 3. 下载 Excel 文件

```text
GET {{baseUrl}}/api/v1/f7/exports/{{jobId}}/file
Header: X-API-Key = {{apiKey}}
```

任务未成功时返回 `409`；成功时返回 `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` 文件流。两个工作表的布局母版已内置在 `gantt.f7_template` Python 模块中，部署时不需要挂载 Excel 文件；系统按 F1 项目类型选择制剂项目或原料药工作表，保留顶部 1–8 行和 M1-M6 顺序，实际完成时间写入实际完成列；模板外的自定义序号按自然顺序插入，不追加到错误位置。未排期行保留为空，不伪造日期。

### 4. 钉钉机器人命令

钉钉应用启用 Stream 消息接收后，向机器人发送：

```text
导出F7 AC051
```

也支持：

```text
F7导出 AC051
```

机器人立即回复任务编号；worker 完成后以 `sampleFile` 将 `F7-AC051.xlsx` 只发送给该命令发送人。入队前必须在宜搭“后台推送人ID”表单中具备“单选=导出F7、项目名称=AC051”的权限；没有该项目权限不会创建任务。普通聊天不触发任务；空项目、多项目和 `全部/所有/*` 会回复格式提示。Stream 不需要回调域名或 HTTPS。

同样地，导出**交互式 HTML 甘特图**：

```text
导出甘特图 PA280-A
```

也支持 `甘特图导出 PA280-A`。worker 生成该项目的自包含交互 HTML（月/季/年缩放、分组折叠），打包为 `PA280-A-甘特图.zip`，以 `sampleFile` 只发送给命令发送人；收件人解压后浏览器打开即可交互。权限**复用同一套“导出F7”项目配置**——具备“单选=导出F7、项目名称=PA280-A”权限的人即可导出该项目甘特图，无需在宜搭新增配置。空项目、多项目和 `全部/所有/*` 同样回复格式提示；找不到该项目或该项目无有效任务时，任务失败并私信提示发送人。

服务器 `.env` 至少配置：

```dotenv
DINGTALK_APP_KEY=<企业内部应用 AppKey>
DINGTALK_APP_SECRET=<企业内部应用 AppSecret>
DINGTALK_ROBOT_CODE=<应用内机器人 RobotCode>
# 可选：在宜搭项目级导出F7权限之外追加的 userid 白名单（同时作用于“导出F7”和“导出甘特图”命令）
DINGTALK_F7_COMMAND_USER_IDS=
```

Compose 启动：

```text
docker compose up -d --build api worker dashboard-refresh directory-sync f7-sync bot
```

`directory-sync` is an independent process. It reads F1 and refreshes the
userid-to-department cache once per day by default; configure
`PM_DIRECTORY_SYNC_INTERVAL_SECONDS=86400` and
`PM_DIRECTORY_SYNC_ON_START=true` in the server `.env`. Dashboard refreshes
only read this MySQL cache and do not call DingTalk directly.

## 七、已删除：F7 外部填报、私有浏览与旧版 Excel 回写

旧版页面、OAuth 会话、Excel 上传回写以及旧版 F7→F8 同步验收接口已经删除，不能再按旧文档配置域名、Cookie 或 `F7_INTERNAL_*` 参数。F8 仍作为独立宜搭表单保留；当前机器人 Excel 功能只读 F7、生成单项目 Excel，不写入 F8。F7→F8 现在由独立 `f7-sync` 服务定时同步，旧事件接口返回 410。
## F7 子表到 F8 明细同步

旧版 F7 外部填报、OAuth 会话和 Excel 上传回写已经删除。当前 F7 由宜搭表单直接维护；请停用旧的创建成功、编辑成功、删除成功事件流，改由 Compose `f7-sync` 服务定时读取 F7 并对账写入 F8。

请求体由自动化节点映射为：

```json
{"formInstanceId":"<F7实例ID>","eventType":"edited"}
```

F8 表单为 `FORM-41003C02F136422FA1D230482F32F36AZJ4F`，F7 表单为 `FORM-7B5478F211FA4EE69A4B29F5EA71B2BAM89E`。部署前必须确认 `.env` 中 `PM_F8_ACTIVE_STATUS` 与 `PM_F8_INACTIVE_STATUS` 与 F8 实际选项值完全一致。F7/F8 由独立 `f7-sync` 服务定时对账，旧事件入口已经废弃。

F8 表单为 `FORM-41003C02F136422FA1D230482F32F36AZJ4F`，F7 表单为 `FORM-7B5478F211FA4EE69A4B29F5EA71B2BAM89E`。部署前必须确认 `.env` 中 `PM_F8_ACTIVE_STATUS` 与 `PM_F8_INACTIVE_STATUS` 和 F8 实际选项值完全一致。

F8 当前仅保留 `F7项目工作内容`（`textField_mt6znzzo`）作为 F2 的业务下拉源。worker 写入 `M1｜1.1｜项目调研` 这类带阶段和序号的完整值；F2 只保留一个“F7项目工作内容”下拉，并按 `关联项目` 过滤。由于宜搭不能把 F8 的“当前状态”作为关系过滤条件，失效同步会清空 F8 的关联项目和工作内容。

### 全量回灌新版 F7 到 F8

当 F7 已切换为新版平面表单、但 F8 仍保留旧任务时，使用本接口执行一次受控回灌。接口只创建异步任务，所有当前新版 F7 写入 F8 成功后，worker 才会把旧任务标记为“已失效”并清空其关联项目和工作内容；任一写入失败不会批量隐藏旧任务。

Postman 设置：

| 项目 | 值 |
| --- | --- |
| Method | `POST` |
| URL | `{{baseUrl}}/api/v1/yida/f7-task-sync/backfill` |
| Header | `X-API-Key: {{apiKey}}` |
| Header | `Idempotency-Key: f7-f8-backfill-20260831`（推荐） |
| Body | raw / JSON |

```json
{
  "confirm": true
}
```

成功立即返回：

```json
{
  "jobId": "11111111-2222-3333-4444-555555555555",
  "status": "QUEUED"
}
```

用 `GET {{baseUrl}}/api/v1/jobs/{{jobId}}` 查询。成功时结果中的 `f7TaskBackfill` 包含 `sourceInstanceCount`、`taskCount`、`created`、`updated`、`unchanged` 与 `invalidated`；`status=FAILED` 时查看 worker 日志后重试，不需要人工删除 F8 数据。

### F7/F8 独立同步服务

Compose 服务名为 `f7-sync`，默认每 1800 秒（30 分钟）读取当前新版 F7 并将任务差异同步到 F8。它独立于报告、驾驶舱和 DingTalk worker，不会拖慢页面刷新。

生产环境在 `.env` 配置：

```dotenv
PM_F7_SYNC_INTERVAL_SECONDS=1800
PM_F7_SYNC_ON_START=false
```

首次部署建议保持 `PM_F7_SYNC_ON_START=false`，先调用上面的 backfill 接口验收；确认 F2 下拉只显示有效任务后，再按需要重启 `f7-sync` 开始周期运行。查看日志：

```text
docker compose logs -f f7-sync
```

F2 不能按 F8 的“当前状态”做关系过滤，因此失效任务会保留状态、同步时间和任务键，同时清空 F8 的“关联项目”和“F7项目工作内容”，从源头排除出 F2 的项目下拉。
