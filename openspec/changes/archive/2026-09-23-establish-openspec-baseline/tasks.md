# Tasks

> 全程不修改 `05-驾驶舱/` 下任何文件。第 3 组的核对只读代码与测试，发现的差异登记进差异表，不在本 change 内修。
>
> 本机有 DLP 透明加密：`openspec` CLI（node）写出的文件用 Git Bash 的 `cat/grep/head` 读到的是密文且 `grep` 静默返回空。读取与搜索 `openspec/` 下 CLI 产物一律走 Python。

## 1. 文档目录迁移

- [x] 1.1 建立 `openspec/references/{requirements,design,history}/` 三个目录，`ls` 确认三个目录存在
- [x] 1.2 删除 `01-需求分析/~$管理驾驶舱系统_用户需求说明书URS_V1.0(1).docx`（Word 锁文件残留，4258 字节），确认该文件不再存在
- [x] 1.3 用 `git mv` 把 `01-需求分析/` 的 5 个文件迁入 `openspec/references/requirements/`，`git status` 显示 5 条 renamed 而非 deleted+untracked
- [x] 1.4 用 `git mv` 把 `02-架构设计/` 的 11 个文件迁入 `openspec/references/design/`，`git status` 显示 11 条 renamed
- [x] 1.5 用 `git mv` 把 `03-任务进度/` 的 3 个文件迁入 `openspec/references/history/`，`git status` 显示 3 条 renamed
- [x] 1.6 确认 `01-需求分析/` `02-架构设计/` `03-任务进度/` 三个空目录已不存在，且 `05-驾驶舱/` `assets/` `README.md` 未被触碰（`git status` 中不出现这三者）
- [x] 1.7 单独提交这一次纯移动（不含任何内容改动），`git show --stat HEAD` 中每一行都是 `=> ` 形式的重命名

## 2. 链接改写与死链清理

- [x] 2.1 改写 `README.md` 第 4 行指向 `02-架构设计/V6驾驶舱后端改造方案.md` 的链接为新路径，点击可达
- [x] 2.2 改写 `openspec/references/history/task-list.md` 中 4 处指向 `../02-架构设计/` 的链接（第 29、183、195、291 行）为新的相对路径
- [x] 2.3 改写 `openspec/references/design/V6驾驶舱后端改造方案.md` 中 2 处目录表述（第 191 行的 `02-架构设计/`、第 442 行已过时的仓库根目录清单，该行还提到早已删除的 `_work` 与 `04-数据处理代码`）
- [x] 2.4 改写 `openspec/references/design/表单表格拆解与自动化规划.md` 第 3 行指向 `01-需求分析/requirements-analysis.md` 的引用
- [x] 2.5 改写 `openspec/references/history/版本迭代.md` 第 6 行指向 `../README.md` 的链接（层级变深，相对路径需调整）
- [x] 2.6 处理 6 处指向已删除目录 `04-数据处理代码/` 的死链（`看板计算口径.md` 5 处、`表单表格拆解与自动化规划.md` 1 处、`项目代码整体架构与数据流.md` 2 处），改为纯文本说明或删除链接语法，保留原文描述
- [x] 2.7 改写 `task-list.md` 中 2 处指向 `../assets/补充文件/` 的链接（第 62、68 行）为新的相对路径
- [x] 2.8 用脚本扫描全仓库 Markdown 的相对链接，输出所有「目标文件不存在」的条目，结果为空
- [x] 2.9 抽查 3 个迁移后的文件跑 `git log --follow`，每个都能追到迁移前的提交历史
- [x] 2.10 单独提交这一次链接改写，`git show --stat HEAD` 中只有 .md 文件内容变更、无重命名

## 3. 逐份核对基线 spec

> 依据优先级：`05-驾驶舱/board/tests/` 的用例 > 代码 > `README.md` > `openspec/references/design/`。
> 每份 spec 核对完，在差异表中记录三类结论之一：**已核实**（指到测试或代码）／**仅文档**（只有 README 支撑，无测试覆盖）／**不符**（与代码事实冲突）。
> 标为「不符」的 Requirement 需在本 change 内改正 spec 文本（改的是对现状的描述，不是改代码）；标为「仅文档」的保留但在差异表中列出。

