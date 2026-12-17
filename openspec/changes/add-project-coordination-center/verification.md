# 统筹中心本地验收与上线准备

## 范围

统一链接使用 /portal，原 / 和 /#/progress 保留。中心页面以 /portal#meetings 等链接进入。门户入口必须和原站点同源。保留原工作台链接，试用时另配门户地址。服务端对中心和一所逐次独立校验，未配置中心授权的生产账号不会自动获得中心权限。

中心数据复用 board_dataset_rows 的 center_access、center_minutes、center_meetings、center_daily、center_zeyu 分区。未加入一所通用底单注册表。没有建表、迁移或生产数据操作。查询项目使用现有合并查询，统筹侧提供只读列表与详情。预算及成本字段不返回。项目编号由项管或获授权的泽宇编辑人员填写，按完整编号关联。限定研发范围时勾选“仅查看指定研发项目”并填写编号。未勾选表示已授权研发页可见所有项目的限定字段。

## 在隔离环境启用

从 05-驾驶舱/board 执行。沿用现有 MySQL、花名册、AI、钉钉和 PUSH_BOARD_URL 配置。勿在生产关闭鉴权。

| 目的 | 操作 |
|---|---|
| 首位项管 | python -m scripts.init_center_manager <钉钉用户ID> 默认只核对在册姓名和部门。核对后附加 --commit 才写入中心授权 |
| 后续授权 | 项管在中心授权页分配具体板块。责任人须同时具备会议板块授权和记录绑定。仅姓名文本不授予编辑权。日常事项限项管 |
| 试导入 | 在业务页导入工作簿，检查来源、多人、重名和日期，勾选确认后整批提交。纪要支持粘贴和 DOCX，先复核草稿再下推 |
| 周提醒 | python -m scripts.push_center_weekly 默认仅统计待提醒人数。正式启用后由现有调度器按北京时间周一 10:00 执行同一命令并附加 --commit。未创建生产计划。每人每周只在成功时占用推送日志唯一键，异常回执先核实再重跑 |
| 回退 | 停止投递和中心写入，保留新反馈及中心分区快照，入口切回原 /。恢复仅针对中心分区，不能覆盖一所数据 |

## 本地验证

| 所在目录 | 命令 | 实际输出节选 |
|---|---|---|
| frontend | npm test -- --maxWorkers=2 --testTimeout=30000 | 34 passed (34)，182 passed (182) |
| frontend | npm run build -- --outDir ../../outputs/center-test-ui | 1612 modules transformed，built in 14.15s |
| board | python -m pytest tests/test_coordination.py tests/test_api.py tests/test_permissions.py tests/test_page_access.py tests/test_session.py -q -p no:cacheprovider | 142 passed in 5.13s |
| board | python -X utf8 tests/center_browser_check.py | PASS eight pages / project links / draft / selected task，PASS portal / feedback / denied / board / direct |

浏览器检查使用合成接口和同一组一所样本，截图在 outputs/center-check/。前端首次默认并发有 6 项超时。当前构建为 Windows 本地验证，发布仍使用 Linux 构建。工作簿只读预览得到一所研发月例会 280、生产月例会 153、日常 21、泽宇 14 条，未提交。数据库事务测试使用模拟连接，未进行真实 MySQL 双会话并发、真实模型、钉钉或生产试运行。

## 待补材料

交接目录只有 order.json，未发现原试用浏览器导出的 JSON 备份。需在原浏览器导出，按来源逐份核对初始底表和增量，保留冲突记录，试恢复后对比人员、日期、各期进度和反馈。未经该步骤不能确认历史数据迁移完成。
