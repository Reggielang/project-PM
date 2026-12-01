# 验证记录：年度目标达成情况

日期：2026-11-20。变更：`fix-goal-achievement-status`。

> 以下首轮记录保留历史结果，其中进行中排除滞后、取消未处理等口径已被本轮确认的第 4、5、6 项替代。第 4、5、6 项见对应补充记录；财务月判断已由文末“补充实施：逾期按当前日期”替代，当前日期口径以该节为准。截图仅保留在本机 output，已按用户要求退出 Git 跟踪。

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


## 补充实施：第 4、5、6 项

日期：2026-11-20。本节为当前实现的验收结论，覆盖前文首轮状态互斥规则。用户已确认实施双维度状态、完成日期必填、取消退出统计，并另要求 output 不进入 Git。

### 当前结果

| 确认项 | 实现与验证 |
|---|---|
| 4：执行与逾期 | 目标自身或同项目未完成任务为进行中时保留执行含义；已到期则显示“进行中 · 已逾期”，进入总览滞后、进度滞后清单、下钻逾期数及红色甘特；月报预览/Word/CSV一致 |
| 5：完成日期 | 年度目标已完成/滞后完成必须有有效实际完成日期；弹窗、网格、导入预检和后台新增/编辑/整表导入校验。编辑在既有行锁与版本检查后验证合并行；整批违规回滚。真实浏览器断言缺日期不发请求，单测验证直接接口返回422 |
| 6：取消 | 取消优先显示，保留原记录与实际完成日期。后台计划数、前端完成/按期数、项目/个人/科室完成率、月报工作集合排除取消。项目目标全部取消时不计绩效得分与满分；恢复后重新计入 |
| 保留口径 | 看板仍按财务截止月月末，月报按报告月月末，月末当天算到期；任务仍按整个项目关联。未采用人工滞后强制优先，也未改为今天 |
| 保存与身份 | M4进入详情、状态排序后编辑、刷新重进均验证原主键与版本；无派生状态自动回写 |
| output | 已从 Git 跟踪移除47个文件，根 .gitignore 增加 /output/。本机文件保留，截图和临时产物不再进入提交 |

### 实际命令与真实结果

工作目录 `D:/projects/project-PM/05-驾驶舱/frontend`：

```powershell
npm run test -- business.test.ts projectViews.test.ts ai.test.ts BusinessTable.test.tsx monthlyReport.test.ts fields.test.ts staff.test.ts RowEditor.test.tsx DatasetGrid.test.tsx BoardProvider.test.tsx imports.test.ts --maxWorkers=1
```

退出码0，最终相关回归输出：

```text
 Test Files  14 passed (14)
      Tests  104 passed (104)
   Start at  18:20:19
   Duration  133.87s (transform 1.08s, setup 7.08s, import 28.42s, tests 65.27s, environment 27.24s)
```

该命令包括原有保存失败、版本冲突、快照刷新测试，以及新增弹窗/网格清空完成日期禁止保存、取消统计、恢复状态、报告和导入预检用例。前一轮定向检查为9文件68测试通过，本轮最终结果以上方104项为准。未运行全部前端套件。

```powershell
npm run typecheck
```

退出码0：

```text
> pm-board-frontend@0.1.0 typecheck
> tsc --noEmit
```

```powershell
npm run build
```

退出码0，真实输出摘要：

```text
> pm-board-frontend@0.1.0 build
> tsc --noEmit && vite build
vite v7.3.7 building client environment for production...
✓ 1608 modules transformed.
dist/.vite/manifest.json            0.19 kB │ gzip:   0.14 kB
dist/index.html                     0.44 kB │ gzip:   0.32 kB
dist/assets/index-BsCzgjCj.css     43.09 kB │ gzip:   9.27 kB
dist/assets/index-MJ2j4C1r.js   1,651.97 kB │ gzip: 539.80 kB
(!) Some chunks are larger than 500 kB after minification.
✓ built in 15.20s
```

