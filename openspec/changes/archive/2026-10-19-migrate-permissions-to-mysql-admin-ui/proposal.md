# Proposal

## Why

现有宜搭权限表按行给多人授权，难以逐人控制左侧 Tab；管理员还必须离开驾驶舱维护角色、范围和操作权限。MySQL 已保存带企业 userId 的钉钉花名册，可以供选人，但花名册按快照整表刷新，授权须独立保存。

## What Changes

- 新增仅 Admin 可进入的「权限管理」页面，在花名册中按企业 userId 找人，集中维护现有角色、三档项目范围、编辑/导出等操作权限，以及九个业务 Tab 的可见性。该管理页由 Admin 角色决定，不提供可勾选的普通页面权限位。
- 新建独立 MySQL 授权表，一人一条有效授权；花名册只用于选人和显示姓名、部门，不承载授权。保留看板匹配姓名，避免从宜搭展示名切到花名册姓名后改变“本人项目”的匹配结果。
- **BREAKING**：驾驶舱权限的唯一运行时来源从宜搭改为 MySQL；按旧权限表计算每人的最终角色和权限后迁入，核对一致再切换，切换后不回退读取宜搭。钉钉登录、通讯录花名册和提醒推送继续使用。
- 页面可见性与专属数据、接口同时由服务端限制，沿用原项目范围与操作权限的叠加判定；系统日志继续限 Admin/PMO。
- 新增授权变更审计与并发冲突处理，阻止撤销最后一名有效 Admin；更新权限自检、部署检查和运维说明。原变更 `add-per-user-tab-access` 由本变更替代，不再按其宜搭方案实施。

## Capabilities

### New Capabilities

- `auth/permission-management`：Admin 专用的逐人授权管理、花名册选人、保存、撤权与审计。
- `board/tab-access`：九个业务 Tab 的逐人可见性、失权回退和页面专属接口校验；Admin 专用管理页另行判定。

### Modified Capabilities

- `auth/permissions`：把唯一授权来源改为 MySQL 中按企业 userId 保存的一人一条有效授权。
- `auth/dingtalk-sso`：权限匹配只用经钉钉确认的企业 userId；会话继续只存身份，授权按当前 MySQL 数据判定。
- `board/visibility`：在现有项目范围隔离之外，按页面授权收口首屏与接口中的专属数据。

## Impact

涉及新增 MySQL 授权表和一次性迁移，`auth/permissions.py`、`auth/dingtalk_sso.py`、`auth/identity.py`、`db/engine.py`、权限管理 API/页面、`api/deps.py`、`api/routes_board.py`、页面专属接口、`data/payload.py` 与桥接脚本。清理宜搭权限读取依赖，科室查询改用现有钉钉 SSO 应用凭证并验证结果；原版看板 HTML 副本保持不变。同步更新 README、部署配置与相关测试。
