# 验证记录：年度目标达成情况

日期：2026-11-20。变更：`fix-goal-achievement-status`。

## 结果

本地实现与相关回归通过。年度目标自身为进行中，或同项目任一未完成进度计划任务为进行中时，未完成目标显示进行中并从滞后集合排除。实际完成日期优先，滞后完成仍保留在进度页滞后清单中。

本记录只证明本地源码、合成快照及模拟接口行为。未提交、未部署、未归档，未访问或修改生产业务数据，未核验线上版本。没有数据库、迁移、API 或权限变更。

## 覆盖范围

| 验证内容 | 结果与证据 |
|---|---|
| 状态优先级 | 实际完成优先于目标/任务进行中；目标自身进行中、仅任务进行中、未完成记录残留逾期字段均有单测 |
| 任务关联 | 非空项目代码精确匹配，跨里程碑作用于同项目多个未完成目标；异项目、空代码、已完成任务、关键节点不作依据 |
| 日期边界 | 保留计划最晚/最早日期、月末截止、无计划日规则；月报使用报告月而非看板截止月 |
| 集合与统计 | 总览只计滞后；进度清单计滞后及滞后完成；完成率、按期率和绩效分数保持原算法；本地分析随统一集合更新 |
| 表格与编辑 | 业务表格和项目详情按派生状态显示及排序；组件与浏览器断言排序后编辑仍提交原行主键和版本 |
| 保存与刷新 | 分别只修改目标状态、只修改任务状态，填/清任务完成日期，刷新重进后验证总览、清单、甘特与下钻摘要 |
| 写入边界 | 浏览器共 9 次明确触发的合成业务写入，其中本次新增 7 次；未出现派生状态自动回写和额外业务请求 |
| 月报 | 预览、Word 内容与 CSV 使用同一分类；历史遗留未完成分组保留进行中事项 |
| 既有保护 | 运行 RowEditor、DatasetGrid、BoardProvider 相关测试，覆盖原行身份、版本、保存失败和刷新；未改保存流程 |
| 布局 | 核心业务页及工程页在 1440、1280、768 三种宽度运行浏览器检查；进度页同数据同视口截图人工对照，布局和列结构保持，行数/标签/颜色按新口径变化 |

## 实际命令及输出

以下命令均已执行。输出保留结果摘要；所有最终命令退出码均为 0。

### 相关前端回归

工作目录：`D:/projects/project-PM/05-驾驶舱/frontend`。

```powershell
npm run test -- business.test.ts projectViews.test.ts ai.test.ts BusinessTable.test.tsx monthlyReport.test.ts RowEditor.test.tsx DatasetGrid.test.tsx BoardProvider.test.tsx --maxWorkers=1
```

实际输出：

```text
 Test Files  10 passed (10)
      Tests  66 passed (66)
   Start at  17:11:36
   Duration  104.81s (transform 1.11s, setup 4.11s, import 29.85s, tests 48.77s, environment 18.56s)
```

Vitest 文件名过滤同时匹配相关 KM 测试，因此实际执行 10 个测试文件。没有运行全部前端测试套件。

首次使用相同文件过滤和 `--maxWorkers=2`、与浏览器/构建并行运行时，退出码为 1，输出为：

```text
FAIL src/components/RowEditor.test.tsx > 新建与项目编辑弹窗 > 后台快照和行版本更新不替换已打开弹窗的原版本或输入
Error: Test timed out in 15000ms.
 Test Files  1 failed | 9 passed (10)
      Tests  1 failed | 65 passed (66)
   Start at  17:03:55
   Duration  121.31s
```

没有修改该用例或提高超时。单独复跑命令：

```powershell
npm run test -- RowEditor.test.tsx --maxWorkers=1
```

退出码 0，实际输出：

```text
 Test Files  2 passed (2)
      Tests  10 passed (10)
   Start at  17:06:09
   Duration  63.09s (transform 481ms, setup 1.23s, import 11.95s, tests 42.15s, environment 6.11s)
```

随后在没有同时运行浏览器与构建的情况下完成上面的 66/66 串行回归。首次超时的具体原因未另行定位。

### 类型检查

同一前端目录：

```powershell
npm run typecheck
```

退出码 0，实际输出：

```text
> pm-board-frontend@0.1.0 typecheck
> tsc --noEmit
```

### 本机构建检查

同一前端目录：

```powershell
npm run build
```

退出码 0，实际输出：

