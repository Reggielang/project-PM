# 工程部权限启用与源表初装

日期：2026-10-26。用户在本会话要求补齐工程部策略，并将原文档数据初始化。

## 实际执行

目标：`172.16.31.144:3306/project`，使用当前应用数据库配置；未执行重新部署。

| 命令（工作目录 `05-驾驶舱/board/`） | 真实输出摘要 |
| --- | --- |
| `python -X utf8 -m scripts.activate_engineering_worklist` | `state=ready`，工程部策略`before=null`。 |
| `python -X utf8 -m scripts.load_engineering_worklist` | `state=dry_run, rows=3, progressPct=[50.0,0,0]`。 |
| `python -X utf8 -m scripts.activate_engineering_worklist --apply` | `state=activated, activationRecorded=true`；创建工程部策略，Admin已有工程部入口予以保留。 |
| `python -X utf8 -m scripts.load_engineering_worklist --apply` | `state=initialized, rows=3, activeRows=3`。 |

源文件：`assets/成都研发基地工程项目工作清单（成都工程部）.xlsx`；工作表“2#楼施工详细计划表”第3–5行。源文件SHA256：`844e88ad73e9f5eb48107be9e2a94e2d01af1e5b5ce714fbfabae9039822b1c1`。

## 写后读回

| 核对项 | 实际结果 |
| --- | --- |
| 工作项 | 3条有效记录，全部字段及稳定ID逐条等于源表解析结果。 |
| 行版本与历史 | 初始版本均为1，3条初始历史，修改前为空、修改后与源记录一致。 |
| 完成比例 | 50%、0%、0%；原始TBD、负责人、进度说明及空白均保留。 |
| 工程部策略 | 页面`engineering,data`；权限`查看本人项目,编辑/导出`。 |
| Admin | 已有`engineering`入口。 |
| 人员归属 | 原62条成员归属逐条未变；工程部仍为0人，人员需由Admin手工加入。 |
| 其他数据 | 其他底单总行数与有效行数未变，其他角色策略未变。 |
| 审计 | “工程部能力启用”1条、“工程部清单初装”1条。 |

写前快照：`board/_work/engineering-worklist/business-initialization-before.json`。

角色策略备份：`board/_work/permissions/engineering-worklist-before-bbf0b0f61faff816.json`，SHA256=`bbf0b0f61faff816a2c014a7c5da286ffaa6cc197854846e4b1ae1b3de41274f`，已重新计算核对。

完整读回结果：`board/_work/engineering-worklist/business-initialization-result.json`，`state=VERIFIED`。

本次只执行已授权的权限启用与清单初装，没有运行全量测试、修改表结构、迁移旧角色、自动分配人员、提交或推送代码。刷新权限管理即可配置工程部成员；Admin刷新工程部页面可读取3条工作项。
