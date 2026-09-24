# Tasks

测试命令（全程用这两条验证）：

```bash
cd 05-驾驶舱/board && python -m pytest tests/ -q
cd 05-驾驶舱/board && node tests/bridge.test.js
```

## 1. 优先度三列下线

- [x] 1.1 `data/datasets.py`：从 `EDITABLE_FIELDS["projects"]` 与 `ROLE_LOCKED_FIELDS["projects"]` 去掉 `prioRaw` / `prioCN` / `prioCNRaw`，删掉 `FIELD_RULES` 里的 `prioCN` 规则；跑 `pytest tests/test_state_routes.py -q` 确认字段白名单用例通过
- [x] 1.2 `board.html`：`IMPMAP` 的项目主数据去掉「优先度原文 / 中国市场排序 / 中国市场排序原文」三列，`NUMF` 去掉 `prioCN`；打开数据中心项目主数据网格，确认列数从 30 变为 27
- [x] 1.3 `board.html`：`prioCell()` 去掉 `prioRaw` 分支（名次为空即显示空），`prioOf()` 的判定只看 `prio`，`withCtx()` 不再抄 `prioRaw`，项目详情弹窗的「优先度排序」行去掉「中国市场」那一段；跑 `node tests/bridge.test.js` 确认相关用例通过
- [x] 1.4 `scripts/load_priority.py`：`PRIO_FIELDS` 收成 `("prio", "prioCat")`，`as_rank()` 不再返回原文、改为把认不出数字的项目收进清单，导入结束时与「归一不中的代码」一起汇总打印；跑 `pytest tests/test_load_priority.py -q`
- [x] 1.5 更新 `tests/test_load_priority.py` 与 `tests/bridge.test.js` 里含 `prioCN` / `prioCNRaw` / `prioRaw` 的夹具与断言，补一条「文字名次进上报清单、不落库」的用例；两套测试全绿

## 2. 年度目标删「源表目标值」

- [x] 2.1 `data/datasets.py`：`Dataset("goals", ("code", "goal"), True)`；跑 `pytest tests/ -q` 看哪些用例因主键变化而失败，作为后续改动的清单
- [x] 2.2 `data/visibility.py`：`recount_achieve()` 的配对键从 `(srcGoal, big)` 改为 `(goal, big)`；跑 `pytest tests/test_visibility.py -q`
- [x] 2.3 `board.html`：`gKey()` 改用 `goal`，`achieveNow()` 的 `map` 键改为 `goal + '|' + big`，`IMPMAP` 的年度目标明细底单去掉「源表目标值」列，三处 `g.goal || g.srcGoal` 简化为 `g.goal`
- [x] 2.4 `bridge-import.js`：`MERGE_KEYS.goals` 改为 `['code', 'goal']`；跑 `node tests/bridge.test.js` 确认导入合并用例通过
- [x] 2.5 更新 `tests/bridge.test.js`、`tests/test_visibility.py`、`scripts/render_probe2.js` 里的 `srcGoal` 夹具；两套测试全绿

## 3. 年度目标类型开维护入口

- [x] 3.1 `data/datasets.py`：`Dataset("achieve", ("goal", "big"), False)`；`EDITABLE_FIELDS["achieve"] = {"group"}`（`goal`/`big` 是主键，建行可写、建成锁死；`planN` 现算，不可写）、`ROLE_LOCKED_FIELDS["achieve"] = {"goal","big","group"}`、`ROLE_LOCKED_REASON["achieve"]`，并补 `achieve.big` 值域与 `planN` 格式规则
- [x] 3.2 `data/payload.py`：`EDITABLE_DATASETS` 加入 `achieve`；`api/routes_state.py`：`DELETABLE_DATASETS` 加入 `achieve`
- [x] 3.3 `board.html`：`IMPMAP` 新增 `'年度目标达成汇总底单'`（列序：年度目标 / 项目大类 / KPI分组 / 计划），`bridge-import.js` 的 `MERGE_KEYS.achieve = ['goal', 'big']`
- [x] 3.4 新增 pytest 用例：非管理角色写 `achieve` 被 403、写 `planN` 被 422、管理员新增与软删各一条；`pytest tests/test_state_routes.py -q` 全绿
- [ ] 3.5 启动本地服务，在数据中心打开「年度目标达成汇总底单」，手工新增一行并保存，确认年度目标达成明细随即多出一行且计划数为 0

## 4. 年度目标的四个参照列改下拉

