# F7 机器人 Excel 导出设计

## 结论

F7 外部填报页面、钉钉 OAuth、上传人私有浏览和 Excel 回写已取消。当前只保留“按一个指定项目从宜搭读取 F7，并由代码按固定业务格式生成 Excel，再发送给请求人”。不支持导出全部项目。

## F7 与 F8 的真实关系

| 对象 | 类型 | 标识 | 当前用途 |
| --- | --- | --- | --- |
| F7 | 宜搭表单 | `FORM-7B5478F211FA4EE69A4B29F5EA71B2BAM89E` | 新版一实例一任务；制剂与原料药字段分支不同，序号和 M1-M6 保持模板顺序 |
| F8 | 宜搭独立表单 | `FORM-41003C02F136422FA1D230482F32F36AZJ4F` | “F7项目进度明细表”；不是 F7 内嵌子表 |

机器人 F7 导出直接读取 F7，不写 F8。新版 F7 每个实例就是一条任务，`gantt/f7.py` 按稳定 fieldId 统一为项目、M1-M6、序号、工作内容、开始时间、原计划完成时间、实际完成时间、负责人和备注等字段。F7→F8 的写入属于独立的表单事件同步链路，由宜搭 HTTP 连接器调用 `/api/v1/yida/f7-task-sync`，不属于本导出功能。

## 命令与权限边界

钉钉机器人 Stream 收到以下命令：

```text
导出F7 <关联项目>
```

例如：`导出F7 AC051`。也支持 `F7导出 AC051`。“关联项目”必须与 F7 表单中的已保存值完全一致。以下输入拒绝：

- `导出F7`（没有关联项目）；
- `导出F7 全部`、`导出F7 所有`、`导出F7 *`；
- 多个关联项目或空白关联项目。

机器人会区分提示：命令格式错误、关联项目未配置“导出F7”、当前账号没有该项目权限、以及权限源暂不可用。任务入队后若 F7 文件生成失败，会只通知原命令发送人“F7导出未完成”和任务编号，不回传底层异常详情。

Excel 中的任务组顺序严格采用 F7 表单定义里的子表顺序，组内任务严格采用该子表的行顺序；计划日期和接口返回字段顺序均不参与排序。

新版 F7 不再依赖动态子表；每条任务是一条实例，通过 `selectField_mtcrac0h` 的 M1-M6 和序号字段恢复业务顺序。旧版动态子表解析仍保留用于历史数据兼容。

命令发送人的钉钉 `senderStaffId` 会写入 `api_jobs.requested_by_user_id`，文件只投递给该用户。入队前必须在宜搭“后台推送人ID”表单中找到“单选=导出F7、项目名称=当前项目、推送人=当前 senderStaffId”的记录；没有项目级导出F7权限不会创建任务。`.env` 的 `DINGTALK_F7_COMMAND_USER_IDS` 只能作为额外的全局白名单，不能替代表单权限。

## 异步数据流

```mermaid
sequenceDiagram
    participant U as 钉钉用户
    participant S as Stream bot
    participant Q as MySQL api_jobs
    participant W as worker
    participant Y as 宜搭 F7
    participant A as f7_export_artifacts
    participant D as 钉钉机器人

    U->>S: 导出F7 AC051
    S->>S: 解析并拒绝全量/多项目
    S->>Y: 校验导出F7权限（项目 + senderStaffId）
    S->>Q: 仅授权后写入 F7_EXPORT_PUSH
    S-->>U: 已受理和任务编号
    W->>Q: 领取任务
    W->>Y: 读取 F7 定义和实例
    W->>A: 生成固定格式 xlsx、保存 SHA256
    W->>D: 上传 type=file，发送 sampleFile
    D-->>U: F7-AC051.xlsx
```

生成文件只存 MySQL `f7_export_artifacts`，不写容器临时目录。文件投递写入 `dingtalk_delivery_logs`，异常不会把宜搭原始响应写入任务结果。

## 代码职责

| 文件 | 作用 |
| --- | --- |
| `gantt/f7.py` | 读取新版 F7 平面任务实例，按 M1-M6 与序号排序并保留未排期诊断 |
| `gantt/f7_export.py` | 调用内置布局、填充指定项目任务、拒绝全量导出 |
| `gantt/f7_template.py` | 内置制剂和原料药两个工作表的布局母版，不依赖外部 Excel 文件 |
| `gantt/f7_export_service.py` | 生成并保存 Excel 产物 |
| `dingtalk/commands.py` | 解析 `导出F7 <关联项目>` |
| `dingtalk/command_service.py` | 校验项目级导出F7权限，授权后写入 `F7_EXPORT_PUSH` 并使用消息 ID 幂等 |
| `dingtalk/stream_bot.py` | Stream 收消息和即时回执 |
| `dingtalk/robot.py` | 上传 xlsx 并发送 `sampleFile` |
| `dingtalk/service.py` | 仅向命令发送人投递和记录状态 |

## 部署配置

```dotenv
DINGTALK_APP_KEY=<企业内部应用AppKey>
DINGTALK_APP_SECRET=<企业内部应用AppSecret>
DINGTALK_ROBOT_CODE=<应用内机器人RobotCode>
# 可选：在宜搭项目级导出F7权限之外追加的 userid 白名单
DINGTALK_F7_COMMAND_USER_IDS=
```

Compose 中的 `bot` 服务运行 `python -m dingtalk.stream_bot`；`api` 和 `worker` 仍分别运行 HTTP 接口和持久化任务队列。Stream 不需要公网回调域名或 HTTPS。
