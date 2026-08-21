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

后文 URL 中的 `{{baseUrl}}`、`{{apiKey}}`、`{{jobId}}`、`{{reportId}}` 都是 Postman 环境变量。

## 二、接口总览

| 方法 | 路径 | 请求体 | 鉴权 | 作用 |
| --- | --- | --- | --- | --- |
| GET | `/healthz` | 无 | 无 | 检查 API 进程是否存活 |
| GET | `/readyz` | 无 | 无 | 检查 API 配置和 MySQL 是否可用 |
| POST | `/api/v1/dashboard/refresh` | 无 | `X-API-Key` | 异步刷新宜搭数据 |
| POST | `/api/v1/reports` | JSON | `X-API-Key` | 先刷新数据，再生成报告 |
| GET | `/api/v1/jobs/{jobId}` | 无 | `X-API-Key` | 查询异步任务状态 |
| GET | `/api/v1/reports/{reportId}` | 无 | `X-API-Key` | 获取报告正文和钉钉载荷 |

除健康检查外，接口都建议配置 `Idempotency-Key` 请求头。自动化重试时使用同一个值，可以避免重复创建任务。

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

把返回的 `jobId` 保存到 Postman 环境变量 `jobId`，后续使用任务查询接口。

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

## 四、Postman 调用顺序

1. 发送 **先刷新再生成报告** 请求，得到 `jobId`。
2. 将 `jobId` 保存到环境变量。
3. 每隔几秒发送 **查询任务状态** 请求。
4. 当 `status` 为 `SUCCEEDED` 时，将返回的 `reportId` 保存到环境变量。
5. 发送 **获取报告内容** 请求。
6. 将返回的 `markdown` 或 `dingtalkPayload` 交给钉钉自动化推送。

## 五、常见错误

| HTTP 状态码 | 返回原因 |
| --- | --- |
| `401` | 缺少 `X-API-Key` 或密钥不正确 |
| `404` | `jobId` 或 `reportId` 不存在 |
| `422` | 请求体格式错误，例如 `period` 不是 `weekly` 或 `monthly` |
| `503` | API 密钥未配置或 MySQL 尚未就绪 |
