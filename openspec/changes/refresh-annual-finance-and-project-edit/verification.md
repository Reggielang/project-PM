# 实施与验证记录

日期：2026-10-23。变更：refresh-annual-finance-and-project-edit。

## 交付状态

| 层次 | 结果 |
|---|---|
| 应用代码 | 支出基数、统一归集、财务写入锁与保护、年度覆盖/整体恢复工具、底单编辑入口已实现 |
| 数据库结构 | 未新增表、未改表；沿用meta JSON及board_files/历史表 |
| 本地验证 | 隔离MySQL、Python回归、桥接测试和真实Edge浏览器验证，结果见下文 |
| 业务库 | 已执行覆盖并清空542行旧月度数据；有效monthly=0，76项目保留；快照#117，源档#118 |
| 在线版本 | 用户已部署；本轮/readyz返回200/ready，两个桥接脚本统一换行后与本次本地版本完全一致，配套版本就绪 |
| 提交/推送/部署 | 本轮未操作提交/推送/部署；配套部署由用户完成。主规格未同步，未归档 |

## 自我攻击与证伪

| 失败假设 | 实测证据 |
|---|---|
| 清空monthly使年度支出变0或下月只剩当月 | 空monthly保留100基数；导入20得120；重导不重复；改25得125；2027年年度7、累计182 |
| MT002-3重复归属或未匹配成本丢失 | 精确完整代码先认领，别名仅认领剩余成本；真实源项目支出9370.81＋非项目1321.67＝10692.48 |
| 覆盖期间夹入9月或丢10月数据 | 双连接交错覆盖与创建/追加/编辑/整表导入、项目增删，参与同一命名锁；旧月份拒绝，10月正常累计 |
| 中途失败只完成一半 | 快照、源档、项目、meta、清空五阶段写后注入异常，所有相关表与原值一致；恢复注入异常也整批回滚 |
| 重复执行清掉后来导入的数据 | 同源哈希＋截止月先返回already_applied，后来10月行及金额原样保留 |
| 恢复覆盖后续业务 | 预检及执行核对覆盖后指纹；后续修改、损坏快照均拒绝且零写入；正常恢复原payload/删除状态/覆盖层，版本递增，旧日志历史保留 |
| 只读只在UI起效 | 真实HTTP直接构造受保护支出、9月写入请求得422；只改预算原样带回支出可保存；0基数也锁定 |
| 原始全所基数泄漏 | 共用payload构建器在过滤前留服务端计算所需引用，并从输出meta删除映射；来源标志只含可见项目，AI/普通导出沿用同一构建器 |
| 弹窗丢掉未保存网格或冲突内容 | pending和未失焦输入均阻止增编删且不写库；409/503保留输入和旧版本；真实Edge等待3.2秒仍无自动刷新 |

## 业务库只读预检（覆盖前）

在05-驾驶舱/board执行：

```powershell
python scripts/refresh_annual_finance.py
```

真实输出摘要（完整逐项目差异及117行未匹配明细见本机board/_work/annual-finance-check/business-preview.log）：

```text
来源：2026年1-9月一所各研究室研发项目预算执行汇总表.xlsx / 第二个sheet“1-9月预算执行”
SHA256：d19b06f427273c1a9279dadddcbca11ce73f7afbf6ecd5733639236324619819
截止月：2026-09；明细192行；年度预算17746.50万元；年度支出10692.48万元
命中71个项目；机动预算890.40万元；非项目归集支出1321.67万元；拟清空月度542行。
缺少源行、年度金额归零的在管项目：AM059-A、AV319、FC181、HY-1024-F、LA114
预检指纹：62589f3430a798fcf73eb36c2c4b091f60127e0f4db5e0ad04d2766338cfd6a7
只读预检，未写库、未保存档案。加--apply才执行覆盖和清空。
exit 0
```

| 金额（万元） | 项目 | 机动/非项目 | 全所 |
|---|---:|---:|---:|
| 年度预算 | 16856.10 | 890.40 | 17746.50 |
| 年度支出 | 9370.81 | 1321.67 | 10692.48 |

完整源表与当前库预检：76个项目保留、71个匹配、5个缺源年度金额归零；现有542行月度全部位于2026年1–9月范围。该次预检无业务写入，不生成文件档案。实际覆盖必须部署配套版本后重新预检，不能复用旧指纹跳过检查。

## 验证命令与真实输出

以下命令均在05-驾驶舱/board下运行，除OpenSpec/git校验在仓库根目录。

### Python及隔离MySQL

测试只连接127.0.0.1:33306的pm_finance_test，不使用根.env的业务连接。隔离容器pm-finance-test-20261023，mysql:8；测试失败及清理仅发生在该库。

```powershell
$env:PM_FINANCE_TEST_PORT='33306'
$env:PM_FINANCE_TEST_PASSWORD='pm-finance-local-test'
python -m pytest -q
```

```text
839 passed, 53 skipped in 54.21s
```

退出0。31项本批隔离MySQL用例均包含在本轮通过项中；跳过项不计作通过。

隔离库创建命令（本轮实际执行）：

```powershell
docker run -d --name pm-finance-test-20261023 --label codex.task=refresh-annual-finance-and-project-edit -e MYSQL_ROOT_PASSWORD=pm-finance-local-test -e MYSQL_DATABASE=pm_finance_test -p 127.0.0.1:33306:3306 mysql:8
```

