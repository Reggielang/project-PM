# 实施任务

依据 [design.md](design.md) 与本变更的三个增量规格实施。实际执行命令、结果与限制见 [verification.md](verification.md)；下方为复验命令。

## 1. 统一达成分类与滞后集合

- [x] 1.1 在 `05-驾驶舱/frontend/src/domain/business.ts` 集中年度目标达成分类，按实际完成、目标进行中、同项目未完成任务进行中、原到期规则的优先级判断；补充 `business.test.ts` 的状态组合、跨里程碑多目标、异项目/空代码/关键节点排除、完成日期优先、无计划日与月末边界用例，运行定向 Vitest 验证。
- [x] 1.2 将 `portfolio.overdue` 与 `projectViews.ts` 的 `progressModel.lag` 改为消费统一分类，消除未完成记录残留 `ontime=逾期` 的独立入选分支；用 `business.test.ts`、`projectViews.test.ts` 及相关 `ai.test.ts` 验证集合、计数和本地分析一致，同时验证完成率、按期率与绩效分数未变。

## 2. 对齐业务展示和月报

- [x] 2.1 将 `BusinessTable.tsx`、`ProjectDrawer.tsx` 的达成标签和状态排序接入同一分类，保持原行身份；扩展 `BusinessTable.test.tsx`，必要时增加详情组件用例，验证原始状态不同于显示值时排序仍正确且编辑仍绑定原主键与版本。
- [x] 2.2 更新 `features/projects/CorePage.tsx` 的下钻摘要、甘特滞后标志及总览滞后说明，修订 `RowEditor.tsx` 的状态说明；通过组件断言和第 3.1 项浏览器验收确认标签、计数、颜色、说明一致，页面布局与操作顺序不变。
- [x] 2.3 将 `domain/monthlyReport.ts` 的预览/Word 与 CSV 状态接入统一分类；补充 `monthlyReport.test.ts`，验证报告月份独立于财务月、进行中优先、已完成优先、历史遗留未完成分组保留，并核对三种输出。

## 3. 保存刷新与交付验证

- [x] 3.1 扩展 `05-驾驶舱/board/tests/ant_business_browser_check.py` 的合成数据与接口响应，分别覆盖只改目标状态、只改任务状态、最后一个进行中任务填完成日期、刷新重进，以及状态排序后编辑；运行真实浏览器验收，断言总览/进度清单/详情/甘特/下钻结果，并保留同数据同视口截图及真实输出，不访问或写入生产业务数据。
- [x] 3.2 运行相关前端测试、类型检查和构建；保留现有 `RowEditor`、`DatasetGrid` 与 `BoardProvider` 测试对保存失败、版本冲突、原行身份及快照刷新的覆盖，确认本次没有引入派生状态回写或额外业务请求，记录实际命令、退出码和输出。生产构建若执行则按项目要求使用 Linux 环境。
- [x] 3.3 在 README 的相关业务口径位置补充本次规则，在本变更内交付 `verification.md`，记录已运行用例、截图位置、预期差异、未跑项及未核验的线上状态；执行 OpenSpec 严格校验并检查最终 diff 仅涉及本次范围。

## 4. 验证命令参考

工作目录为 `D:/projects/project-PM/05-驾驶舱/frontend`：

```powershell
npm run test -- business.test.ts projectViews.test.ts ai.test.ts BusinessTable.test.tsx monthlyReport.test.ts RowEditor.test.tsx DatasetGrid.test.tsx BoardProvider.test.tsx --maxWorkers=1
npm run typecheck
npm run build
```

如增加详情组件测试，在上述定向命令中加入该测试文件。浏览器验收前在同一前端目录启动开发服务：

```powershell
npm run dev -- --port 5196 --strictPort
```

另一个终端的工作目录为 `D:/projects/project-PM/05-驾驶舱/board`：

```powershell
python -X utf8 tests/ant_business_browser_check.py
```

工作目录为 `D:/projects/project-PM`：

```powershell
openspec validate fix-goal-achievement-status --strict
```
