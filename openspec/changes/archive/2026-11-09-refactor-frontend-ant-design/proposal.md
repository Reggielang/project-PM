# Proposal

## Why

当前前端由 2,604 行 `board.html` 和 14 个运行时外挂脚本组成，页面通过覆盖全局函数、重绘 HTML 和拦截 localStorage 对接服务端，新增页面和维护交互时需要同时理解多层补丁。用户已确认全量改为 React + Ant Design，覆盖全部业务页面和权限管理页，并明确不再需要旧看板；只替换实现框架和UI组件，原界面、展示方式和操作保持原样，同时保持业务口径、数据权限和现有写入契约。

## What Changes

- 新建 React + TypeScript + Vite 前端工程，使用 Ant Design 6 统一导航、筛选、表格、表单、原有详情弹窗、确认框、反馈和中文主题。
- 覆盖现有 11 个业务页面授权键，以及 IT 项目分组的两个子页面、人效比双表、关键指标专项、月报、批示、AI 助手、权限管理、登录与权限自检等附属入口。
- 迁移底单网格的逐格暂存、整批事务保存、稳定行键、版本冲突、字段锁定、多人选择及导入导出；保留所有已有业务能力，不重做后台业务模型。
- 业务操作改为显式调用现有 HTTP 接口；增加只读 `GET /api/ui-context`，复用现有已授权页面装配结果，提供数据、行身份、版本、内容指纹、字段规则和个人状态的完整快照。现有 `/api/datasets` 与写接口保持原格式。
- 分阶段开发和验收，完成后整体替换 `/`、`/admin/permissions` 等页面；删除旧 `board.html`、桥接脚本及旧管理页，不保留兼容层或新旧双入口。
- **BREAKING（前端内部集成）**：正式切换后，不再以未修改 V6 副本、`window.__PMB__`、全局函数覆写和 localStorage 拦截作为前端扩展契约。外部业务 API、数据库结构、授权规则及历史记录保持兼容。

## Capabilities

### New Capabilities

- `board/ant-design-frontend`：统一 React 应用的导航、页面覆盖、主题、显式持久化、草稿保护、完整功能验收及切换回退。

### Modified Capabilities

- `board/bridge`：退役旧桥接能力，删除其八项历史要求；仍需要的权限、编辑保护和操作限制由新前端规范承接。
- `board/payload`：数据三件套支持完整 JSON 启动快照；增加同一授权上下文内的编辑元数据与状态装配契约，避免新前端丢失行版本或自行猜测可写列。

## Impact

| 范围 | 影响 |
|---|---|
| 新前端 | 拟新增 `05-驾驶舱/frontend/`，按业务组织页面与组件；以锁文件固定依赖 |
| 页面装配 | 涉及 `board/api/routes_board.py`、`routes_permissions.py`、`pages.py`、`data/board_html.py`；修改限于页面交付、只读快照和静态产物服务 |
| 旧实现 | 删除 `board.html`、11 个 `bridge-*` 装配脚本、`km.js`、`km-extra.js`、`bridge-permissions.js`、`permissions.html` 及失去用途的旧装配代码；不另留运行入口 |
| 部署 | Docker 增加前端构建阶段，最终仍由同一 FastAPI 容器同源服务；生产不新增 Node 服务和外部 UI CDN |
| 验证 | 保留服务端业务测试，迁移旧桥接行为断言到新前端测试；在隔离 MySQL 和真实浏览器对照权限、保存、冲突、导入导出与关键指标 |
| 边界 | 本轮只生成提案；不修改业务代码、表结构、迁移脚本、主 spec 或线上环境；不执行提交、推送或部署 |
