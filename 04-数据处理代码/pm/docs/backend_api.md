# PM 大屏后端接口说明

## 1. 服务说明

后端由两个进程组成：

- `api`：只负责鉴权、校验请求并把任务写入 MySQL，不在 HTTP 请求中调用宜搭或 KIMI。
- `worker`：从 MySQL 领取任务，执行实际工作。报告任务的固定顺序是：刷新宜搭数据 → 计算并落库 → 读取最新数据 → 调用 KIMI → 保存报告审计记录。

因此，提交接口成功只代表任务已经进入队列，不代表报告已经生成完成。调用方需要使用返回的 `jobId` 轮询任务状态。

默认地址：`http://<服务器地址>:8000`

## 2. 配置和启动

项目根目录 `.env` 至少配置：

```dotenv
PM_API_KEY=replace-with-a-long-random-value
PM_WORKER_POLL_SECONDS=2
PM_WORKER_ID=pm-worker-1
PM_API_PORT=8000
```

除健康检查外，所有接口都必须携带：

```http
X-API-Key: <PM_API_KEY>
```

`Idempotency-Key` 是可选请求头，最长 100 个字符。自动化平台重试同一个请求时，使用相同的任务类型和相同的 `Idempotency-Key`，服务会返回原任务，不会重复刷新或生成报告。

```powershell
docker compose build api worker
docker compose up -d api worker
```

Compose 中的 `mysql` 服务只用于本地开发；API 和 worker 实际使用 `.env` 中的 `PM_MYSQL_HOST`、`PM_MYSQL_PORT`、`PM_MYSQL_USER`、`PM_MYSQL_PASS`、`PM_MYSQL_DB`。

## 3. 接口总览

| 方法 | 路径 | 是否需要请求体 | 必需请求头 | 作用 |
| --- | --- | --- | --- | --- |
| `GET` | `/healthz` | 否 | 无 | 存活检查 |
| `GET` | `/readyz` | 否 | 无 | 检查 API 密钥和 MySQL 是否就绪 |
| `POST` | `/api/v1/dashboard/refresh` | 否 | `X-API-Key` | 异步刷新宜搭数据 |
| `POST` | `/api/v1/reports` | 是 | `X-API-Key` | 异步执行“刷新后生成报告” |
| `GET` | `/api/v1/jobs/{jobId}` | 否 | `X-API-Key` | 查询任务状态 |
| `GET` | `/api/v1/reports/{reportId}` | 否 | `X-API-Key` | 查询已生成报告 |

统一返回 JSON。鉴权失败返回 `401`；参数校验失败返回 `422`；资源不存在返回 `404`；服务未配置或 MySQL 不可用返回 `503`。

## 4. 所有接口的可复制请求示例

下面示例使用 `curl`，将 `<PM_API_KEY>` 替换为 `.env` 中的实际密钥，将 `<jobId>`、`<reportId>` 替换为前一步接口返回的值。

### 4.1 存活检查

```bash
curl -i -X GET "http://localhost:8000/healthz"
```

### 4.2 就绪检查

```bash
curl -i -X GET "http://localhost:8000/readyz"
```

### 4.3 刷新大屏

该请求没有请求体；`Content-Type` 也不是必需的。

```bash
curl -i -X POST "http://localhost:8000/api/v1/dashboard/refresh" \
  -H "X-API-Key: <PM_API_KEY>" \
  -H "Idempotency-Key: dashboard-refresh-2026-08-20"
```

### 4.4 生成报告

该请求必须带 JSON 请求体。`period` 必填，`dryRun` 可省略，省略时按 `false` 处理。

```bash
curl -i -X POST "http://localhost:8000/api/v1/reports" \
  -H "X-API-Key: <PM_API_KEY>" \
  -H "Idempotency-Key: weekly-report-2026-08-20" \
  -H "Content-Type: application/json" \
  -d '{"period":"weekly","dryRun":false}'
```

生成月报时只需要把请求体改为：

```json
{"period":"monthly","dryRun":false}
```

只验证刷新和报告排版、不调用 KIMI 时：

```bash
curl -i -X POST "http://localhost:8000/api/v1/reports" \
  -H "X-API-Key: <PM_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"period":"weekly","dryRun":true}'
```

### 4.5 查询任务

```bash
curl -i -X GET "http://localhost:8000/api/v1/jobs/<jobId>" \
  -H "X-API-Key: <PM_API_KEY>"
```

### 4.6 查询报告

```bash
curl -i -X GET "http://localhost:8000/api/v1/reports/<reportId>" \
  -H "X-API-Key: <PM_API_KEY>"
```

完整链路示例：先执行 4.4，拿到 `jobId`；重复执行 4.5，直到返回 `status=SUCCEEDED`；再执行 4.6 获取 `markdown` 和 `dingtalkPayload`。

## 5. `GET /healthz`：存活检查

无参数、无请求体、无需密钥。该接口不访问 MySQL，只表示 API 进程已启动。

请求：

```http
GET /healthz HTTP/1.1
Host: localhost:8000
```

返回 `200`：

```json
{"status":"ok"}
```

## 6. `GET /readyz`：就绪检查

无参数、无请求体、无需密钥。该接口检查两项：

1. `PM_API_KEY` 已配置；
2. MySQL 可以执行 `SELECT 1`。

请求示例：

