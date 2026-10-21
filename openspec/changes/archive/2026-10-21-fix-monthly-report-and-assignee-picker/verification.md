# 月报月份与人员选择器实施验证

## 结论

变更 `fix-monthly-report-and-assignee-picker` 已完成 16/16 项实施任务。本地代码已修改并验证，未提交、未部署、未归档。

| 修复 | 实际结果 |
| --- | --- |
| 月报月份 | 默认北京时间当前自然月；可在报告内选择跨年的历史年月；重新打开恢复当月 |
| 预览与导出 | Word、CSV、文件名、归档内容和导出日志使用同一选定月份 |
| 财务口径 | 报告切换不修改 `S.asOf`、财务金额或汇总；三个输出标明实际财务截止月 |
| 到期判断 | 报告使用所选月末，包含月末当天；已完成记录规则保持原语义 |
| 责任人、责任部门 | 排除复选框的文本框宽度规则；面板在视口内向上/下展开，支持长名单滚动 |
| 多人值 | 连续勾选不丢已选人，网格和名单滚动位置保留；保存携带正确行主键与版本，放弃恢复原值 |

## 命令与真实输出

以下命令均从仓库根运行。

### 桥接行为测试

```powershell
node "05-驾驶舱/board/tests/bridge.test.js"
```

```text
353 passed, 0 failed
exit_code=0
```

实施前新增用例的实际结果为 `345 passed, 6 failed`，失败项包括仍显示八月、历史月份切换缺失和到期判断错误；修复后全部通过。新增用例复用实际报告分组函数和下载权限包装，并验证受限可见集、导出拒绝、归档内容、金额不变、跨月及多选保存/放弃。

### 整页浏览器回归

```powershell
python -X utf8 "05-驾驶舱/board/tests/monthly_report_browser_check.py"
```

```text
1280: report/export/finance PASS
{"viewport":"1280x720","checkbox":{"width":13,"min":"auto"},"checks":"month/export/finance/picker-scroll/save/discard/department/other-person-fields PASS","page_errors":[],"intercepted_row_writes":1}
1600: report/export/finance PASS
{"viewport":"1600x900","checkbox":{"width":13,"min":"auto"},"checks":"month/export/finance/picker-scroll/save/discard/department/other-person-fields PASS","page_errors":[],"intercepted_row_writes":1}
BROWSER CHECK: 2 viewports passed; all API requests intercepted
```

上面的两条 JSON 摘取了实际输出字段；完整结构化结果见 [results.json](../../../05-驾驶舱/board/_work/monthly-report-check/results.json)。

使用真实 `render_board` 页面、实际静态脚本和合成数据，全部请求由测试接管；测试未连接业务服务或数据库。每种尺寸的一笔行保存都由路由拦截后在合成数据中处理。

| 其他人员入口 | 浏览器结果 |
| --- | --- |
| 项目主数据、进度计划、关键节点、风险、科室主任的网格单选 | 可正常选值、放弃恢复 |
| 上述五类新增表单 | 人员字段仍为原生单选，可正常选值 |
| 项目、风险、纠偏详情编辑弹窗 | 责任人选项及原值正常，选值可用 |
| 纠偏措施网格 | 保持文本输入 |
| 年度目标责任人 | 保持只读 |
| 问题新增行、问题新增弹窗 | 保持现有文本输入 |
| 页头人员范围 | 实际桥接已改为服务端只读文字；验证本人范围，无可编辑人员下拉 |
| 普通筛选多选 | 复选框尺寸正常 |

### OpenSpec 与差异检查

```powershell
openspec validate fix-monthly-report-and-assignee-picker --type change --strict --no-interactive
git diff --check
git diff --quiet -- "05-驾驶舱/board/static/board.html"
```

```text
Change 'fix-monthly-report-and-assignee-picker' is valid
git diff --check: exit_code=0
board_html_diff_exit=0
```

新写入源码和规划产物已检查为 UTF-8 明文，无 DLP 密文头。Markdown 均由 Python 写入。

## 截图

| 尺寸 | 月报 | 责任人面板 |
| --- | --- | --- |
| 1280×720 | [报告](../../../05-驾驶舱/board/_work/monthly-report-check/report-1280.png) | [面板](../../../05-驾驶舱/board/_work/monthly-report-check/picker-1280.png) |
| 1600×900 | [报告](../../../05-驾驶舱/board/_work/monthly-report-check/report-1600.png) | [面板](../../../05-驾驶舱/board/_work/monthly-report-check/picker-1600.png) |

截图均为合成数据，已目视检查月报和两种尺寸的面板排版。

## 追加检查：筛选后保存问题进度失败

### 根因与修复

截图中的操作已在真实页面组装路径中复现：筛选“设备管理”得到两行，把第一行进度改为 100，实际请求为字符串，服务端返回 `prog 要填数字，收到的是 str`。

`api/routes_board.py::_bridge_payload` 原先用底单名集合去过滤 `FIELD_RULES` 的字段键，导致下发 `fieldRules={}`。前端缺少数值规则后，将进度当作文本保存。现已保留通用字段规则，并仅按底单前缀裁剪“底单.字段”规则；服务端类型、范围校验及字段写权限保持原规则。

