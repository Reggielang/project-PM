# 项目负责人多选与关键指标编辑验证

日期：2026-10-23。本次为用户直接要求的两项代码调整，未对业务库写入、未提交、未推送、未部署；原年度财务覆盖及快照117保留。本记录不自动同步或归档OpenSpec规格。

## 最终行为

| 范围 | 行为 |
|---|---|
| 项目负责人 | 项目底单网格、新增和编辑弹窗支持勾选多人；保存仍为顿号分隔文本，原单人字段兼容，无表结构或数据迁移 |
| 本人可见范围 | 逐人精确匹配负责人，多位负责人均可见项目及关联底单、关键指标；不依赖team缓存碰巧包含第二人，不使用姓名子串放行 |
| 团队与人员效率 | 延续负责人＋工艺＋质量＋药理去重汇总；人员效率的负责目标按各位负责人计数；原弹窗渲染前修正本地团队计算 |
| 移除负责人 | 保存后重算团队；该人如不再属于其他团队来源则失去本项目可见范围，仍为工艺等成员者保留原有团队访问规则 |
| 关键指标 | 14个专项共用台账渲染器每行最左侧增加编辑按钮，横向滚动保留操作列；单击进入原行编辑弹窗，保存后刷新；保留原行点击详情 |
| 授权 | 沿用页面授权、项目可见范围及编辑/导出权限，未改角色策略、未增加页面权限；只读不显示写入按钮，服务端继续拒绝越权请求 |

## 核对与自我攻击

只读核对当前业务角色策略：项目负责人包含“查看本人项目、编辑/导出、导出月度报告”，且allowed_pages包含km，因此未把本次问题归因于缺少角色授权。原关键指标仅有整行click委托，无显式逐行编辑按钮；本次增加按钮并复用原openRow，按实际项目负责人身份构建bootstrap做浏览器验证，不通过修改全局角色权限来绕过。

| 失败假设 | 如何证伪及结果 |
|---|---|
| 只改多选外观，第二负责人仍被过滤 | owner=张三、李四且team为空时，两人各自可见项目、关联目标、月度和关键指标；HTTP项目影响面与台账读取/更新通过 |
| 姓名子串也被放行 | 张、李、无关人员及身份缺失均不能看对应项目；关键指标读/改直接请求返回404且无写入 |
| 移除后仍保留旧team带来的权限 | 调用真实engine.apply_row_edits配合隔离FakeConn，核对保存后的team/teamN、行版本、关联目标可见范围；移除纯负责人后不可见，其他工艺成员仍可见 |
| 新增只存一个人或重复姓名变多个团队成员 | 新增规范化多人及去重，空选择拒绝；浏览器勾选两人新建、刷新后保留两人 |
| 弹窗关闭也写入或原项目总览入口算错团队 | 取消不变；网格明确保存才发请求；原项目弹窗保存后团队按各位负责人及其他人员来源去重 |
| 多负责人使人效目标丢失 | 浏览器人员效率表断言张三、李四均有2项负责年度目标 |
| 新按钮仅对Admin可用 | 使用实际build_bootstrap生成的李四/项目负责人/本人范围身份，14个专项各自单击编辑进入表单，参比制剂更新批号后保存回读成功 |
| 一次按钮触发两次保存或只读也能写 | 浏览器断言一次PATCH；只读身份无新增、编辑、保存按钮。HTTP已有及新增回归继续验证写权限和项目边界 |

## 命令与真实输出

命令在05-驾驶舱/board下运行。

### 全量服务端回归

```powershell
python -m pytest -q
```

```text
830 passed, 84 skipped in 17.99s
```

退出0。84项因未配置独立数据库等环境条件跳过，不计为通过；本次未重建此前已清理的财务隔离库，其31项属于本轮跳过项。本次新增用例均执行通过，未在业务库运行破坏性测试。

聚焦结果：负责人、项目、团队、可见范围相关90 passed in 1.39s；关键指标接口43 passed in 1.93s，含两位负责人对普通及拆分项目的读取、更新，以及无关人员拒绝。

### 桥接回归

```powershell
node --test tests/bridge.test.js
```

```text
# 395 passed, 0 failed
# Subtest: tests\bridge.test.js
ok 1 - tests\bridge.test.js
# pass 1
# fail 0
```

实际内部场景395个，Node外层按一个文件汇总。

### 真实Edge浏览器

```powershell
python tests/project_owners_browser_check.py
```

真实输出：

```text
grid owner multi-select / explicit save / team dedup: PASS
each co-owner retains personal goal counts: PASS
edit form cancel / create multi-owner / reload persisted selections: PASS
native editor team / second owner own-scope visibility without team cache: PASS
project owner: all 14 ledger edit buttons / one-click open / save and refresh: PASS
read-only hides write controls / no unexpected page errors: PASS
```

退出0。实际render_board、真实字段与模块元数据、真实桥接脚本，所有网络请求均被合成数据接管。服务端授权另由真实FastAPI路由＋测试会话验证。截图在board/_work/project-owners-check/，已查看负责人多选与项目负责人关键指标按钮截图。

先测后改：服务端复现两位负责人项目影响面均404，原桥接393 passed/2 failed（负责人仍是单选），浏览器复现没有km-edit按钮。实现后补充权限、移除、多选保存与14专项按钮验证。浏览器脚本修正了保存按钮动态文案、合法项目代码、专项模板请求夹具及新增后等待真实导航的时序，没有用固定睡眠作为通过条件。

### 年度财务页面回归

```powershell
python tests/annual_finance_browser_check.py
```

```text
budget save / zero baseline lock / row version / current grid: PASS
cancel zero writes / HTTP409 retains form and no reload: PASS
focused draft blocks add/edit/delete / delete impact confirmation: PASS
create project then edit budget: PASS
monthly cutoff/import hint / cost budget / finance month / unexpected browser errors=0: PASS
```

原财务基数和待保存保护未退化；该脚本新增项目时已适配新的负责人多选。

### 差异检查

```powershell
git diff --check
```

退出0，无输出。bridge-grid.js、bridge-ui.js、km.js均通过node --check（退出0，无输出）。保留本轮之前已有的年度财务OpenSpec实施/业务覆盖记录修改，未回退其他工作区内容。

## 部署

本轮仅完成本地应用代码及验证。重新部署应用后生效，无新增SQL、无表结构迁移、无一次性业务数据脚本。未将本地浏览器结果当作线上业务验收。
