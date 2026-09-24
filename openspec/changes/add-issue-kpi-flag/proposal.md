# Proposal

## Why

问题闭环底单现在没有「这条问题算不算绩效」这一维。要按绩效口径看问题，只能人工从 50 条里挑，
挑完没有地方记，下个月再挑一遍。

## What Changes

- 问题闭环底单新增一列 `inPerf`「纳入绩效考核」，值域是 `是` / `否`。
- 这一列进网格与导入导出（`IMPMAP`），进问题台账表格、编辑弹窗与新增问题表单。
- 问题闭环页的筛选条加一个「纳入绩效考核」。
- 权限与这张底单的其余列一致：有「编辑/导出」就能改，不另加角色锁。

## 本次不做

- **不驱动任何统计**。页头四个 KPI（问题总数 / 已闭环 / 高优先未闭环 / 滞后）的口径一个字不改。
  要另算一组「纳考问题的闭环率」，得先定分母（按科室还是按人、未定的算不算），另开 change。
- **不回填存量 50 条**。留空表示「还没定」，和明确选了「否」不是一回事——一律写「否」会把
  这两种情况糊在一起，之后再也分不开。没有迁移脚本。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

无。这是在现有注册表机制里加一个登记项：`datasets/registry` 的「字段值域按类型校验」「写入字段白名单」
都已经覆盖了它的行为，没有 requirement 发生变化，所以 `.openspec.yaml` 置 `skip_specs: true`。

## Impact

| 层 | 文件 |
|---|---|
| 底单定义 | `05-驾驶舱/board/data/datasets.py`（`EDITABLE_FIELDS["issues"]`、`ENUM_RULES["issues.inPerf"]`） |
| 页面 | `board.html`（`IMPMAP` / `issCols()` / `ISSUE_FIELDS` / `editIssue()` / `saveIssue()` / `newIssue()` / `addIssue()`）、`bridge-ui.js`（问题闭环页的筛选条） |
| 测试 | `tests/test_state_routes.py`、`tests/bridge.test.js` |
| 数据 | 无迁移。存量 50 行这一列为空 |
