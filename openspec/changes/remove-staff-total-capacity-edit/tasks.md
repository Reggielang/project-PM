# Tasks

## 1. 服务端合计行规则

- [x] 1.1 将 `staff_efficiency.summarize` 的合计行 `capacityNote` 固定为空，并补充含历史全所说明的全范围、受限范围和负责人筛选汇总断言；运行 `python -m pytest tests/test_staff_efficiency.py -q` 验证。
- [x] 1.2 在 `routes_state.save_edits` 拒绝对 `staff_efficiency_depts/__all__` 的写入，更新角色与行级权限用例，核对管理员请求返回 403 且原值、版本、留痕不变，科室行写入仍成功；运行 `python -m pytest tests/test_staff_efficiency.py tests/test_staff_efficiency_mysql.py -q` 验证。

## 2. 前端显示与验收

- [x] 2.1 在 `StaffPage` 让合计行承接单元格和操作单元格渲染为空，保留科室行按钮及操作列布局；运行 `npm run typecheck` 验证类型检查，并在页面核对合计行没有按钮或“—”。
- [x] 2.2 更新现有人员效率浏览器检查，用含历史合计说明的合成数据核对完整范围、受限范围及负责人筛选后的合计行留空且不可编辑，同时核对四室按钮、合计统计、总跟进定位与两图仍可用；运行 `python tests/ant_ui_preservation_browser_check.py --section base` 并记录实际输出与同数据页面对照结果。