```text
> pm-board-frontend@0.1.0 build
> tsc --noEmit && vite build
vite v7.3.7 building client environment for production...
✓ 1608 modules transformed.
rendering chunks...
computing gzip size...
dist/.vite/manifest.json            0.19 kB │ gzip:   0.14 kB
dist/index.html                     0.44 kB │ gzip:   0.31 kB
dist/assets/index-BsCzgjCj.css     43.09 kB │ gzip:   9.27 kB
dist/assets/index-BnvZliRM.js   1,650.77 kB │ gzip: 539.34 kB
(!) Some chunks are larger than 500 kB after minification.
✓ built in 21.46s
```

保留大于 500 kB 的打包告警，未借本次改动拆包。本次是 Windows 本机编译验证，未生成或发布 Linux 生产部署产物；发布时仍需遵守项目的 Linux 构建要求。

### 真实浏览器与模拟接口

前端目录启动本次开发服务：

```powershell
npm run dev -- --port 5196 --strictPort
```

在 `D:/projects/project-PM/05-驾驶舱/board` 执行：

```powershell
python -X utf8 tests/ant_business_browser_check.py
```

退出码 0，实际输出：

```text
Ant Design business browser checks: PASS
{"checks": ["核心六页与工程页三种宽度", "完成目标下钻", "弹窗显式保存", "稳定版本", "下钻刷新后继续编辑", "手填项目总人数", "IT区域与工程筛选独立", "IT只读历史", "个人状态映射", "年度目标状态单独修改", "进度任务状态单独修改", "目标与详情按派生状态排序后编辑", "任务完成后恢复滞后", "刷新重进和下钻统计", "完成日期优先于进行中任务", "无派生状态回写"], "business_writes_to_synthetic_handler": 9, "state_writes": 26, "unexpected_requests": [], "page_errors": []}
```

模拟接口校验 rowKey 与 version，记录实际提交 patch。新增场景断言恰好 7 次显式保存，与原用例合计 9 次。`state_writes` 是模拟用户界面状态保存，不是业务行写入。开发服务已停止。

新增用例调试期间曾因带图标的指标名称、下拉框遮挡和弹窗关闭后通用 `.last` 定位指向详情弹窗而失败。修正测试定位，改用精确弹窗名称与键盘选项操作后，完整脚本通过。未通过修改业务行为规避断言。详情表格既有 `rowKey(index)` 的 Ant Design 废弃提示仍存在；`page_errors` 表示页面执行异常，不表示控制台所有警告均为空。

### OpenSpec 与改动范围

工作目录：`D:/projects/project-PM`。

```powershell
openspec validate fix-goal-achievement-status --strict
git diff --check
```

实际输出：

```text
Change 'fix-goal-achievement-status' is valid
```

两条命令退出码均为 0；`git diff --check` 无输出。实现改动限于年度目标统一分类及其前端消费方、对应测试、README 和本次 OpenSpec 文档；另保留本次截图证据目录。

## 截图证据

本机证据目录：`D:/projects/project-PM/output/goal-achievement-status/`。其中 `before` 为改动前基线，`after` 为最终通过的浏览器结果。两侧 `result.json` 分别记录基线与最终结果；旧调试用的 `failure.png` 不作为基线通过证据。

| 对照 | 路径 | 观察 |
|---|---|---|
| 改动前 | `before/progress-1440.png` | 同项目存在未完成进行中任务，但未完成目标仍被计为滞后：滞后 2、滞后率 100%，对应甘特为红色 |
| 改动后 | `after/progress-1440.png` | 滞后 1、滞后率 50%，未完成目标甘特变蓝，滞后清单只保留已滞后完成行；完成数量仍为 1、完成率仍为 50% |
| 目标自身进行中 | `after/goal-own-running.png` | 仅目标状态改为进行中即可退出滞后集合 |
| 任务进行中并刷新 | `after/task-running-refreshed.png` | 目标底单仍是滞后，业务展示按同项目未完成进行中任务显示进行中 |
| 完成优先 | `after/completed-with-running-task.png` | 实际完成日已填后按滞后完成展示，不被进行中任务覆盖 |
| 多宽度回归 | 两目录的 `progress/cost/issues/risk/staff/engineering-{1440,1280,768}.png` | 保存同类页面截图；不作像素完全相同的声明，悬停/动画也可能带来像素差异 |

## 未运行与限制

未做生产数据抽查、部署后验收、Linux 生产构建或全部后端回归；本次没有后端代码变更。月报状态验证通过模型与导出内容测试，未启动桌面 Word 做排版验收。无需迁移或回填历史状态。
