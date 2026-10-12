# 关键指标专项对齐验证（2026-10-10）

## 隔离环境与项目

- 数据库：本机 Docker `mysql:8`，容器 `pm-km-test-20261009`，`127.0.0.1:33319/pm_km_test`，环境标记 `PM_KM_TEST_DB=1`。
- 测试数据：基线项目 `TEST-KM-001`；浏览器项目 `BROWSERCC743D84`；集成测试每例使用独立随机项目代码。没有连接默认内网 `project` 数据库。
- 原始 `board.html` 未修改；原管理系统目录未修改。稳定性条件填报不设审批流程。

## 数据写入、删除、并发、权限的自我攻击

| 试图证伪的行为 | 操作与实际结果 |
|---|---|
| 清单生成一半失败会丢旧数据 | 对处方项目先写自定义行、PDF 附件和行历史，故意让第 5 条模板行超长，插入报错；再故意使批次快照字段超长，写批次报错。两次均回滚，旧行仍是唯一有效行，历史数不变，附件 SHA256 不变。 |
| 生成或恢复改变非目标范围 | 对四类清单分别先写自定义行、附件、历史，再生成 10/12/41/15 项并恢复；恢复后旧行逐字段等于快照，附件哈希不变，历史新增删除/恢复两次记录。中国清单生成与恢复时，美国自定义行不变；另用中国/美国/欧洲依次生成 12/11/11 项，较早市场的行键和内容保持不变。 |
| 旧预览覆盖后来编辑 | 同一预览重复生成返回 409；生成后修改处方行，再恢复返回冲突，已编辑行保留。 |
| 两会话写出重复模板 | 两个线程以同一预览同时提交 FDA 清单，一个成功，一个得到可处理的冲突；最终仅 15 条有效模板。首次创建范围锁遇到 MySQL 1213 死锁也转为 409。 |
| 越权猜测或伪装附件 | 不可见项目的预览、生成和附件读取返回 404；只读用户生成与删除附件返回 403；改项目代码、PDF 冒充 PNG、超过 20 MB 文件均被拒绝。记录被软删后，其附件下载返回 404；恢复记录后可再次下载。 |
| 稳定性导入部分写入 | 八列 Excel 模板预检后，混入未知条件、歧义条件或超精度数值的导入返回 422，已有检测点数值和行数不变。匹配相同条件行键＋批号＋指标＋月份时只更新原点。 |
| 趋势预警边界错误 | 上下限支持空值及 0；等于警戒线判警戒，等于货架期限度仍按警戒，超过货架期限度判超限。含量 105/111 两点分别为警戒/超限，`/api/alerts` 出现稳定性严重预警。 |

## 真实验证命令与输出

在 `05-驾驶舱/board` 下执行，集成测试在运行 Python 前设置本机测试库环境变量（`PM_MYSQL_HOST=127.0.0.1`、`PM_MYSQL_PORT=33319`、`PM_MYSQL_DB=pm_km_test`、`PM_KM_TEST_DB=1`）：

```text
python -m pytest tests/test_km_routes.py tests/test_km_schema.py tests/test_km_alerts.py tests/test_km_templates.py -q
71 passed in 1.92s

@'
import os,pytest
os.environ.update(PM_MYSQL_HOST='127.0.0.1',PM_MYSQL_PORT='33319',PM_MYSQL_USER='root',PM_MYSQL_PASS='',PM_MYSQL_DB='pm_km_test',PM_KM_TEST_DB='1',BOARD_SESSION_SECRET='test-secret',BOARD_SESSION_SECURE='false')
raise SystemExit(pytest.main(['tests/test_km_specialty_db.py','-q','--disable-warnings']))
'@ | python -
13 passed in 27.71s

node tests/bridge.test.js
338 passed, 0 failed

node --check static/km.js
exit 0（无输出）

node --check static/km-extra.js
exit 0（无输出）
```