保留原有大包提示。本次是Windows本机编译检查，不作为Linux生产构建产物发布。

工作目录 `D:/projects/project-PM/05-驾驶舱/board`：

```powershell
python -X utf8 -m pytest tests/test_goal_lifecycle.py tests/test_state_routes.py tests/test_visibility.py tests/test_project_team_edits.py -q -p no:cacheprovider
```

退出码0：

```text
........................................................................ [ 43%]
........................................................................ [ 86%]
.......................                                                  [100%]
167 passed in 4.44s
```

后台使用测试替身，不连接生产库。验证有效/缺失/无效完成日期、已有日期的部分更新、清空日期与重开目标、原版本冲突优先、非法批次全回滚（记录/版本/历史不部分写入）、取消计划数及恢复、HTTP新增/导入/编辑错误返回。并未运行真实MySQL集成测试。

前端开发服务使用 `npm run dev -- --port 5196 --strictPort`，随后运行：

```powershell
python -X utf8 tests/ant_business_browser_check.py
```

退出码0：

```text
Ant Design business browser checks: PASS
{"checks": ["核心六页与工程页三种宽度", "完成目标下钻", "弹窗显式保存", "稳定版本", "下钻刷新后继续编辑", "手填项目总人数", "IT区域与工程筛选独立", "IT只读历史", "个人状态映射", "年度目标状态单独修改", "进度任务状态单独修改", "目标与详情按派生状态排序后编辑", "任务完成后恢复滞后", "刷新重进和下钻统计", "完成日期优先于进行中任务", "无派生状态回写", "进行中与逾期并列", "完成缺日期不保存", "M4详情取消及统计退出", "取消恢复与全取消边界"], "business_writes_to_synthetic_handler": 12, "state_writes": 32, "unexpected_requests": [], "page_errors": []}
```

12次模拟业务写入均来自明确的保存操作：原有通用验收2次，本轮年度目标场景10次；缺日期的两次保存尝试均未发送业务请求。32次模拟界面状态保存不属于业务行写入。全部接口由合成响应接管，无生产访问。

本轮首次浏览器运行因同一行同时存在“达成情况”和“原因”两个标签，新增用例的通用标签定位报严格匹配错误；改为精确匹配状态文本后完整通过。截图复核发现M4及详情弹窗处于动画中，改用 `animations="disabled"` 后再次完整运行通过，并人工查看稳定截图；未修改应用动画或布局。

仓库根目录：

```powershell
openspec validate fix-goal-achievement-status --strict
git diff --check
git ls-files output
git check-ignore output/goal-achievement-status/after/result.json
```

严格校验输出 `Change 'fix-goal-achievement-status' is valid`；diff检查及已跟踪output文件列表均无输出；忽略检查返回 `output/goal-achievement-status/after/result.json`。以上退出码均为0。规划修订初次严格校验发现月报MODIFIED需求漏带两个既有场景名称，已恢复相应场景并通过复验。

执行 `git rm -r --cached --ignore-unmatch -- output`，移除47个已跟踪文件；本机文件未删除，未改写Git历史。

### 本机截图

目录 `D:/projects/project-PM/output/goal-achievement-status/revision-456/` 已被Git忽略。

| 证据 | 观察 |
|---|---|
| before/progress-1440.png | 复用上轮已验证的同合成目标数据、同视口基线：进行中任务使滞后清单只剩1项 |
| after/progress-1440.png | 本轮同目标数据：清单2项，一条滞后完成，一条进行中·已逾期；完成数量仍1、完成率仍50%；进行中逾期甘特为红色 |
| after/m4-running-overdue.png | 总览M4下钻显示进行中·已逾期；未完成1，进行中1，已逾期1，取消0 |
| after/m4-cancelled-detail.png | 从M4进入详情，取消目标灰色显示已取消，实际完成日期仍保留 |
| after/all-goals-cancelled.png | P1两条目标全部取消，滞后清单0、计划/完成均0，甘特灰色；绩效满分只保留未受影响的其他项目 |
| after/result.json | 最终浏览器输出，12次显式模拟业务写入、无意外接口和页面异常 |

