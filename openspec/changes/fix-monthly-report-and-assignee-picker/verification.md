# 月报月份与人员选择器实施验证

## 结论

变更 `fix-monthly-report-and-assignee-picker` 已完成 13/13 项实施任务。本地代码已修改并验证，未提交、未部署、未归档。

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