- [x] 3.1 建立差异表 `openspec/changes/establish-openspec-baseline/verification.md`，含「capability / Requirement / 依据 / 结论」四列，文件存在且表头就位
- [x] 3.2 核对 `auth/dingtalk-sso` 与 `auth/permissions`，依据 `tests/test_session.py`、`tests/test_permissions.py`、`board/auth/`，差异表中这两份的每条 Requirement 都有结论
- [x] 3.3 核对 `auth/field-level-access`，依据 `tests/test_permissions.py`、`tests/test_project_routes.py` 与 `editable_fields_for()` 的实现，确认「服务端校验与网格置灰同源」这条有测试支撑
- [x] 3.4 核对 `board/visibility`，依据 `tests/test_visibility.py` 与 `board/data/visibility.py`，重点确认 `restrict_org_wide()` 覆盖的四张表与 `derive_totals()` 现算的字段清单与 spec 一致
- [x] 3.5 核对 `board/payload`，依据 `tests/test_api.py` 与 `board/data/payload.py`，确认「下发的 edits 恒为空」「截止月压过个人状态」两条有测试
- [x] 3.6 核对 `board/bridge`，依据 `tests/bridge.test.js` 与 `tests/test_api.py` 中盯 `BRIDGE_SCRIPTS` 与 `INIT_ORDER` 一致性的那条用例，确认 spec 里的「顺序表有用例守护」属实
- [x] 3.7 核对 `board/grid`，依据 `tests/bridge.test.js` 与 `board/static/bridge-grid.js`，确认长值列多行输入、换行分隔、整批事务、失败标红四条与实现一致
- [x] 3.8 核对 `datasets/registry`，依据 `board/data/datasets.py` 的 `DATASETS`／`EDITABLE_FIELDS`／字段值域定义与 `tests/test_nodes_dataset.py`，确认 13 张底单及其主键列与 spec 一致
- [x] 3.9 核对 `datasets/row-edit`，依据 `tests/test_dataset_concurrency.py`、`tests/test_system_log.py`、`tests/test_state_routes.py`，确认行版本号 409、批示只增不改、日志按可见范围三条有测试
- [x] 3.10 核对 `datasets/import`，依据 `tests/test_spreadsheet.py`、`tests/test_normalize_issues.py`、`tests/test_load_deviation.py`，确认按主键增改、空值不覆盖、进度条 >1 不再乘三条与实现一致
- [x] 3.11 核对 `datasets/rollback`，依据 `tests/test_load_board_data.py` 与 `scripts/restore_snapshot.py`，确认默认预检、回滚前自建快照、回读核对三条属实
- [x] 3.12 核对 `projects/lifecycle`，依据 `tests/test_projects.py`、`tests/test_project_routes.py`，重点确认「related_codes 减去其它在管项目须按全量项目算」与「软删主键可重建」两条有测试
- [x] 3.13 核对 `projects/derived-fields`，依据 `tests/test_spend.py`、`tests/test_sync_derived_from_projects.py`，确认年度／累计支出口径公式、合并代码归集、孤儿代码上报三条与 `board/data/spend.py` 一致
- [x] 3.14 核对 `projects/priority`，依据 `tests/test_load_priority.py` 与 `scripts/load_priority.py`，确认五列定义、名次为正整数、源表未覆盖项目不被清空三条属实
- [x] 3.15 核对 `km-ledger`，依据 `tests/test_km_routes.py`、`tests/test_km_schema.py`、`tests/test_km_alerts.py`，确认 14 张台账、自动补列幂等、级联软删三条有测试
- [x] 3.16 核对 `ai/insight`，依据 `tests/test_ai_routes.py`，重点确认「缓存键由服务端认定、前端参数不参与」与「未收到终止标记记为失败」两条有专门用例
- [x] 3.17 按差异表结论修正标为「不符」的 spec 文本，修正后差异表中不再有「不符」条目
- [x] 3.18 汇总差异表中「仅文档」条目，在 `verification.md` 末尾列出建议补测试的清单（不在本 change 内实施）

## 4. 项目上下文与事实源收口

- [x] 4.1 在 `openspec/config.yaml` 填入 `context` 字段：技术栈（FastAPI + MySQL + 原生 JS 桥接层 + 单容器部署）、中文文档约定、口径来源优先级（测试 > 代码 > README > 设计文档）。用 Python 读回确认 YAML 可解析且 `context` 为字符串
- [x] 4.2 跑一次 `openspec context --json` 确认 `context` 被正确读取、未超长
- [x] 4.3 在 `README.md` 开头加一段指向 `openspec/specs/` 的说明，写明「行为契约以 spec 为准，README 保留操作性内容」
- [x] 4.4 复核 `README.md`，消除与 spec 冲突的表述，并建立两边的交叉引用。验收：全仓库链接扫描 0 断链，且 verification.md 登记的「README 已过时之处」全部已改

> **4.4 的验收标准在执行中改过。** 原标准是「改完 README 字数应显著下降」。
> 实际读完 1127 行后发现：README 与 spec 重叠的只是行为陈述句，包裹它的是「为什么这么做」
> 和实测数据——而 spec 按规范就是不写理由的。按字数砍会把这部分一起砍掉，
> 例如「展示的数字一律现算」那节里「实测 namedBudget 9548.56 vs 现算 11919.63，
> 差 2371.07 万，那是首次装载写死的快照」这类内容，spec 放不进去、删了就没了。
> 2026-09-23 与用户确认后改为现标准，README 正文不做删减。

## 5. 校验与落盘

- [x] 5.1 跑 `openspec validate --strict`（读输出走 Python），16 份 delta spec 全部通过，无 Purpose 过短告警
- [x] 5.2 跑 `openspec status --change establish-openspec-baseline`，四个 artifact 全部为 done
- [x] 5.3 在 `05-驾驶舱/board` 下跑 `python -m pytest tests/ -q` 与 `node tests/bridge.test.js`，两者全绿——用于证明本 change 确实未触碰代码
- [x] 5.4 `git diff --stat <本 change 起点>..HEAD -- 05-驾驶舱/` 输出为空，确认代码零改动
- [x] 5.5 执行 sync：把 16 份 delta spec 落到 `openspec/specs/`，`openspec list --specs` 列出 16 个 capability
- [x] 5.6 用 Python 抽查 3 份主 spec，确认 `## Purpose` 已被带入、无 `TBD` 占位符残留
- [x] 5.7 归档本 change 到 `openspec/changes/archive/`，`openspec list` 中不再有在途 change