核心业务页与工程页三种宽度的无整体横向溢出检查通过；截图保留1440/1280/768版本。只确认本次状态、统计、颜色、必要提示和图例差异，不声称所有截图逐像素一致。

### 交付边界

未提交、未部署、未归档，未修改生产业务数据；未改变数据库结构、权限或接口形状。无数据迁移或历史日期回填。年度目标原始记录和底单导出保留取消状态；没有新增年度目标导入界面，只补齐已有解析函数和后台接口的校验。未做线上核验、真实MySQL集成测试、Linux生产构建或桌面Word排版验收。


## 补充实施：逾期按当前日期

日期：2026-11-23。用户确认年度目标逾期与财务截止月无关，要求改为当前日期并核对与滞后的关系。

### 本轮结果

| 项目 | 当前行为 |
|---|---|
| 日期基准 | 北京时间今天；计划日早于今天才逾期，今天和未来不逾期 |
| 进行中依据 | 目标自身为进行中，或同项目任一没有完成日期的进度计划任务为进行中；继续跨里程碑关联 |
| 两种标签 | 未完成且逾期时，有进行中依据显示“进行中 · 已逾期”，无依据显示“滞后”；互斥，不重复累计 |
| 滞后集合 | 总览含两种未完成逾期；进度另外含滞后完成。完成、取消仍按原优先级处理 |
| 滞后天数 | 未完成为今天减计划日；已完成为实际完成日减计划日；最晚计划为空时回退最早计划 |
| 覆盖 | 表格、M4下钻、项目详情、总览计数、进度集合/甘特/天数、本地分析及新生成的AI输入 |
| 财务与历史报告 | 财务来源及成本口径不变；月报仍按所选报告月末，包含月末当天 |

复用现有北京时间日期函数，不添加配置、轮询、数据库字段或业务写入。跨日后在下一次页面渲染/刷新时重新判断。已有AI缓存结论保留其生成时间，需按原入口重新分析才生成新结论。

### 实际验证命令与输出

工作目录 `D:/projects/project-PM/05-驾驶舱/frontend`：

```powershell
npm run test -- business.test.ts projectViews.test.ts ai.test.ts monthlyReport.test.ts BusinessTable.test.tsx RowEditor.test.tsx --maxWorkers=1
```

退出码 0：

```text
Test Files  8 passed (8)
     Tests  69 passed (69)
  Start at  09:45:43
  Duration  59.21s (transform 586ms, setup 2.41s, import 15.11s, tests 29.47s, environment 10.21s)
```

涵盖财务月过旧/超前不影响逾期、今天/明天、北京时间零点、跨月/跨年、任务提供执行中依据、互斥标签与集合只计一次、完成/取消优先、完成后天数固定、最早计划回退，以及月报月份独立。测试时钟固定，避免以后日期变化造成偶发失败。

首次测试运行实际结果为 `1 failed | 55 passed (56)`，失败来自新增月报测试将“当月未完成目标”误当成原CSV导出的明细分组。已改用原导出实际包含的“次月计划”验证历史月报不会随今天变为逾期；月末包含边界另在分类用例中验证。未修改既有月报分组范围。

```powershell
npm run typecheck
```

退出码 0：

```text
> pm-board-frontend@0.1.0 typecheck
> tsc --noEmit
```

```powershell
npm run build
```

退出码 0，关键输出：

```text
✓ 1608 modules transformed.
dist/.vite/manifest.json            0.19 kB │ gzip:   0.14 kB
dist/index.html                     0.44 kB │ gzip:   0.32 kB
dist/assets/index-BsCzgjCj.css     43.09 kB │ gzip:   9.27 kB
dist/assets/index-DGxPaJ9v.js   1,651.69 kB │ gzip: 539.81 kB
(!) Some chunks are larger than 500 kB after minification.
✓ built in 11.07s
```

