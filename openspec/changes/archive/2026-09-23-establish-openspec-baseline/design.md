# Design

## Context

动机见 [proposal.md](proposal.md) 的 Why。这里只记两件约束：

1. **基线 spec 是「反推」出来的，不是设计出来的。** 16 份 spec 的依据按可信度排序是：`05-驾驶舱/board/tests/` 的 22 份用例 > `05-驾驶舱/board/` 代码 > `README.md` > `02-架构设计/` 的设计文档。设计文档写的是当时的方案，与现状可能已经脱节（例如 `V6驾驶舱后端改造方案.md` 第 442 行还提到仓库里有 `_work` 和 `04-数据处理代码`，两者都已不存在）。
2. **OpenSpec 没有「从代码生成基线」的命令。** `openspec sync specs` 只接受某个 change 目录下的 delta spec，所以基线必须以一个 change 的形式走完 propose → sync → archive，才能落到 `openspec/specs/`。这不是绕路，是工具链唯一的入口。

现状盘点：

| 项 | 值 |
|---|---|
| `openspec/specs/` | 空（`openspec list --specs` → `No specs found.`） |
| `openspec/changes/` | 本 change 之前为空 |
| 01-03 三个目录 | 17 个文件，含 4 份非文本资料（.docx ×2、.xlsx ×1、.html ×4） |
| 跨目录引用 | 指向 01-03 的 8 处；指向已删除的 `04-数据处理代码/` 的死链 6 处；指向 `assets/补充文件/` 的 2 处 |
| 代码对文档路径的依赖 | 无。`05-驾驶舱/board/config.py` 只按相对层级上推项目根，不读 01-03 |

## Goals / Non-Goals

**Goals:**

- 16 份 delta spec 的每一条 Requirement 都能指回一份可验证的依据（测试用例编号、代码位置或 README 章节），使后续核对不靠记忆。
- 文档目录按**内容类型**而非交付阶段组织，且迁移后仓库内无死链。
- 迁移用 `git mv`，文件历史可 `--follow` 追踪。

**Non-Goals:**

- 不改 `05-驾驶舱/` 任何代码、配置与测试。
- 不修正 spec 与现状不符之处。核对中发现的差异只登记，改不改是下一个 change 的事。
- 不把 `02-架构设计/` 的设计文档改写成 spec。它们是历史决策记录，保留原样。
- 不动 `assets/`（看板原始副本与补充文件，与文档体系无关）。

## Decisions

### D1. 基线走一个 change，而不是手写 `openspec/specs/`

**选它**：手写 `openspec/specs/` 会绕开 `openspec validate` 的 delta 校验，且 `changes/archive/` 里不会留下「这份基线是什么时候、依据什么建立的」。走 change 则 archive 之后基线与它的由来一起留档。

**代价**：多一步 sync + archive。

**备选**：直接手写 `openspec/specs/` —— 快，但基线的来源在仓库里不可考。

### D2. 能力按**行为域**切，不按代码目录切

16 个 capability 中有几处刻意与代码结构错开：

| capability | 与代码结构的差异 | 理由 |
|---|---|---|
| `projects/derived-fields` | 合并了「派生列跟随」与「月度投入加和」两块代码 | 对外都是「这一列不是人填的，是算出来的」，同一类行为契约；分开会让「哪些列不可手填」这条规则落在两份 spec 里 |
| `auth/field-level-access` | 单独成一份，而非并入 `auth/permissions` | 它是列级判据，与行级的可见范围是两条正交的规则；合并会让「能看见 ≠ 能改」这条边界模糊 |
| `board/bridge` | 记的是「不改看板源码」这个兼容性约束本身 | 换新版看板副本时，这份 spec 就是验收清单 |

**备选**：按代码目录一一对应（`auth/` `data/` `api/` `static/`）—— 结构清楚，但 spec 会随重构而失效，违背「实现可变而行为不变」的判据。

### D3. delta spec 只写可观测行为，内部函数名进 design 或 tasks

写 spec 时统一用接口路径、底单名、角色名、权限位这类对外契约；`editable_fields_for()`、`restrict_org_wide()` 这类内部名只出现在 tasks 的核对依据列里。

**代价**：核对时要多一跳（从 spec 的 Requirement 找到 tasks 里的依据行）。这一跳由 tasks.md 的核对表承担。

### D4. 文档目录按内容类型重组

```
openspec/references/
├── requirements/     ← 01-需求分析/ 全部
├── design/           ← 02-架构设计/ 全部
└── history/          ← 03-任务进度/ 全部
```

