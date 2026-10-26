# IT项目视图优化验证记录

验证日期：2026-10-26（Asia/Shanghai）。本记录区分实现、本地测试与后续发布；本次未提交、推送或部署，也未操作业务库。

## 范围与测试环境

实现仅涉及三个现有JS桥接文件、对应回归脚本与README。源表序号只从网格隐藏，数据字段、记录标识、行版本、历史与标准导入导出保留。数据库结构、迁移、初始化脚本及授权策略均未修改。

本地新建隔离容器pm-it-views-test-20261026，服务仅绑定127.0.0.1:13326；IT浏览器及事务验证使用pm_it_test，角色权限回归使用pm_access_test。测试脚本可新增、更新、软删和重建本地测试夹具，不连接生产数据。测试凭据只在忽略目录board/_work/it-project-views/test-env.json，未写入本记录或版本控制。

在05-驾驶舱/board执行。忽略目录的run_checks.py负责注入隔离环境并运行下表原命令，完整输出在同目录对应.log；node只读源码并输出结果，Markdown由Python写入。

## 已执行命令与真实结果

| 命令 | 真实输出／状态 |
|---|---|
| node tests/it-overview.test.js（修改实现前） | 退出1；暂停项目不得留在正常主集合，true !== false |
| node tests/bridge.test.js（修改实现前） | 395 passed, 11 failed |
| node tests/it-overview.test.js（完成修复后） | 23 passed, 0 failed |
| node tests/bridge.test.js（完成实现后） | 406 passed, 0 failed |
| python -m pytest tests/test_it_projects.py tests/test_page_access.py tests/test_permission_management.py tests/test_dataset_concurrency.py -q | 77 passed in 60.32s (0:01:00) |
| python -m tests.it_overview_hover_browser_check | 1600/1280/768/390/320宽度、区域范围、暂停终止另列、跨年月度原文、触屏键盘、0值/100%/空表及文本转义；pageerror=0 |
| python -m tests.it_projects_browser_check | 双入口组合筛选、55条跨页xlsx及源序号/ID、隐藏草稿与行版本、失败保留、保存后重算、区域联动、状态恢复、空正常/空区域、跨年月度原文；pageerror=0，退出码0 |
| python -m pytest tests/ -q | 868 passed, 46 skipped in 167.15s (0:02:47) |
| openspec validate optimize-it-project-views --strict | Change 'optimize-it-project-views' is valid |
| git diff --check | 退出码0，无空白错误（Git提示两个测试文件未来会转换CRLF） |

定向服务端首轮曾因隔离环境缺少pm_access_test出现65 passed, 12 errors；在同一隔离容器补齐专用测试库后，上表77项全部通过。完整页面首轮已确认原23行总览、状态与菜单，以及36px行号和88px基地冻结对齐；测试脚本标准回导后的导航等待竞态修正后，整轮包含原23行流程、标准回导、日志、IT共享授权撤回/恢复、两个无权角色及新增61行夹具的验收全部通过。

## 需求与场景覆盖

两份增量共12项要求、45个场景，下表汇总全部覆盖位置；单元、指定服务端和完整页面验收均已通过。全量服务端的46个跳过项是既有可选测试：关键指标专用库开关、财务专用端口、推送台账专用端口和名册专用端口未配置；未修改或禁用测试，本次IT及权限/并发指定回归77项无跳过。

| 能力／要求 | 场景数 | 验证位置 |
|---|---:|---|
| 工程：IT工程页面和数据中心维护同一底单 | 8 | bridge.test.js原身份/版本、排序、源序号隐藏；it_projects_browser_check.py双入口、冻结列、菜单草稿、历史及保存；test_dataset_concurrency.py并发冲突 |
| 工程：基地与完成进度组合筛选 | 6 | bridge.test.js的IT筛选系列：交集、分页复位、隐藏草稿/错误/失败保留、保存后重算、55行全部匹配标准导出、其他底单和重开重置；完整页面双入口对应实测 |
| 总览：现场聚合与日期口径 | 4 | it-overview.test.js现场计算、日期有效性、三组及恢复正常；完整页面状态保存后重新读取；输入前后深比较 |
| 总览：指标卡一致分母 | 2 | it-overview.test.js缺失进度样本、R4/N2/P1/T1，完成率50.0%与平均75.0%；完整页面独立计算核对 |
| 总览：四种进度状态互斥 | 3 | it-overview.test.js零进度逾期、当天边界、三个状态同样逾期24天仅正常归滞后 |
| 总览：部门和生命周期分布 | 3 | it-overview.test.js历史阶段确定归并、部门压力排序、正常集合合计及暂停终止专属部门不进入主分布 |
| 总览：滞后原因保留证据 | 3 | it-overview.test.js无原因不补造、多类命中不重复、暂停终止原文不影响归因和分母 |
| 总览：全景与明细原值 | 3 | it-overview.test.js百分比与未填、三个独立面板、同名项目独立、原始日期与完整明细；浏览器查看中性进度条 |
| 总览：公开风险规则 | 3 | it-overview.test.js多风险去重、正常0/7/8天边界、暂停终止即使缺数据也不进入任何风险 |
| 总览：窄屏及空数据 | 3 | it-overview.test.js空集与N0/P1/T1；it_overview_hover_browser_check.py的320/390宽度、键盘展开原文、页面无整体横向溢出 |
| 总览：图表及月度提示 | 4 | it_overview_hover_browser_check.py真实环图命中、图例与各自分母、三组月度原文与文本转义；it-overview.test.js长文本、跨年、未填/无效月份 |
| 总览：全页区域切换 | 3 | it-overview.test.js精确基地/空值/其他基地、区域哨兵原文隔离、无匹配；完整页面区域控件联动与刷新重置 |

## 自我攻击与复核

| 可能反例 | 已有证据 |
|---|---|
| 隐藏行草稿丢失或按显示下标保存错项目 | 网格单元验证隐藏草稿仍携带原rowKey/version、失败内容保留、成功重算；完整页面也已核对数据库及保存请求的原rowKey/version |
| 只把暂停从全景拿掉，卡片、原因和风险仍计入 | 三个相同逾期24天的状态项目，只有正常影响所有主汇总；暂停与终止只在独立列表和全部明细 |
| 分母混入暂停终止或正常集合为空导致NaN | R4/N2/P1/T1与N0/P1/T1核算通过 |
| 跨区域原文残留 | 两区域哨兵单元用例核对所有生成HTML；完整页面区域控件、独立条件与刷新默认全部也已通过 |
| 标题引号、换行或HTML破坏DOM | 原生title完整文本与浏览器DOM断言通过，无注入元素，触屏/键盘原文可读 |
| 新增状态明细输出漏转义 | 复核补一项失败测试，证实旧新增代码可直出标签；统一转义后23项总览用例通过 |

截图位于board/_work/it-engineering/it-overview-hover.png、it-overview-monthly-mobile.png、it-views-overview-{1600,1280,768,390}.png及it-views-final.png；已视觉检查桌面与窄屏。源序号、共享it授权及IT部/Admin服务端边界沿用现有实现；全页和权限出口回归已完成。

## 发布与归档

实施及本地验证已完成，20/20任务全部完成。已同步board/it-engineering、board/it-overview主规格：新增2项、修订10项，12/12增量要求与主规格一致；openspec validate --specs --strict真实输出为Totals: 25 passed, 0 failed (25 items)。本变更严格校验通过。归档目录为openspec/changes/archive/2026-10-26-optimize-it-project-views/。本地通过不代表服务器已发布或真实业务账号验收。无需数据库迁移；后续应用发布才会让服务器页面加载新脚本。
