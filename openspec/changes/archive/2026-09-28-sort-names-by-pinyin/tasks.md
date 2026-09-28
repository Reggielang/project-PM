# Tasks

不写 design.md：一个比较函数换一处调用点，没有要先定的技术选择。

```bash
cd 05-驾驶舱/board && node tests/bridge.test.js
cd 05-驾驶舱/board && python -m pytest tests/ -q
```

## 1. 排序函数

- [x] 1.1 `board.html` 加 `zhSort(list)`：按 `localeCompare(b, 'zh-Hans-CN')` 排，挂到 window 上供桥接层取用；取不到 `localeCompare` 时退回原样不排（不能因为排序把列表弄丢）
- [x] 1.2 补 `bridge.test.js` 用例：一组真实姓名排出来是拼音序（安 蔡 高 黄 黎 龙 鲜 严 张），且不是码点序

## 2. 换掉各处的默认 sort

- [x] 2.1 `board.html`：`optsFor('OWNER')` 人员名册、项目负责人筛选（`owners`）、问题闭环页的责任部门筛选（`respDepts`）
- [x] 2.2 `bridge-grid.js`：`uniqSorted()`（多值列的责任人/责任部门选项、目标名、分组）与 `sampleOpts()`（低基数采样列）
- [x] 2.3 `bridge-ui.js`：问题闭环页重写过的那份责任部门筛选
- [x] 2.4 确认**没碰**科室下拉（`optsFor('DEPT')` 走 `D.depts` 的既有顺序）、月份、年份、项目代码、项目阶段
- [x] 2.5 **弹窗里的展示型名单**（2026-09-28 补）：项目详情弹窗的工艺/质量/药理人员、
      科室下钻弹窗的工艺人员列/质量人员列/「投入人员共 N 人」名单，六处全漏了

## 3. 回归与文档

- [x] 3.1 补用例：责任人多选面板的选项是拼音序；科室下拉仍是一室→二室→…的业务顺序
- [x] 3.2 两套测试全绿，真实输出贴进 `verification.md`
- [x] 3.3 `openspec/references/history/版本迭代.md` 记一条
- [x] 3.4 补一条**扫全文**的用例：`.tech` / `.qa` / `.pharm` / `.people` 附近的
      `join('、')` 必须走过 `zhSort`，新加的人名列表漏排也会红

## 4. 验收

- [x] 4.1 发版后展开责任人多选面板，确认按拼音排
- [x] 4.2 科室筛选仍是「化学研究一室 → 二室 → 三室 → 四室 → 药理室」