上次浏览器夹具直接传入完整 `FIELD_RULES`，绕过了实际服务端下发。本次将夹具改为调用真实 `_bridge_payload`，仅替换数据库读取；模拟保存也使用服务端 `field_error` 校验，避免非法类型被测试路由直接接受。

### 复现与真实验证输出

以下命令在 `05-驾驶舱/board` 运行。

| 命令 | 实际输出 |
| --- | --- |
| `python -X utf8 -m pytest tests/test_api.py -k "progress_numeric_rule or typed_grid_rules or field_rules_keep" -q` | 修复前：`9 failed, 62 deselected in 2.16s`；修复后：`9 passed, 62 deselected in 1.03s` |
| `python -X utf8 tests/grid_values_browser_check.py` | 修复前：`progress='100'; JSON type=str; server validation=要填数字，收到的是 str`；修复后见下方完整摘要 |
| `python -X utf8 -m pytest tests/test_api.py tests/test_state_routes.py tests/test_page_access.py -q` | `209 passed in 16.51s` |
| `node tests/bridge.test.js` | `353 passed, 0 failed` |
| `python -X utf8 tests/monthly_report_browser_check.py` | `BROWSER CHECK: 2 viewports passed; all API requests intercepted` |

```text
progress=100; JSON type=int; server validation=PASS
FILTERED PROGRESS SAVE: PASS; 2 rows; prog=100 (number); version=1
```

筛选得到的两行来自原表第 6、25 条，断言保存第一行时仍提交原行主键 `issues-5` 及原行版本 1，验证筛选不会把值写到数组第 1 条。新接口回归覆盖通用数值、整数、日期、月份、人员数组、底单专用枚举以及底单前缀范围限制。

[筛选后保存进度截图](../../../05-驾驶舱/board/_work/monthly-report-check/progress-save.png) 已目视检查。所有浏览器网络请求均由测试接管，未连接真实数据库；本次为本地修复，尚未提交或部署。

## 追加检查：责任人面板点击外部不收起

### 根因与修复

原有外部点击处理只覆盖普通筛选多选，未清除网格的 `GM_OPEN` 状态。现在点击网格多选控件外部会同步关闭状态与显示，保留已选值和待保存改动，不重绘网格，不触发保存。按钮改为读取实时展开状态，使外部收起后一次点击即可重新展开。责任部门共用同一修复。

### 自我攻击与证伪

| 可能失败的地方 | 实际验证 |
| --- | --- |
| 收起时清空选择或自动保存 | 连续选择两人后点标题，隐藏值和一项待保存改动保留，写入请求仍为零 |
| 收起状态与按钮闭包不同步，需要点击两次才能展开 | 单元测试调用收起前的原按钮回调；浏览器直接再次点击同一按钮，均一次展开 |
| 收起时重绘，导致其他输入框无法操作 | 单元测试断言不调用重绘；浏览器点击进度输入框后断言获得焦点 |
| 点击内部选项也关闭，无法连续选择 | 浏览器滚动长名单连续选择两人；单元测试点击责任部门内部后仍展开 |
| 共用责任部门仍有相同缺陷 | 两种尺寸验证责任部门外部收起及一次重新展开 |

以下命令在 `05-驾驶舱/board` 运行。

| 命令 | 真实输出 |
| --- | --- |
| `node tests/bridge.test.js` | 修复前：`353 passed, 2 failed`；修复后：`355 passed, 0 failed` |
| `python -X utf8 tests/monthly_report_browser_check.py` | 修复前：`Locator expected to be hidden; Actual value: visible`；修复后见下方输出 |

```text
1280: outside click hides panel; selection/focus/reopen PASS
1600: outside click hides panel; selection/focus/reopen PASS
BROWSER CHECK: 2 viewports passed; all API requests intercepted
```

两种尺寸的月报、导出、长名单、保存、放弃、责任部门及其他人员入口一并回归，页面错误均为空，保存请求继续检查行主键与版本。所有 API 请求由测试接管，未操作真实业务数据。

| 尺寸 | 外部点击收起截图 |
| --- | --- |
| 1280×720 | [收起后](../../../05-驾驶舱/board/_work/monthly-report-check/picker-dismissed-1280.png) |
| 1600×900 | [收起后](../../../05-驾驶舱/board/_work/monthly-report-check/picker-dismissed-1600.png) |

仓库根复核结果：

| 命令 | 真实输出 |
| --- | --- |
| `openspec validate fix-monthly-report-and-assignee-picker --type change --strict --no-interactive` | `Change 'fix-monthly-report-and-assignee-picker' is valid`，退出码 0；同时提示本机 OpenSpec 全局配置 JSON 无效、已使用默认值 |
| `git diff --check` | 无输出，退出码 0 |
| `openspec list --json` | `completedTasks: 16, totalTasks: 16, status: complete` |

本次改动未提交、未部署、未归档。
