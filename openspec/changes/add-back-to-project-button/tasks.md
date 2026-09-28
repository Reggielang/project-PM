# Tasks

```bash
cd 05-驾驶舱/board && node tests/bridge.test.js
cd 05-驾驶舱/board && python -m pytest tests/ -q
```

## 1. 加按钮

- [x] 1.1 `bridge-grid.js` 的 `addRow`：`opts.done` 存在时（即从项目详情进来的），在「新增」旁边加「← 返回项目详情」，点它清掉 `NEW_CTX` 并调 `done()` 重开项目详情
- [x] 1.2 不从项目详情进来的（数据中心网格里的「+ 新增一行」）不出这个按钮——那儿本来就没有要返回的地方

## 1b. 编辑弹窗

- [x] 1b.1 `bridge-projects.js`：包一层 `window.modal` 记住「刚打开的是不是项目详情」，再包 `editGoal` / `editIssue` / `editDev` / `editRisk`——先取再调，因为 native 里那次 `modal()` 会把记录清掉
- [x] 1b.2 `bridge-core.js` 启动顺序加 `addBackToProject`
- [x] 1b.3 补用例：从项目详情点编辑有按钮且点它回到那个项目；从下钻弹窗点编辑**没有**按钮（否则会把人带到一个他没进过的项目）

## 2. 用例

- [x] 2.1 补 `bridge.test.js`：从项目详情点「+ 新增关键节点」，弹窗里有返回按钮；点它**不发** `/api/rows`，且项目详情被重新打开
- [x] 2.2 补一条：数据中心网格里的新增框没有这个按钮

## 3. 回归与文档

- [x] 3.1 两套测试全绿，真实输出贴进 `verification.md`
- [x] 3.2 `openspec/references/history/版本迭代.md` 记一条

## 4. 验收

- [x] 4.1 发版后在项目详情里点「+ 新增年度目标」，点返回，确认回到该项目的详情弹窗
- [x] 4.2 四个入口（关键节点 / 年度目标 / 问题 / 纠偏记录）都试一遍
- [ ] 4.3 在项目详情里双击一行进编辑框，确认也有返回按钮；再从下钻弹窗进编辑框，确认**没有**
