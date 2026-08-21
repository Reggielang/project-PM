# F7 项目甘特图接口说明（Postman）

本接口读取宜搭 F7「项目任务进度表」当前版本的实例，按关联项目生成 PNG 甘特图。HTTP 请求只创建或查询任务；宜搭读取、绘图和 MySQL 写入由 worker 异步执行。

PNG 正文保存在 MySQL `gantt_chart_artifacts.image_png`（`LONGBLOB`）中，接口不会暴露服务器文件系统路径。

## Postman 环境变量

| 变量 | 示例值 | 说明 |
| --- | --- | --- |
| `baseUrl` | `http://172.16.31.144:8000` | PM 后端服务地址 |
| `apiKey` | `<PM_API_KEY>` | `.env` 中的接口密钥 |
| `ganttJobId` | 留空 | 创建任务后填入响应的 `jobId` |
| `chartId` | 留空 | 查询成功任务后填入图片项的 `chartId` |

## 1. 创建甘特图生成任务

| Postman 项目 | 设置 |
| --- | --- |
| Method | `POST` |
| URL | `{{baseUrl}}/api/v1/gantt-charts` |
| Authorization | `No Auth` |
| Body | `none`，不带请求参数 |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |
| `Idempotency-Key` | `f7-gantt-2026-08-21-001` | 建议 |

成功响应：`202 Accepted`

```json
{
  "jobId": "f87a4ea5-c214-4cbd-a609-e33333333333",
  "status": "QUEUED"
}
```

将 `jobId` 保存到 Postman 变量 `ganttJobId`。若自动化因网络超时重试，必须复用相同的 `Idempotency-Key`，以免重复生成图片。

## 2. 查询生成状态和图片清单

| Postman 项目 | 设置 |
| --- | --- |
| Method | `GET` |
| URL | `{{baseUrl}}/api/v1/gantt-charts/{{ganttJobId}}` |
| Authorization | `No Auth` |
| Body | `none` |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |

任务尚未结束时示例：

```json
{
  "jobId": "f87a4ea5-c214-4cbd-a609-e33333333333",
  "status": "RUNNING",
  "createdAt": "2026-08-21T16:45:00",
  "startedAt": "2026-08-21T16:45:02",
  "completedAt": null
}
```

任务成功时示例：

```json
{
  "jobId": "f87a4ea5-c214-4cbd-a609-e33333333333",
  "status": "SUCCEEDED",
  "sourceFormUuid": "FORM-06E99D8B4BC8495FA528F5001DCEC856SWP5",
  "chartCount": 2,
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

只有 `status=SUCCEEDED` 时才会返回 `charts`。`skippedRowCount` 是因缺少任务名称、日期不完整、日期倒置或旧版子表结构不匹配而没有绘图的任务行数。

## 3. 下载单张 PNG

| Postman 项目 | 设置 |
| --- | --- |
| Method | `GET` |
| URL | `{{baseUrl}}/api/v1/gantt-charts/{{ganttJobId}}/images/{{chartId}}` |
| Authorization | `No Auth` |
| Body | `none` |

Headers：

| Key | Value | 必填 |
| --- | --- | --- |
| `X-API-Key` | `{{apiKey}}` | 是 |

响应为 `200 OK`，`Content-Type: image/png`。在 Postman 中选择 **Send and Download** 可保存图片；钉钉接入时由后续适配器携带同一 `X-API-Key` 下载或转存该图片。

## 状态与错误

| HTTP 状态 | 含义 |
| --- | --- |
| `202` | 已创建异步生成任务 |
| `401` | 缺少或错误的 `X-API-Key` |
| `404` | 任务、图片不存在，或图片不属于该任务 |
| `409` | 图片任务尚未完成 |
| `422` | `Idempotency-Key` 超过 100 字符 |
| `500` | 图片记录损坏或校验和不一致；需查看受限服务日志 |

worker 在生成失败时会删除该任务已经写入的部分图片，避免数据库中留下无法通过成功任务访问的孤儿记录。