保留 `README.md` 在仓库根，仍是项目总览与运维手册。

**为什么是 `openspec/references/` 而不是仓库根的 `docs/`**：这三批材料此后的唯一用途是给 spec 提供溯源依据，放在 `openspec/` 下能表明它们与 specs 的从属关系；放 `docs/` 会让人以为是面向使用者的文档。

**代价**：`openspec/` 目录不再只含 OpenSpec 工具链自身的产物。`openspec` CLI 不扫描 `references/`，不会干扰命令。

**备选**：01-03 原地保留只加回链 —— 零风险，但没有完成「按规范整理文件」这件事。

### D5. `.docx` / `.xlsx` / `.html` 随原目录一起迁，不另设附件区

`01-需求分析/` 的 URS 文档、`02-架构设计/` 的字段设计表、几份 HTML 报告都按原文件名迁入对应子目录。

**为什么不单独建 `attachments/`**：它们与同目录的 .md 是同一件事的不同载体（URS 的 docx 与 requirements-analysis.md 讲同一批需求），拆开反而要靠命名去维持关联。

顺带清掉 `01-需求分析/~$管理驾驶舱系统_用户需求说明书URS_V1.0(1).docx` —— Word 的锁文件残留，4258 字节，不是内容。

### D6. 迁移与内容改写分成两次提交

第一次提交只做 `git mv`，不动任何文件内容；第二次提交改链接。

**理由**：`git log --follow` 在「移动 + 改内容」同一次提交时相似度检测容易失败，文件历史会断。分开之后两边都干净。

### D7. `config.yaml` 的 `context` 只写约束，不写教程

填入技术栈、中文文档约定、以及**口径来源优先级**（测试 > 代码 > README > 设计文档）。后者是这个项目特有的、不写下来下次就会重新争论的判断。

不写目录结构与命令用法 —— 那些 `README.md` 里有，重复一份会漂。

## Risks / Trade-offs

| 风险 | 缓解 |
|---|---|
| **spec 记错了现状**，把 README 里已经过时的描述当成事实固化下来 | tasks.md 的核对表逐条把 Requirement 指到测试用例或代码位置；指不到的标为「未核」，不进 `openspec/specs/`，留在 change 里等下一轮 |
| **spec 与现状不符但没被发现**，下一个 change 基于错基线做 delta | 优先以 `tests/` 为依据。22 份用例覆盖了权限、可见范围、并发、导入、支出加和等主要行为，这些是执行过的事实 |
| **迁移断链**，某处引用改漏 | 迁移后跑一次全仓库相对链接扫描，把「链接目标文件不存在」的全部列出来；已知的 6 处 `04-数据处理代码/` 死链在迁移前就已存在，一并清理 |
| **迁移丢历史**，`git log --follow` 追不到 | D6 的两次提交策略；迁移后抽查 3 个文件验证 `--follow` 能追到迁移前的提交 |
| **README 与 spec 两份事实源漂移** | README 中与 spec 重复的行为描述段落改为指向 spec；README 保留「怎么跑、怎么部署、怎么回退」这类 spec 不承载的操作性内容 |
| **DLP 透明加密**：`openspec` CLI（node）写的文件在 Git Bash 下读到的是密文，`grep` 会静默返回空 | 所有对 `openspec/` 下 CLI 产物的读取与搜索走 Python，不用 Git Bash 文本工具 |

## Migration Plan

1. `git mv` 三个目录到 `openspec/references/` 下，删除 Word 锁文件残留。单独提交。
2. 改写 8 处指向 01-03 的引用、1 处 `../README.md`、6 处 `04-数据处理代码/` 死链、2 处 `assets/补充文件/` 链接。单独提交。
3. 全仓库相对链接扫描，确认无「目标不存在」。
4. 抽查 3 个文件的 `git log --follow`，确认历史连续。
5. 填 `config.yaml` 的 `context`。
6. 逐条核对 16 份 spec，产出核对表。
7. `openspec validate --strict`，然后 sync + archive。

**回滚**：第 1、2 步各是一次独立提交，`git revert` 即可。第 5 步之后的产物都在 `openspec/` 下，删目录即回到当前状态。

## Open Questions

- `assets/` 目录（看板 V6 原始副本 + 补充文件）是否也纳入 `openspec/references/`。它被 `board/static/board.html` 的来源说明引用，但本身不是文档。本轮按 Non-Goals 不动它，不影响 specs 与任务拆分。
