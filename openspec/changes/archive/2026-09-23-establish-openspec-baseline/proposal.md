# Proposal

## Why

系统已经跑了 12 个版本批次，但「现在必须做到什么」这件事没有一份可校验的文档。行为事实散在三处：`README.md`（75KB，最权威但按主题铺开）、`02-架构设计/` 的 7 份设计文档（写的是当时的方案，不是现在的事实）、以及 `05-驾驶舱/board/` 的代码与 22 份测试。改一个口径要同时翻三处才能确认原行为，新需求的影响面靠人脑记——`版本迭代.md` 里已经有两类 BUG 是「派生列不跟主数据」「主键按行序号生成」这种影响面漏判造成的。

同时 `01-` `02-` `03-` 的目录是按交付阶段命名的，适合建设期；项目进入迭代运维期后，这三个前缀既不指示内容类型，也不进入任何工具链。

## What Changes

- 新增 16 份能力基线 spec，把现行行为固化成 Requirement/Scenario。**记录的是系统今天已经做到的事，不是新功能**——本次改动不碰 `05-驾驶舱/` 一行代码。
- **BREAKING（文档层面）**：`01-需求分析/` `02-架构设计/` `03-任务进度/` 迁入 `openspec/references/` 下按内容类型重组，原三个目录删除。全仓库指向这三个目录的引用共 8 处（README 1、`V6驾驶舱后端改造方案.md` 2、`表单表格拆解与自动化规划.md` 1、`task-list.md` 4），需同步改写。
- `openspec/config.yaml` 填入 `context` 字段（技术栈、中文文档约定、口径来源优先级），让后续 `/opsx:propose` 生成的规划物自带项目背景。
- `README.md` 保留为项目总览与运维手册；与 spec 重复的行为描述段落改为指向 spec 的链接，避免两份事实源漂移。

## Capabilities

### New Capabilities

| capability-path | 覆盖范围 |
|---|---|
| `auth/dingtalk-sso` | 钉钉扫码登录：authCode → unionId → 企业 userId 四步映射、HMAC 签名会话 Cookie |
| `auth/permissions` | 宜搭「FZ-权限配置表维护」→ 8 个权限位 + 6 个角色，一人多行取并集、角色按优先级取一 |
| `auth/field-level-access` | 按角色裁列白名单：服务端校验与前端置灰共用同一份 `editable_fields_for()` 结论 |
| `board/visibility` | 服务端可见范围过滤：按项目裁剪、无项目号表收口、汇总值现算 |
| `board/payload` | 首屏装配：数据 + 行主键 + 行版本号三件套，过滤后交付前端 |
| `board/bridge` | 桥接层：共享状态、预载、拦截写入、权限覆盖、启动顺序 |
| `board/grid` | 底单详情页：逐格编辑、攒批保存、行增删、导入导出、冻结列 |
| `datasets/registry` | 13 张底单的定义、row_key 规则、字段值域与类型校验 |
| `datasets/row-edit` | 编辑覆盖层 + 改动前后留痕 + 行版本号并发控制 |
| `datasets/import` | xlsx/CSV 导入：导入前校验、按主键合并（非整表覆盖）、脏数据分流 |
| `datasets/rollback` | 覆盖前快照、预检不写库、回滚自身也存快照 |
| `projects/lifecycle` | 新增/删除项目：字段清洗、关联代码展开、删除时 14 张台账级联软删 |
| `projects/derived-fields` | 派生列跟随项目主数据、上游表代码别名归一、月度投入加和写回支出三列 |
| `projects/priority` | 立项优先度五列、排序类别/申报市场/项目大类/子类筛选与默认排序 |
| `km-ledger` | 14 张关键指标台账：按需拉取、字段定义生成表结构、到期预警 |
| `ai/insight` | AI 分析面板（有缓存、只读）与 AI 助手抽屉（SSE 流式、无缓存） |

### Modified Capabilities

无。`openspec/specs/` 当前为空（`openspec list --specs` 返回 `No specs found.`），本次全部是新建。

## Impact

| 面 | 影响 |
|---|---|
| 代码 | 无。`05-驾驶舱/` 不改动 |
| 文档目录 | `01-` `02-` `03-` 三个目录移动并删除；`openspec/references/` 新建 |
| 链接 | 需改写 8 处指向 01-03 的引用 + `版本迭代.md` 指向 `../README.md` 的 1 处；另发现 6 处指向已删除的 `04-数据处理代码/` 的死链与 2 处指向 `assets/补充文件/` 的链接，一并处理 |
| Git | 用 `git mv` 保留历史；移动与内容改写分两次提交，便于 `--follow` 追踪 |
| 工具链 | `openspec/specs/` 从空变为 16 份基线，后续 `/opsx:propose` 才能产出有意义的 delta |
| 风险 | spec 与代码事实不符——基线靠人读文档反推，可能记错。缓解见 design.md 的核对策略 |
