# Tasks

不写 design.md：一处补配置、两处换控件、一处删符号。唯一有取舍的是「年度目标必须允许手输」，
写在 proposal 的 Assumptions 里。

测试命令：

```bash
cd 05-驾驶舱/board && python -m pytest tests/ -q
cd 05-驾驶舱/board && node tests/bridge.test.js
```

## 1. 新增对话框不再出现「计划数」

- [x] 1.1 `api/routes_board.py`：`createFields` 的计算范围从「有建行专用列的底单」扩到**注册表里的全部底单**，`achieve` 的清单是 `goal` / `big` / `group`，不含 `planN`；顺带给 `canCreate()` 加一道闸——建行一个字段都不收的底单（`cost` / `directives`）不再给新增入口，否则会弹出一张空表单
- [x] 1.2 `bridge-grid.js` 的新增对话框提示：不再把只读列一律叫「主键列」，按实际分两类说——主键列建成后不可改、现算列从来不可填
- [x] 1.3 补 `tests/test_api.py` 用例：下发的 `createFields.achieve` 等于 `creatable_fields_for('achieve')`，且**不含 `planN`**
- [x] 1.4 补 `bridge.test.js` 用例：achieve 新增对话框里没有 `gn_planN` 这一格

## 2. 年度目标改成可筛选、可输入的下拉

- [x] 2.1 `bridge-grid.js`：给 `achieve.goal` 挂一个「可输入 + 带选项」的控件（input + datalist），选项 = 年度目标底单里已有的目标名 ∪ 达成汇总已登记的，去重排序
- [x] 2.1b `achieve.group` 挂到同一机制上：它原来走 SAMPLED 采样，只给得出已有的三个分组，新目标类型的新分组打不进去
- [x] 2.2 补 `bridge.test.js` 用例：选项含年度目标底单里的名字；KPI分组也是可输入的下拉；**输入一个选项里没有的新名字与新分组仍能提交**——这是新目标类型的唯一入口，锁死就再也建不了

## 3. 责任人 / 责任部门改成多选

- [x] 3.1 `bridge-grid.js`：写一个多值列的多选控件，选中项按顿号拼接、去重；存量值不在选项里的仍列出可选
- [x] 3.2 `issues.resp` 选项 = 人员名册姓名 ∪ 本底单 `resp` 里出现过的名字（实测 31 个，其中 21 个不在名册），去重
- [x] 3.3 `issues.respDept` 选项 = 科室编制 ∪ 本底单 `respDept` 里出现过的值，去重
- [x] 3.4 补 `bridge.test.js` 用例：改一个含 6 人的责任人，其余 5 人仍在；选重复只存一次；名册外的名字可以重新选中
- [x] 3.5 打开问题闭环网格，确认这两列是多选、改完保存回读值仍是顿号拼接

## 4. 表头去掉 ✎

- [x] 4.1 `bridge-grid.js:664`：表头不再追加 ✎；可改与否仍由灰底与列头提示区分
- [x] 4.2 补一条用例守住表头里不再出现 ✎（避免日后又加回来）

## 5. 回归与文档

- [x] 5.1 两套测试全绿，真实输出贴进 `verification.md`
- [x] 5.2 `openspec/references/history/版本迭代.md` 记一条，写明「新增表单只出服务端收的列」这条规则 `achieve` 漏配过

## 6. 验收

- [x] 6.1 打开年度目标达成汇总底单的新增对话框，确认没有「计划数」这一格，提示文案不再说它是主键列
- [x] 6.2 在「年度目标」那一格里既能从下拉选、也能打一个全新的名字
- [x] 6.3 在问题闭环网格里改一条含多人的责任人，确认是多选、保存后人没少
- [x] 6.4 所有底单网格的表头都没有 ✎ 了
