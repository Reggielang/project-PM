# Proposal

## Why

“各室项目综合工作量人效比”的合计行目前仍显示人工承接说明，并向管理员提供“编辑承接情况”按钮。该行只是统计汇总，不需要维护承接说明；现有主规范还明确允许管理员编辑，需同步调整行为约定。

## What Changes

- 合计行（含全范围合计、当前范围合计及负责人筛选后的合计）的“目前可承接新项目情况”单元格显示为空白，不显示占位符或历史说明。
- 合计行的“操作”单元格不显示“编辑承接情况”按钮；服务端拒绝对 `staff_efficiency_depts` 中 `__all__` 行的承接说明写入，包括管理员直接调用接口。
- 一室至四室的承接说明、编辑权限和操作不变；合计行其他统计与定位交互不变。已有底稿或数据库中的合计承接文字保留，不做数据删除或迁移。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `board/staff-efficiency-ratio`：合计行承接说明留空且不可编辑，科室行仍按原权限维护。

## Impact

- 前端：`05-驾驶舱/frontend/src/features/staff/StaffPage.tsx` 的总表单元格与操作列。
- 服务端：`05-驾驶舱/board/data/staff_efficiency.py` 的合计投影，以及 `05-驾驶舱/board/api/routes_state.py` 的行级写入校验。
- 验证：现有人效比服务端用例和人员效率页面浏览器检查需更新对应断言；不变更表结构、接口字段或其他页面。