实际容器ID：a0a06d7a05e072e43c7d7707c8245f18289697eb4d1543e80dad3ff025dd38cb。该口令仅用于本机隔离测试。全部验证后核对容器ID、codex.task标签和MYSQL_DATABASE，再执行docker rm -f清理了本轮测试容器；其他容器未操作。复跑需先按上述命令重建。

复跑过程曾误将两个共用隔离库的测试进程并发启动，清库干扰导致“缺少meta”失败；已停止重复进程，舍弃该轮结果，最终验收使用串行完整复跑。另一次覆盖层恢复断言按自增ID顺序比对而误报，已改为按dataset/row_key身份比较，并补真实历史覆盖层、原有日志/历史保留及首轮清空月份上下界用例。

### 桥接层

```powershell
node --test tests/bridge.test.js
```

```text
# 393 passed, 0 failed
# Subtest: tests\bridge.test.js
ok 1 - tests\bridge.test.js
# pass 1
# fail 0
```

该文件使用内部用例计数，393为实际桥接断言场景数，外层Node runner汇总为一个文件。

### 真实浏览器

使用真实render_board、实际下发的字段配置和static桥接脚本，Edge无头1600×900。全部网络请求接管，页面写请求用合成数据验证，不连接业务服务；接口/事务另由隔离MySQL及HTTP测试验证。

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

预期409引发的错误提示单独记录；无其他控制台错误或pageerror。截图位于本机board/_work/annual-finance-check/project-grid.png、conflict-preserves-form.png、monthly-import.png，已查看网格及冲突弹窗截图。新增代码原来的已有代码下拉阻断了实际新建，现已修为文本输入并通过浏览器新增NEW01再补预算25验证。

### OpenSpec及差异检查

```powershell
openspec validate refresh-annual-finance-and-project-edit --strict
git diff --check
```

```text
Warning: Invalid JSON in C:\Users\honglang.luo5379\AppData\Roaming\openspec\config.json, using defaults
Change 'refresh-annual-finance-and-project-edit' is valid
```

OpenSpec退出0；git diff --check退出0，无输出。全局配置警告不影响该变更校验；未修改全局配置。复核保留了本轮之前已有的IT变更归档及主规格修改。

## 业务库实际覆盖与回读

用户确认已部署后，本轮重新核验/readyz=HTTP200及status=ready；线上bridge-grid.js和bridge-ui.js统一CRLF/LF换行后与本地配套代码完全一致。最初直接比字节时仅因换行不同而哈希不等，确认代码相同后才继续写入。

重新只读预检的源SHA256、71个项目映射、5个缺源项目、542行清空范围及整体指纹均与原预检一致。没有2026年1–9月之外的待清空有效月度行。此次按原有用户授权执行，没有再次要求数据操作确认。

执行目录：05-驾驶舱/board。

```powershell
python scripts/refresh_annual_finance.py --apply
```

真实输出摘要（完整输出在board/_work/annual-finance-check/business-apply.log）：

```text
SHA256：d19b06f427273c1a9279dadddcbca11ce73f7afbf6ecd5733639236324619819
截止月：2026-09；明细192行；年度预算17746.50万元；年度支出10692.48万元
命中71个项目；机动预算890.40万元；非项目归集支出1321.67万元；拟清空月度542行。
缺少源行、年度金额归零的在管项目：AM059-A、AV319、FC181、HY-1024-F、LA114
预检指纹：62589f3430a798fcf73eb36c2c4b091f60127e0f4db5e0ad04d2766338cfd6a7
覆盖完成：applied；快照#117；来源档案#118；批次a76e9fc7b32b48d9b237c8a274168e80。
回读：项目76行，月度有效0行；截止月2026-09；总预算17746.5；总支出10692.48；机动预算890.4；非项目归集1321.67。
exit 0
```

随后读取快照及源档校验哈希，逐项目对比覆盖前全部非财务字段、期初pre和立项预算totB，并对照源表计算结果核对财务覆盖值；检查全部542个原有效月度行的软删状态、有效月度及覆盖层行数。最后实际调用engine.refresh_finance再对比整个projects/monthly/meta指纹。

```powershell
python _work/annual-finance-check/verify-business.py
```

真实输出：

```text
快照#117及来源档案#118 SHA256校验：PASS
76个项目保留；全部非财务字段及pre/totB与覆盖前一致：PASS
542行旧月度已软删；有效monthly=0、覆盖层=0；原记录保留：PASS
预算17746.50=16856.10+890.40；支出10692.48=9370.81+1321.67万元：PASS
所有项目覆盖值及5个缺源项目归零与方案一致：PASS
再次执行真实财务重算：projects=0；金额、截止月、行版本及整体指纹未变：PASS
批次：a76e9fc7b32b48d9b237c8a274168e80；快照#117；来源档案#118
exit 0
```

任务6.4已完成，全部24项实施任务完成。真实业务库未添加假10月投入，未试执行恢复。后续从2026-10开始按月导入当月投入，已确认1–9月基数会继续保留；正常恢复命令使用本批快照ID117，仍会核对覆盖后指纹，不能覆盖后续业务变化。页面业务验收由实际使用者完成，本轮不自动同步主规格或归档。