隔离库浏览器检查通过 Edge/Playwright 执行 `python -c "import os,runpy; os.environ.update(PM_MYSQL_HOST='127.0.0.1',PM_MYSQL_PORT='33319',PM_MYSQL_USER='root',PM_MYSQL_PASS='',PM_MYSQL_DB='pm_km_test',PM_KM_TEST_DB='1',BOARD_SESSION_SECRET='test-secret',BOARD_SESSION_SECURE='false',BOARD_LOG_LEVEL='ERROR'); runpy.run_path('tests/km_browser_check.py',run_name='__main__')"`，输出：

```text
project BROWSERCC743D84
PASS 首屏未装载专项台账
PASS 14 个专项空台账均显示公共附件
PASS 空专项 PDF 下载与图片预览、删除
PASS 既有非临床备注保存、表格显示与打开读回
PASS 处方档案、反应步骤及章节附件刷新读回；10 项生成和恢复
PASS 稳定性条件、限度、检测点、图表、异常原因保存
PASS dos 标准清单 12 项
PASS dev 标准清单 41 项
PASS FDA 检查信息读回与 15 项风险清单
page_errors 0
```

首屏实际会读取 `/api/km/meta` 和 `/api/alerts`；没有请求任一专项的 `/api/km/{module}?code=...` 明细。浏览器记录了 14 个专项逐一打开，PDF 下载逐字节一致、图片预览返回 PNG 原字节、章节附件刷新后仍在、处方与 FDA 独立信息读回、稳定性 105 检测点在图表/表格和“警戒 P2”提示中一致。

在项目根目录执行：

```text
git diff -- 05-驾驶舱/board/board.html
exit 0（无输出）

git diff --check
exit 0（只有现有 Git LF→CRLF 转换提示，无空白错误）

openspec validate align-km-specialties-with-8765 --strict
Change 'align-km-specialties-with-8765' is valid
```

## 范围

清单模板为 2026-10-09 原系统代码快照；运行时由 PM 自身提供。生成操作会按用户已确认的方式替换目标范围的现有记录，并保留可恢复批次。稳定性趋势为规则判定加人工原因/处置记录，未接入 AI；用户将 AI 设为可选。

## 测试库收尾

执行 `docker stop pm-km-test-20261009`，输出 `pm-km-test-20261009`；再执行 `docker ps -a --filter name=pm-km-test-20261009 --format "{{.Names}}"`，退出码 0、无输出。容器以 `--rm` 创建，临时测试数据已随容器移除。

如需重新运行隔离集成测试，先在本机启动 Docker，并执行 `docker run --rm -d --name pm-km-test-20261009 -e MYSQL_ALLOW_EMPTY_PASSWORD=yes -e MYSQL_DATABASE=pm_km_test -p 127.0.0.1:33319:3306 mysql:8`；随后按项目测试环境初始化数据库表，再运行上面的集成命令。


## 最终界面调整（2026-10-10）

用户确认仅移除「恢复旧清单」页面入口，服务端快照与恢复接口保留。生成按钮改为「生成标准清单」，说明和确认弹窗保留替换已有记录的提示；稳定性导入按钮改为「导入检测数据（Excel）」。浏览器验证脚本已移除点击恢复入口的步骤，并检查入口不存在。

本会话实际执行：

| 命令或检查 | 实际结果 |
|---|---|
| node --check 05-驾驶舱/board/static/km-extra.js | 退出码 0；JavaScript syntax: PASS |
| Python ast.parse 检查 tests/km_browser_check.py | Python syntax: PASS |
| Node VM 加载真实 km-extra.js 并分别渲染 frm/dos/dev/fda | 四项均输出 restore=false, generate=true, batch=true |
| rg -n '原系统' 05-驾驶舱/board/static | 无匹配；UI original-system references: 0 |
| git diff --check | git diff --check: PASS |

上述完整浏览器记录反映界面收尾前的实现；最终按钮移除和文案调整未重跑完整数据库及浏览器集成检查，服务器部署未在本机执行。