```powershell
Invoke-RestMethod -Method Get -Uri "http://localhost:8000/readyz"
```

就绪时返回 `200`：

```json
{"status":"ready"}
```

未就绪时返回 `503`：

```json
{"detail":"Service is not ready."}
```

## 7. `POST /api/v1/dashboard/refresh`：异步刷新大屏

该接口没有请求体，也没有业务参数。它只创建一个 `REFRESH` 任务，worker 随后从宜搭读取 F1/F3、重新计算所有派生表并写入 MySQL。

请求头：

| 请求头 | 必填 | 说明 |
| --- | --- | --- |
| `X-API-Key` | 是 | 必须等于 `.env` 中的 `PM_API_KEY` |
| `Idempotency-Key` | 否 | 自动化重试时建议传入；最长 100 字符 |

PowerShell 请求示例：

```powershell
$headers = @{
  "X-API-Key" = "<PM_API_KEY>"
  "Idempotency-Key" = "dashboard-refresh-2026-08-20"
}

$job = Invoke-RestMethod `
  -Method Post `
  -Uri "http://localhost:8000/api/v1/dashboard/refresh" `
  -Headers $headers

$job
```

成功返回 `202`：

```json
{
  "jobId": "6c3b8a2a-4f44-4d70-bf14-3d7c0c9b9e01",
  "status": "QUEUED"
}
```

## 8. `POST /api/v1/reports`：刷新后生成报告

该接口必须有 JSON 请求体。

请求体字段：

| 字段 | 类型 | 必填 | 可选值/默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `period` | string | 是 | `weekly` 或 `monthly` | 报告周期 |
| `dryRun` | boolean | 否 | `false` | `true` 时不调用 KIMI，只生成确定性预览报告；仍会先刷新数据 |

请求头和刷新接口相同：必须有 `X-API-Key`，可以有 `Idempotency-Key`。

PowerShell 请求示例：

```powershell
$headers = @{
  "X-API-Key" = "<PM_API_KEY>"
  "Idempotency-Key" = "weekly-report-2026-08-20"
}
$body = @{
  period = "weekly"
  dryRun = $false
} | ConvertTo-Json

$job = Invoke-RestMethod `
  -Method Post `
  -Uri "http://localhost:8000/api/v1/reports" `
  -Headers $headers `
  -ContentType "application/json" `
  -Body $body

$job
```

成功返回 `202`：

```json
{
  "jobId": "9d4ca9f6-8150-4e24-a2bf-5ba4bcb3de70",
  "status": "QUEUED"
}
```

参数错误示例：

```json
{"period":"daily","dryRun":false}
```

会返回 `422`，因为 `period` 只能是 `weekly` 或 `monthly`。

## 9. `GET /api/v1/jobs/{jobId}`：查询任务状态

路径参数：

| 参数 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `jobId` | string | 是 | 创建任务接口返回的任务 ID |

无请求体，只需要 `X-API-Key`。

请求示例：

```powershell
$headers = @{ "X-API-Key" = "<PM_API_KEY>" }
Invoke-RestMethod `
  -Method Get `
  -Uri "http://localhost:8000/api/v1/jobs/$($job.jobId)" `
  -Headers $headers
```

返回示例：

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

`status` 可能是：

- `QUEUED`：已入队，等待 worker；
- `RUNNING`：worker 正在执行；
- `SUCCEEDED`：任务完成；
- `FAILED`：任务失败。失败详情不会通过此接口返回。

报告任务只有完成后才会有 `reportId`。如果刷新失败，任务直接为 `FAILED`，不会调用 KIMI。

## 10. `GET /api/v1/reports/{reportId}`：查询报告

路径参数 `reportId` 是任务完成后返回的报告 ID。无请求体，需要 `X-API-Key`。

请求示例：

```powershell
$headers = @{ "X-API-Key" = "<PM_API_KEY>" }
Invoke-RestMethod `
  -Method Get `
  -Uri "http://localhost:8000/api/v1/reports/$($report.reportId)" `
  -Headers $headers
```

返回字段：

| 字段 | 说明 |
| --- | --- |
| `reportId` | 报告 ID |
| `period` | `weekly` 或 `monthly` |
| `status` | `ok`、`fallback` 或 `preview` |
| `dataAsOf` | 数据快照时间 |
| `modelName` | 实际使用的模型；降级或预览时可能为空 |
| `createdAt` | 报告创建时间 |
| `markdown` | 可直接用于钉钉推送的报告正文 |
| `insights` | 结构化分析结果 |
| `dingtalkPayload` | 钉钉消息载荷 |

该接口不会返回审计表中的 `snapshot_json` 原始输入快照。

## 11. 完整调用顺序

自动化平台应按以下顺序处理：

1. 调用 `POST /api/v1/reports`，保存返回的 `jobId`；
2. 每隔几秒调用 `GET /api/v1/jobs/{jobId}`；
3. `status=SUCCEEDED` 时读取 `reportId`；
4. 调用 `GET /api/v1/reports/{reportId}`，取 `markdown` 或 `dingtalkPayload` 推送；
5. `status=FAILED` 时停止轮询并告警。

KIMI 不可用时，系统会生成确定性降级报告，任务仍可能为 `SUCCEEDED`，此时通过报告接口返回的 `status=fallback` 判断模型是否实际成功调用。
