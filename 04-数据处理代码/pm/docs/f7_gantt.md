# F7 项目任务进度表甘特数据处理

## 数据来源

处理对象为宜搭表单 `F7-项目任务进度表`：

```text
FORM-7B5478F211FA4EE69A4B29F5EA71B2BAM89E
```

当前新版 F7 是一实例一任务的平面表单，包含项目编码、M1-M6、制剂/API 两套序号字段、实际完成时间等字段；不同项目类型使用不同字段分支，但统一归一化为任务行：

| 子表字段 | 甘特任务字段 |
| --- | --- |
| 研究内容 | `task_name` |
| 预计开始时间 | `planned_start` |
| 原计划完成时间 | `planned_end` |
| 负责人 | `owner` |
| 备注 | `note` |

子表名称直接作为 `task_group`，不在代码中按项目类型或子表名称编写固定映射。

## 调用方式

生产环境通过 `POST /api/v1/gantt-charts` 创建 `GANTT` 任务：不传请求体生成全部 F7 项目，传入 `{"projectCode":"AC051"}` 时仅生成指定项目。worker 读取 F7、在内存中绘制 PNG 和交互式 HTML，并将两份 BLOB 与 SHA-256 校验值写入 MySQL `gantt_chart_artifacts`；PNG 通过受 `X-API-Key` 保护的下载接口返回，HTML 供推送任务使用。

如需直接推送，使用 `POST /api/v1/dingtalk/gantt-charts` 创建 `GANTT_PUSH` 任务。它使用相同的 F7 解析和 BLOB 持久化步骤，但由 worker 校验 HTML、打包为 zip（钉钉 `sampleFile` 仅支持 xlsx/pdf/zip/rar/doc/docx）后逐人发送；收件人来自宜搭“后台推送人ID”表单中 `单选=甘特图` 且“项目名称”与图片项目一致的推送人，不会向报告名单发送。未配置收件人的项目会跳过投递，不影响同一任务内其他项目。完整 Postman 示例见 [backend_api.md](backend_api.md)。

以下函数调用仅用于本地调试和单元测试：

在 `04-数据处理代码/pm` 目录执行：

```python
from etl import build_client
from gantt.f7 import fetch_f7_gantt_tasks

dataset = fetch_f7_gantt_tasks(build_client())
```

返回结构：

```json
{
  "source_form_uuid": "FORM-7B5478F211FA4EE69A4B29F5EA71B2BAM89E",
  "tasks": [
    {
      "project_type": "仿制药",
      "project_name": "PM-001",
      "task_group": "工艺开发",
      "task_name": "处方工艺确认",
      "planned_start": "2026-08-01",
      "planned_end": "2026-08-15",
      "owner": "张三",
      "note": "按计划推进"
    }
  ],
  "skipped_rows": []
}
```

生产服务按 `project_name` 分组，每项目生成一张 PNG 与一个可交互 HTML 页面；模拟数据仅存在于单元测试中，不会写入宜搭或 MySQL。

## 数据质量规则

- 缺少研究内容：进入 `skipped_rows`，原因 `missing_task_name`；
- 缺少开始或完成日期：原因 `missing_schedule`；
- 完成日期早于开始日期：原因 `end_before_start`；
- 实例中子表字段与当前 F7 定义不一致：原因 `unknown_table_schema`。
- 实例缺少原始 `instanceValue`：原因 `missing_instance_value`。

历史版本实例不会被强行套入新版字段定义。应先在 `skipped_rows` 核对，再决定是否补录或另行迁移。