保留原有大包提示；Windows本机构建只作验证，不作为Linux生产发布产物。

启动本地服务：`npm run dev -- --host 127.0.0.1 --port 5196`。工作目录 `D:/projects/project-PM/05-驾驶舱/board`：

```powershell
python -X utf8 tests/ant_business_browser_check.py
```

退出码 0：

```text
Ant Design business browser checks: PASS
{"checks": ["核心六页与工程页三种宽度", "完成目标下钻", "弹窗显式保存", "稳定版本", "下钻刷新后继续编辑", "手填项目总人数", "IT区域与工程筛选独立", "IT只读历史", "个人状态映射", "年度目标状态单独修改", "进度任务状态单独修改", "目标与详情按派生状态排序后编辑", "任务完成后恢复滞后", "刷新重进和下钻统计", "完成日期优先于进行中任务", "无派生状态回写", "进行中与逾期并列", "完成缺日期不保存", "M4详情取消及统计退出", "取消恢复与全取消边界", "财务月前后独立于逾期", "M4详情与进度逾期23天一致", "北京时间今天及次日边界", "日期变化不写业务数据"], "business_writes_to_synthetic_handler": 12, "state_writes": 36, "unexpected_requests": [], "page_errors": []}
```

浏览器设为洛杉矶时区，测试时间固定为 `2026-11-23T04:00:00Z`，用北京时间判断。12次模拟业务写入均为已有显式保存场景；新增切换日期和财务月场景没有业务写入。接口全部由合成响应接管，无生产请求。

首次截图复核发现M4弹窗仍处于出现动画（opacity 0、scale 0.2），截图只见遮罩。测试增加等待弹窗opacity为1且transform为none，进度截图统一滚动到顶部；未修改产品动画/布局。随后单独调用最终 `current_date_checks(page, current, writes)` 复验新增日期场景，输出：

```text
Current-date browser checks: PASS; business writes: 0
```

### 同数据浏览器证据

目录 `D:/projects/project-PM/output/goal-achievement-status/current-date/` 被Git忽略。合成数据均为P1两个目标：申报计划9月30日、完成11月1日；M4质量研究计划10月31日、未完成，同项目任务进行中。视口1440×1000、北京时间11月23日。

| 文件 | 观察 |
|---|---|
| before/progress.png | 修改前财务9月：只有1条滞后完成，M4目标蓝色进行中，没有进入滞后清单 |
| after/current-date-progress-2026-09.png | 同数据改后：清单2条，M4为进行中·已逾期、23天，甘特红色；完成数和完成率不变 |
| after/current-date-progress-2026-12.png | 财务改12月：同样2条，M4仍逾期23天 |
| after/current-date-m4-2026-09.png | 总览M4：未完成1、进行中1、已逾期1；组合标签只出现一次 |
| after/current-date-m4-2026-12.png | 财务改12月：M4计数与标签不变 |
| after/result.json | 本轮完整业务浏览器回归结果 |

另外将计划日改为北京时间今天时，清单只剩滞后完成1条；北京时间进入次日并刷新，重新变为2条且甘特转红。所有改日期动作仅改变测试夹具，不调用业务保存接口。

### 交付边界

仅本地实现与合成验证，未提交、未部署、未归档、未写真实业务数据。本轮未修改后端业务代码，因此没有重跑pytest或真实MySQL集成测试；未执行Linux生产构建、线上版本核验。output继续不进入Git。


仓库根目录最终检查：

```powershell
openspec validate fix-goal-achievement-status --strict
git diff --check
git ls-files output
git check-ignore output/goal-achievement-status/current-date/after/result.json
openspec instructions apply --change fix-goal-achievement-status --json
```

实际结果：严格校验输出 `Change 'fix-goal-achievement-status' is valid`；diff检查与已跟踪output列表均无输出；忽略检查输出 `output/goal-achievement-status/current-date/after/result.json`；apply返回 `total: 9, complete: 9, remaining: 0, state: all_done`。本次启动的开发服务验收后已停止。
