# Tasks

> 本次触及金额展示与可写字段白名单。按项目约定，每组改完要给出验证命令**和它的真实输出**；
> 第 1 组是只读比对，必须先做——它是判断「现算之后哪些数会变」的唯一依据。

## 1. 先摸清现算会改变什么（只读，不写库）

- [x] 1.1 写一个只读脚本 `scripts/audit_budget_rate.py`：读全部在管项目，输出 `code / totB / totS / 存量totR / 现算totR / 差值`，默认不写库、不加任何写参数。运行后确认脚本本身无写操作（`grep -n 'replace_dataset\|save_file\|apply_row_edits' scripts/audit_budget_rate.py` 为空）
- [x] 1.2 跑一遍并把结果存成清单，报出三类：存量与现算不一致的、`totB` 为空却有存量比率的（幽灵值）、比率超过 500% 的（疑似预算基数录错）。输出行数与各类计数贴进验证记录
- [x] 1.3 单独确认 `SU083-A`：列出它的 `totB`、`totS`、`pre`、以及月度底单里归到它名下的全部行与合计，判断 1141.1% 是真超支还是分母偏小。结论写进验证记录（**只出结论，不改数据**）

## 2. 服务端：不再产出与接受 totR

- [x] 2.1 `data/spend.py` 的 `SPEND_FIELDS` 去掉 `totR`，`recompute()` 不再计算 `rate`，连同 `if budget else project.get("totR")` 这个保留旧值的分支一起删掉。验证：`python -m pytest tests/test_spend.py -q` 全绿
- [x] 2.2 在 `tests/test_spend.py` 补用例：重算结果里不含 `totR`；且 `totB` 为空的项目不会被带上任何比率。验证：新用例通过，且把 `SPEND_FIELDS` 改回含 `totR` 时该用例变红
- [x] 2.3 `data/datasets.py` 的 `EDITABLE_FIELDS["projects"]` 移除 `totR`。验证：`python -m pytest tests/test_state_routes.py -q` 全绿
- [x] 2.4 在 `tests/test_state_routes.py` 补用例：`POST /api/edits` 带 `totR` 被按未登记字段拒绝（422）。验证：新用例通过，且把 `totR` 加回白名单时该用例变红
- [x] 2.5 在 `data/datasets.py` 的字段定义处给 `totR` 标注「死列：不再写入也不再读取，值由前端现算」。验证：注释就位，`grep -n 'totR' data/*.py api/*.py` 里不再有写入点

## 3. 桥接层：现算并接管四个读取点

- [x] 3.1 在 `bridge-core.js` 预载阶段把每个项目行的 `totR` 就地改写为现算值（`totB` 有值且 `totS` 非空时算，否则置 `null`）。验证：`node tests/bridge.test.js` 全绿
- [x] 3.2 把这一步登记进 `INIT_ORDER`，排在 `applyPermissions` 与 `render` 之前。验证：`node tests/bridge.test.js` 全绿，且 `python -m pytest tests/test_api.py -q` 里盯两份清单一致性的那条用例仍通过
- [x] 3.3 在 `bridge.test.js` 补用例：改了 `totB` 之后重新预载，`D.projects` 上的使用率跟着变；`totB` 清空后该项目的使用率为 `null`；库里存着的旧比率不再出现。验证：新用例通过，且把 3.1 的改写去掉时全部变红
- [x] 3.4 在 `bridge.test.js` 补用例：成本页的超支筛选、TOP15 图、下钻表三处读到的都是现算值（与 `totS/totB` 一致）。验证：新用例通过
- [x] 3.5 桥接层在拦截写入时把 `totR` 从提交的 patch 里剥掉。**实施中发现任务清单漏了这一步**：`saveProject()` 会把它自己算的 `totR` 一起提交，白名单移除后整批编辑会 422，项目详情弹窗保存直接打挂。spec 要求服务端拒绝未登记字段，那前端就必须不发。验证：`node tests/bridge.test.js` 全绿
- [x] 3.6 在 `bridge.test.js` 补用例：项目详情弹窗保存时提交的 patch 里没有 `totR`，其余字段一个不少。验证：新用例通过，且去掉剥离逻辑时变红

## 4. 明细段补金额

- [x] 4.1 `bridge-ai.js` 的项目明细行在 `立项预算使用率%` 之前插入 `立项总预算` 与 `项目累计支出` 两列，表头同步。验证：`node tests/bridge.test.js` 全绿
- [x] 4.2 补用例：明细行里比率与同行两个金额自洽（`累计支出 / 总预算 × 100` 等于该行比率）；`totB` 为空的行比率为 `-` 而金额列仍给出。验证：新用例通过
- [x] 4.3 实测六个分析面板的 prompt 长度与对话上下文长度，确认仍在 `MAX_PROMPT_CHARS` 与 `MAX_CONTEXT_CHARS` 之下。把六个数贴进验证记录

## 5. 上下文额度：身份类先保底

- [x] 5.1 `bridge-ai.js` 把上下文分配改成两档：口径摘要与「科室与主任名单」先扣额度，其余段用剩余额度按现有顺序竞争。验证：`node tests/bridge.test.js` 全绿
- [x] 5.2 补用例：把额度压到只够装一两段时，科室与主任名单仍在上下文里，被丢掉的是排在后面的明细段。验证：新用例通过，且改回单档分配时变红
- [x] 5.3 补用例：人员名册（变长）仍在竞争档，额度不足时可以被丢弃，不因保底而挤掉项目明细。验证：新用例通过

## 6. 防编造人名

- [x] 6.1 服务端 system prompt 增加一条：回答中的人名必须来自上下文；没有对应信息就说「数据中未提供」，不得从其它字段推测。验证：`python -m pytest tests/test_ai_routes.py -q` 全绿
- [x] 6.2 在 `tests/test_ai_routes.py` 补用例：断言送出的 system prompt 里含这条约束，且它由服务端注入、前端传什么都盖不掉。验证：新用例通过
- [x] 6.3 记录这条约束的局限：它是提示词约束不是可强制的检查，用例只能覆盖「约束有没有送出去」，不能证明模型不编造。写进验证记录

## 7. 收尾核对

- [x] 7.1 跑全量：`cd 05-驾驶舱/board && python -m pytest tests/ -q` 与 `node tests/bridge.test.js`，两者全绿，贴出真实计数
- [ ] 7.2 本地起服务（`BOARD_AUTH_ENABLED=false`）打开成本页，核对 1.2 清单里差异最大的 3 个项目：页面显示值等于现算值
- [ ] 7.3 本地打开 AI 助手抽屉，问「哪些项目立项预算超支了？分别超了多少」，确认回答给得出绝对金额，且不出现上下文之外的人名。把回答原文贴进验证记录
- [x] 7.4 把 1.2 的差异清单整理成一页说明（哪些项目的使用率会变、变多少、为什么），随本次变更给到 PMO
- [x] 7.5 在 README 的「各表结构」小节把 `projects.totR` 标注为死列；在 `openspec/references/history/版本迭代.md` 记一条本批次，写清「改了什么、为什么、怎么验证的」
- [x] 7.6 `openspec validate --changes --strict` 通过，`openspec status --change fix-budget-rate-source` 四个 artifact 全 done
