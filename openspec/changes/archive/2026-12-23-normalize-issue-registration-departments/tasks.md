# Tasks

## 1. 责任部门候选与选中值

- [x] 1.1 在 `frontend/src/domain/fields.ts` 中限定 `issues.respDept` 的两组精确名称转换，处理可见来源、当前行补充值和缓存。用 `fields.test.ts` 验证只有简称、简称与全称并存、空白、同名重复、相似名称、其他科室及责任人选项。
- [x] 1.2 在 `FieldEditor.tsx` 接入全称回显和多选提交。用组件测试验证搜索简称可找到全称、一次取消即可移除同组选择、其他部门顺序保留，新增问题请求只含去重后的全称及其他所选项。

## 2. 保护历史原文与编辑权限

- [x] 2.1 对问题底单的责任部门按原始行比较选择，沿用现有网格草稿和弹窗差异提交。扩展 `board/tests/ant_frontend_browser_check.py`，验证旧行打开、取消和恢复原集合没有部门改动，只修改进度时请求不含 `respDept`，实际改部门时带原行主键和版本。
- [x] 2.2 用相同的合成问题和不同授权快照检查只读行、无权查看的类别及快捷编辑字段。断言无越权选项和写请求，原有责任人多选、其他部门、历史详情和已保存值导出保持不变。

## 3. 问题闭环筛选与回归

- [x] 3.1 修改 `CorePage.tsx` 的注册部门候选、分项匹配和 `idept` 恢复逻辑。用前端测试覆盖注册部门只在第二位、同一行同时含两种写法、合选去重、近似名称不命中、与状态筛选取交集、恢复旧条件和清除。
- [x] 3.2 在 `board/tests/ant_business_browser_check.py` 使用模拟接口验证从新增问题到筛选的完整流程。用相同数据、角色及视口保留改动前后截图，核对两个全称各出现一次，旧简称记录可查，未触发额外业务写入。
- [x] 3.3 在前端目录运行 `npm.cmd test` 和 `npm.cmd run build`，运行上述两个本地浏览器检查脚本，记录命令、结果、截图位置和失败项。仅使用本地样本，不写生产库或发送通知。


## 本地验收

仅使用本地合成快照。浏览器检查拦截业务接口，静态文件由本机 127.0.0.1:5196 提供。未连接生产库，未发送通知，未部署。

| 执行目录 | 命令 | 结果 |
| --- | --- | --- |
| `05-驾驶舱/frontend` | `npm.cmd test -- --maxWorkers=1 --testTimeout=30000 --reporter=verbose` | `Test Files  35 passed (35)`，`Tests  188 passed (188)`，`Duration  429.30s`。 |
| `05-驾驶舱/frontend` | `npm.cmd run build` | `✓ 3235 modules transformed.`，`✓ built in 35.30s`。Vite 提示部分包超过 500 kB，构建成功。 |
| `05-驾驶舱` | `python -X utf8 -B -u ../output/issue-registration/run_local.py after board/tests/ant_frontend_browser_check.py` | `Ant Design foundation browser checks: PASS`。14 项检查，页面错误和非预期请求均为 0。 |
| `05-驾驶舱` | `python -X utf8 -B -u ../output/issue-registration/run_local.py after board/tests/ant_business_browser_check.py` | `Ant Design business browser checks: PASS`。27 项检查，页面错误和非预期请求均为 0。 |

- 初次并行测试期间补充了空部门恢复用例，出现过该断言失败和旧用例超时。固定最终代码后双线程复跑，弹窗和日志两个用例超时。单进程全量回归通过，未改动原有超时断言和业务权限。
- 新增时仅有一次模拟业务写入，所选部门按顺序提交为“国际注册部、国内注册部”。历史问题恢复选择后，I1 第 9 版只提交进度 55。实际移除注册部门时，第 10 版仅提交“质量部、化学研究一室”。原始责任人、只读展示、历史详情及草稿期间的导出均核对通过。
- 同一合成用户、6 条问题、1440 × 1000 视口，改动前后截图保存在本机 `output/issue-registration/{before,after}/{create,grid,filter}.png`。逐像素比较仅责任部门控件及其下拉区域有差异。新增与网格的 11 个选项合并为 9 个，筛选新增原先只在第二位及以后出现的国内注册部。两组全称各一项，两处名称相似的“一组”均保留。
- 脚本使用现有每页 15 行的网格与横向滚动容器。状态下拉直接点击精确匹配项，防止回车触发表单提前提交。浏览器脚本可在已有本地静态服务提供 `/static/ui/` 时直接运行。截图与临时静态服务脚本只存放在本机输出目录。
