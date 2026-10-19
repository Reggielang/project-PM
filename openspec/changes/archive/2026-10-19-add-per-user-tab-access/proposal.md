# Proposal

## Why

现有权限只控制项目可见范围和操作，左侧九个 Tab 除“系统日志”外对有看板权限的人基本全部展示。同一角色的人员可能需要不同页面，目前既无法逐人勾选，也无法阻止通过接口读取未授权页面的专属数据。

## What Changes

- 在现有宜搭「FZ-权限配置表维护」的权限选项中增加九个“查看页面”选项，由管理员按钉钉 userId 逐人勾选；沿用同一授权来源和现有权限缓存。
- 服务端解析页面授权，与原有项目范围、编辑/导出等操作权限相交；“系统日志”仍须同时满足 Admin/PMO 的原有角色条件。
- 左侧导航只显示被授权的 Tab；已保存页面失权时落到第一个可见 Tab；零个可见 Tab 时显示无权限页。
- **BREAKING**：页面改为显式授权。没有勾选的页面不展示，也不能读取其专属数据或调用其专属接口；服务端下发数据与通用读写接口按页面授权收口。
- 上线前将现有多人共用的授权行拆为逐人行，先按旧可见结果补齐页面选项，再按实际名单调整；不新增本地人员权限表或 MySQL 权限表。

## Capabilities

### New Capabilities

- `board/tab-access`：九个 Tab 的逐人可见性、失权回退、页面入口与专属数据访问规则。

### Modified Capabilities

- `auth/permissions`：从原宜搭权限选项解析逐人页面授权，保留多行并集、精确匹配与原有权限判据。
- `board/visibility`：在现有项目范围隔离之外，按被授权页面裁剪首屏、接口与页面专属数据。

## Impact

涉及宜搭原权限表的选项和授权行、`auth/permissions.py`、`api/deps.py`、`api/routes_board.py`、页面专属及通用数据接口、`data/payload.py`、`static/bridge-*.js`、`static/km.js` 和相应 pytest/桥接层测试。看板 HTML 原版副本不改；不改 MySQL 表结构。