- [x] 4.1 `bridge-grid.js`：给 `SPEC` 加「按本行某列收窄」的依赖声明，选项在渲染单元格时按行现算，不在 `colsOf()` 里算死
- [x] 4.2 `bridge-grid.js`：`goals.goal` 与 `goals.group` 挂到该机制上，选项从 `D.achieve` 现取，`goal` 按同行 `big` 收窄
- [x] 4.3 `bridge-grid.js`：`goals.big` / `goals.sub` 挂到该机制上，依赖同行 `code`，选项取 `projOf(code)` 上的那一个值；`data/datasets.py` 的 `ENUM_RULES` 补 `goals.big` / `goals.sub` 作为服务端值域兜底
- [x] 4.4 `data/datasets.py`：新增 `CREATE_ONLY_FIELDS`（建行可写、建成锁死）与 `creatable_fields_for()`；`goals` 登记 `name` `big` `sub` `dept` `owner` `group` `inKpi` `planFirst`。`api/routes_state.py` 的 `_check_fields` 建行分支改用这个并集
- [x] 4.5 `api/routes_board.py`：`createFields` 按注册表算出并下发给有建行专用列的底单，`requiredFields` 给 `goals` 补 `code` / `goal`；`bridge-grid.js` 的 `createCols()` 改成按网格列序过滤下发清单，新增对话框的「只有新增这一次能填」提示按实际出的列算
- [x] 4.6 新增 pytest 用例：建一条年度目标带上 `big`/`group`/`inKpi` 被放行、建成之后再改这几列被拒、不在三类里的字段名仍被拒；`pytest tests/test_state_routes.py -q` 全绿
- [x] 4.7 新增 `bridge.test.js` 用例：选项随 `achieve` 变化、`goal` 按大类收窄、`big`/`sub` 按项目收窄、存量值不在选项里仍保留不清空、新增表单只出下发清单里的列；`node tests/bridge.test.js` 全绿
- [ ] 4.8 打开年度目标底单的新增对话框，确认「项目大类 / 项目子类 / 年度目标 / KPI分组」四格都是下拉、选定项目代码后大类子类随即跟上，且填满提交能建成一行

## 5. 原文列改名

- [x] 5.1 `board.html` 的 `IMPMAP`：`nodes` 的「状态原文」改「状态说明」、「起止时间(PPT原文)」改「起止时间」，`deviation` 的「预计完成时间(原文)」改「预计完成时间说明」；改完确认同一张底单内无重名键（`Object.keys(cfg.m).length` 与手数的列数相等）
- [x] 5.2 `board.html`：节点表列标题 `起止时间（PPT原文）` 改 `起止时间`，节点 tooltip 的 `PPT原文：` 前缀改 `起止时间：`，`DEV_FIELDS` 里 `actDueRaw` 的标题改「预计完成时间说明」
- [x] 5.3 加一条源码级用例守住「同一底单内列名两两不同」与这三列的新名（IMPMAP 解析完就看不出重名了，只能盯源码）；列数核对：nodes 14 列、deviation 13 列，与改名前一致。导出表头无需另测——`csvForType()` 的表头就是 `Object.keys(IMPMAP[type].m)`，与网格列同一个来源

## 6. 迁移脚本

- [x] 6.1 写 `scripts/migrate_drop_priority_cols.py`：摘掉 `projects` 每行的三个键，默认预检、`--commit` 才写、覆盖前存快照；预检输出应为「76 行待改写，其中 prioCN 20 行、prioCNRaw 22 行有值」
- [x] 6.2 写 `scripts/migrate_goal_key.py --backfill`：`goals` 中 `goal` 为空的行用 `srcGoal` 回填，并把 `sub` 与所属项目不一致的行对齐到项目主数据；预检输出应为「25 行待回填、新增 13 种目标名；3 行子类待对齐（LA114 普通制剂 → 复杂制剂）」并逐条列出
- [x] 6.3 给 `migrate_goal_key.py` 加 `--rekey`：删 `srcGoal` 列、`row_key` 改为 `项目代码|年度目标`，**同事务**按旧键→新键映射改写 `board_row_edits` 与 `board_row_history`；预检输出应为「基线 96 行、覆盖层 2 行、留痕 43 行待改写，0 主键冲突」。实际验证方式：直接跑 `--rekey` 会被顺序护栏挡下（回填未提交，25 行 goal 为空，这是对的），改为把回填结果在内存里喂给 `plan_rekey()`，得到「96 行 / 71 行需改键 / 96 个唯一新键 / 0 冲突 / 两张附属表 45 行全部映射得中」
- [ ] 6.4 `--rekey` 写完立即回读核对三张表的行数与键集合，任一不一致则报错退出（事务回滚）；在测试库上跑一次完整的 `--commit` 并核对输出
- [x] 6.5 写 `scripts/migrate_achieve_key.py`：`achieve` 7 行删 `srcGoal` 列、`row_key` 改为 `年度目标|大类`；预检输出应为「7 行待改写，0 冲突，附属表 0 行」

## 7. 回归与文档

- [x] 7.1 两套测试全绿：`python -m pytest tests/ -q` 与 `node tests/bridge.test.js`，把真实输出贴进 `verification.md`
- [x] 7.2 更新 `README.md`：底单列清单去掉三列与「源表目标值」，`achieve` 从「整表不可写」改为「可维护、`planN` 现算」，主键规则一节补 `goals` 与 `achieve` 的新键
- [x] 7.3 更新 `openspec/references/history/版本迭代.md`，记一条本次变更

## 8. 上线序列

- [x] 8.1 依次执行 `migrate_drop_priority_cols.py --commit`、`migrate_goal_key.py --backfill --commit`；核对回填出来的 13 种目标名与 3 行子类对齐无误后再继续
- [x] 8.2 执行 `migrate_goal_key.py --rekey --commit` 与 `migrate_achieve_key.py --commit`，核对三张表回读结果
- [ ] 8.3 发版，随即验收：项目主数据网格 27 列、年度目标网格无「源表目标值」且四个参照列为下拉、达成明细 7 行数字与迁移前一致
- [ ] 8.4 在「年度目标达成汇总底单」新增「启动中试(制剂)/制剂/启动中试」与「启动中试(原料药)/原料药/启动中试」两行，确认达成明细多出两行
