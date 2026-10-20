# Tasks

## 1. 权限解析与配置核对

- [ ] 1.1 在 `auth/permissions.py` 增加九个页面选项与最终页面 key 计算，保留多行并集、精确匹配及系统日志角色交集；运行 `python -m pytest tests/test_permissions.py -q`，覆盖同角色不同页、同人多行、未知文字、零页面。
- [ ] 1.2 让登录判定、`/api/bootstrap`、`/whoami` 使用同一最终页面结论；运行 `python -m pytest tests/test_session.py tests/test_api.py -q`，核对零页面拒绝、开发模式全页面及自检结果。

## 2. 服务端页面与数据收口

- [ ] 2.1 为七个原版页面及关键指标、系统日志列出实际底单/桥接数据依赖，并在 `data/payload.py` 对首屏和 `/api/datasets` 应用页面并集投影；运行 `python -m pytest tests/test_visibility.py tests/test_api.py -q`，逐个单页授权检查数据、主键、版本同序与共享底单保留。
- [ ] 2.2 对关键指标、预警、附件、模板及系统日志下发加页面校验，保留现有项目范围和编辑权限；运行 `python -m pytest tests/test_km_routes.py tests/test_api.py -q`，以失权账号直接请求读写接口均被拒绝且日志不下发。
- [ ] 2.3 对 AI 分析/聊天、数据中心导入/底单与文件入口、通用行编辑和项目写入按页面归属叠加校验；运行 `python -m pytest tests/test_ai_routes.py tests/test_state_routes.py tests/test_project_routes.py -q`，验证改请求参数和直接调接口不能越权，获准总览的原有编辑仍可用。

## 3. 前端导航与失权回退

- [ ] 3.1 在桥接层预载阶段用服务端页面白名单纠正个人状态，并守住手工改写 `S.page` 的渲染入口；运行 `node tests/bridge.test.js`，验证失权旧页首次不闪现且落到第一个可见页，并覆盖仅授权关键指标、仅授权系统日志的动态页启动。
- [ ] 3.2 统一过滤原版、关键指标和系统日志动态 Tab，并让失权关键指标不发台账/预警请求；运行 `node tests/bridge.test.js`，核对九个页面单选及组合的顺序、标题和导航可见性。
- [ ] 3.3 用浏览器分别查看仅总览、仅成本、仅关键指标、仅系统日志及零页面的首屏与网络响应，记录 `__DATA__`、`__BRIDGE__`、专属 API 的实际结果；人工验收记录须显示未授权专属数据缺席、授权页正常渲染。

## 4. 宜搭迁移与交付

- [ ] 4.1 只读导出宜搭原权限实例，生成按 userId 的角色、范围、操作权限、页面旧可见性清单及拟拆分差异；逐人核对同人多行与多人共行，保存可回退快照。
- [ ] 4.2 在原宜搭权限选项中加入九个精确文字，将需不同页面配置的多人行拆成单人行，按旧行为回填页面后依业务名单逐人调整；再次只读解析并核对每人的角色、范围、操作权限未意外变化。
- [ ] 4.3 部署后等待原权限缓存刷新，用人员矩阵复核九个 Tab、同角色不同页、零页面、系统日志交集与直接接口拒绝；运行 `python -m pytest tests/test_permissions.py tests/test_visibility.py tests/test_api.py tests/test_km_routes.py tests/test_ai_routes.py tests/test_state_routes.py tests/test_project_routes.py -q` 和 `node tests/bridge.test.js`，记录真实输出及宜搭回退办法。
