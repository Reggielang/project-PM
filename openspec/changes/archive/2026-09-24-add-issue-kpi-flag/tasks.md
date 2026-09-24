# Tasks

不写 design.md：一个枚举列加一个筛选，没有要先定的技术选择。

测试命令：

```bash
cd 05-驾驶舱/board && python -m pytest tests/ -q
cd 05-驾驶舱/board && node tests/bridge.test.js
```

## 1. 底单定义

- [x] 1.1 `data/datasets.py`：`EDITABLE_FIELDS["issues"]` 加 `inPerf`，`ENUM_RULES` 加 `"issues.inPerf": {"values": ("是", "否")}`；跑 `pytest tests/test_state_routes.py -q` 确认字段白名单与值域用例通过
- [x] 1.2 新增 pytest 用例：改 `inPerf` 为「是」被放行、写「随便填」被 422 且理由点名这一列；两条都绿

## 2. 页面

- [x] 2.1 `board.html` 的 `IMPMAP`：问题闭环底单加 `'纳入绩效考核': 'inPerf'`；打开数据中心问题闭环网格，确认多出这一列且是下拉（值域已登记，`colsOf()` 自动给选项）
- [x] 2.2 `board.html` 的 `issCols()`：在「状态」后、「进度详情」前插一列，空值显示为灰色「未定」——空和「否」不是一回事，糊成一样之后再也分不开
- [x] 2.3 `board.html`：`ISSUE_FIELDS` 加这一项，`editIssue()` 弹窗加一个下拉（空 / 是 / 否），`saveIssue()` 跟着读它；改一条问题确认操作日志记到字段级
- [x] 2.4 `board.html`：`newIssue()` 表单加同一个下拉，`addIssue()` 把它放进 payload
- [x] 2.5 `bridge-ui.js` 的 `pgIssues()`：筛选条加「纳入绩效考核」多选，并入 `rows` 的过滤条件与「清除筛选」的键列表

## 3. 回归

- [x] 3.1 新增 `bridge.test.js` 用例：台账多出这一列、空值显示「未定」、按它筛得出结果、清除筛选带上这个键；`node tests/bridge.test.js` 全绿
- [x] 3.2 两套测试全绿，把真实输出贴进 `verification.md`
- [x] 3.3 更新 `README.md` 的底单列清单与 `openspec/references/history/版本迭代.md`

## 4. 验收

- [x] 4.1 发版后在问题台账里改一条为「是」、再按它筛一次，确认筛得出来且刷新后还在
- [x] 4.2 导出问题闭环底单 CSV，确认表头有「纳入绩效考核」且值能原样回导
