# PM 大屏后端服务

该服务把宜搭刷新、KIMI 分析和报告审计放在独立 worker 中执行。HTTP 请求只会将任务持久化到 MySQL，因此 API 或 worker 重启不会丢失已受理的任务。

## 配置与启动

在项目根目录 `.env` 中保留已有的宜搭、MySQL、KIMI 配置，并新增：

```dotenv
PM_API_KEY=replace-with-a-long-random-value
PM_WORKER_POLL_SECONDS=2
PM_WORKER_ID=pm-worker-1
PM_API_PORT=8000
```

`PM_API_KEY` 是调用方随每次 HTTP 请求传入的共享密钥，放在 `X-API-Key` 请求头中。它与宜搭、KIMI、MySQL 密码相互独立；调用方密钥泄露时，只需替换这一项即可。不要将 `.env` 提交到 Git 或镜像。

构建并启动 API 与 worker：

```powershell
docker compose build api worker
docker compose up -d api worker
```

上面的命令沿用 `.env` 中的 `PM_MYSQL_HOST`，可连接公司已有 MySQL。根目录 Compose 内的 `mysql` 服务只用于本地开发；需要时单独执行 `docker compose up -d mysql`，并将本地 `.env` 的 `PM_MYSQL_HOST` 设为 `mysql`（容器内）或按实际部署方式设置。

健康检查不需要密钥：

```powershell
Invoke-WebRequest http://localhost:8000/healthz
Invoke-WebRequest http://localhost:8000/readyz
```

`/readyz` 同时校验 `PM_API_KEY` 已配置且 MySQL 可连接。worker 启动时会执行幂等建表，新增 `api_jobs` 任务表，不会删除或重建已有业务数据。单个 worker 重启时，会将其自身遗留的 `RUNNING` 任务重新入队；若未来部署多个 worker，请为每个实例配置不同的 `PM_WORKER_ID`。

## 接口

除健康检查外，均需请求头 `X-API-Key: <PM_API_KEY>`。可选 `Idempotency-Key`（最长 100 字符）用于自动化重试：相同任务类型和同一键会返回原任务，不会重复刷新或生成报告。

| 方法 | 路径 | 用途 | 返回 |
| --- | --- | --- | --- |
| `GET` | `/healthz` | 存活检查 | `200` |
| `GET` | `/readyz` | 配置和 MySQL 就绪检查 | `200` / `503` |
| `POST` | `/api/v1/dashboard/refresh` | 仅刷新宜搭数据并落库 | `202` + `jobId` |
| `POST` | `/api/v1/reports` | 强制先刷新、再生成并审计报告 | `202` + `jobId` |
| `GET` | `/api/v1/jobs/{jobId}` | 轮询任务状态 | 任务状态和 `reportId` |
| `GET` | `/api/v1/reports/{reportId}` | 读取报告正文及钉钉推送载荷 | 报告内容 |

生成周报的示例：

```powershell
$headers = @{ "X-API-Key" = "<PM_API_KEY>"; "Idempotency-Key" = "weekly-report-2026-08-20" }
$job = Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/reports `
  -Headers $headers -ContentType "application/json" -Body '{"period":"weekly","dryRun":false}'
$job
```

轮询 `$job.jobId`，当状态为 `SUCCEEDED` 时取得 `reportId`，再调用报告接口。报告任务中刷新失败会标记为 `FAILED`，不会调用 KIMI；KIMI 不可用时，既有的确定性降级报告仍会保存并使任务保持 `SUCCEEDED`。

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/jobs/$($job.jobId)" -Headers @{ "X-API-Key" = "<PM_API_KEY>" }
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/reports/<reportId>" -Headers @{ "X-API-Key" = "<PM_API_KEY>" }
```

报告接口不会返回审计表中的 `snapshot_json` 原始输入快照；它只提供审核后的 Markdown 正文、分析结果和可供钉钉发送的载荷。
