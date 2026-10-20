# 系统日志日期与操作人搜索验证记录

## 交付结果

系统日志支持起止日期、操作人姓名包含匹配、组合查询、回车查询、重置、每页 20 条的全历史查询，以及作用于全部匹配记录的列排序。日期包含起止当天，支持单边日期；权限和范围沿用现有服务端结论。

全部实现及本地验证完成。没有提交、推送、部署、同步主规格或归档。原导出仍为已加载日志，页面明确标注最多 800 条。

## 验证环境

| 项目 | 实际环境 |
| --- | --- |
| 数据库 | 本轮新建的本机 Docker 容器，MySQL Community Server 8.0.46；127.0.0.1:33387，固定隔离库 pm_access_test，无业务库连接。 |
| 数据库测试 | 复用 PM_ACCESS_TEST_HOST/PORT/PASSWORD；搜索 SQL 测试在事务内造数并回滚；浏览器数据按本轮测试用户清理。 |
| 浏览器 | 本机 Edge，Playwright 无头模式；FastAPI 仅绑定 127.0.0.1 的临时端口；使用测试会话与测试授权，无外部 SSO 调用。 |
| 文件 | 源码及规划文档由 Python 写入；下载 CSV 按 .csv 扩展名保存后由 Python 读取，适配本机 DLP。 |

测试命令在 `05-驾驶舱/board/` 执行，OpenSpec 与 Git 命令在仓库根执行。数据库测试使用以下进程环境，口令仅用于本轮无持久卷测试容器：

```powershell
$env:PM_ACCESS_TEST_HOST='127.0.0.1'
$env:PM_ACCESS_TEST_PORT='33387'
$env:PM_ACCESS_TEST_PASSWORD='log-search-test-only'
```

## 实际命令与输出

### 日志专项及既有 API 回归

```text
python -m pytest tests/test_action_log_search.py tests/test_action_log_search_mysql.py tests/test_api.py tests/test_system_log.py -q --tb=short
107 passed in 5.09s
```

其中真实隔离 MySQL 搜索用例全部执行，未跳过。独立运行的真实 SQL 验证输出：

```text
python -m pytest tests/test_action_log_search_mysql.py -q -s --tb=short
851 rows: three historical searches and global sort in 0.081s
8 passed in 3.02s
```

### 完整服务端回归

```text
python -m pytest -q --tb=short
767 passed, 15 skipped in 41.34s
```

15 项跳过来自既有测试的专用隔离库开关，本轮未开启 PM_KM_TEST_DB、PM_PUSH_LOG_TEST_PORT、PM_ROSTER_TEST_PORT。日志相关 107 项专项验证全部实际执行通过。

### 桥接层

```text
node tests/bridge.test.js
344 passed, 0 failed
```

标准错误流仍包含既有测试的网格夹具不一致提示和故障注入提示，未将这些提示误记为失败。新加的 6 项搜索行为测试在实现前失败，实现后通过。

### 真实浏览器

```text
python -m tests.log_search_browser_check
"status": "passed"
"page_errors": []
"unexpected_console_errors": []
```

| 检查 | 实际结果 |
| --- | --- |
| 全历史查询 | 896 条测试历史加登录留痕；回车姓名与日期组合查询找到最近 800 条以外的记录。 |
| 分页与排序 | 45 条匹配记录按 20/20/5 分页；切换排序回第一页，姓名条件保留；时间升序作用于完整历史。 |
| 控件与状态 | 重置清空三项条件；空结果保留控件；反向日期明确提示；加载状态可见。 |
| 失败与迟到响应 | 浏览器仅在故障场景模拟一次 503，错误可见，随后恢复真实接口重试成功；请求期间切换页签不被迟到响应覆盖。 |
| 导出兼容 | 浏览器实际下载 CSV，内容含近期加载记录，未混入缓存之外的历史匹配记录。 |
| 响应式 | 1440、1024、768、320 像素宽度下搜索输入和重置按钮均在视口内，截图人工检查。 |
| 只读与登录留痕 | 浏览器查询前后日志总数不变；现有登录留痕函数实际写入的记录可读。 |

浏览器原始结果及截图位于本机临时目录：

- [result.json](C:/Users/honglang.luo5379/AppData/Local/Temp/pm-log-search-browser-f3tcyy2f/result.json)
- [1440 像素截图](C:/Users/honglang.luo5379/AppData/Local/Temp/pm-log-search-browser-f3tcyy2f/log-search-1440.png)
- [320 像素截图](C:/Users/honglang.luo5379/AppData/Local/Temp/pm-log-search-browser-f3tcyy2f/log-search-320.png)

### OpenSpec

```text
openspec validate add-system-log-date-operator-filters --strict
Warning: Invalid JSON in C:\Users\honglang.luo5379\AppData\Roaming\openspec\config.json, using defaults
Change 'add-system-log-date-operator-filters' is valid
```

用户级 OpenSpec 配置警告未影响本次项目校验，不修改该全局配置。

## 反例核验

| 可能失败的情况 | 已执行的证伪 |
| --- | --- |
| 绕过日志页面授权 | 直接接口验证未登录 401、非管理角色 403、管理角色但无日志页授权 403。 |
| 总数泄露其他科室日志 | API 验证请求携带 everyone/actor_names 不能扩大范围；真实 SQL 同时核对范围内总数和明细。 |
| 日期误比较或坏历史值中断查询 | 真实 MySQL 验证未补零月日、斜杠/连字符、同日边界、跨月、空值、非法日期与时间。 |
| 搜索词被当成语句或通配符 | 真实 SQL 验证引号、百分号、下划线均按姓名文字匹配。 |
| 历史展示形成新增日志 | 桥接测试对比缓存和写请求；浏览器核对查询前后日志总数。 |
| 查询结果只在当前页排序 | 真实 MySQL 与浏览器验证全历史最早记录能通过升序出现在第一页。 |

## 已知限制

日期表达式和姓名包含匹配可能扫描历史记录，未新增索引或更改表结构。分页期间有新日志追加时，重新查询会反映当前数据；没有新增跨请求快照或锁。全历史导出不在本次范围。
