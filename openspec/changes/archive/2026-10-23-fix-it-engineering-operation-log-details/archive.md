# IT工程操作日志明细修复归档记录

归档日期：2026-10-23（Asia/Shanghai）。变更：`fix-it-engineering-operation-log-details`；schema：`spec-driven`。

## 归档结果

全部规划文档完成，任务8/8项，没有未完成或未知标记。先同步2份主规格并逐项比对及严格验证，再移动到 `openspec/changes/archive/2026-10-23-fix-it-engineering-operation-log-details/`。原目录已不存在；移动前后7个原有文件SHA-256一致，本文件为完成移动核验后新增的归档记录。

## 主规格同步

| 主规格 | 同步后需求数 | 同步后场景数 |
|---|---:|---:|
| `board\it-engineering\spec.md` | 8 | 31 |
| `board\system-log\spec.md` | 8 | 26 |

修改IT数据访问边界，明确 Admin、PMO 按现有日志资格、页面授权和操作人范围查看IT日志明细的审计例外；新增IT工程日志保留具体操作、行身份、字段前后值及旧日志原样保留的要求。没有给PMO增加IT底单、单项目修改历史、快照或文件访问权限。

本次共新增1条需求、修改1条需求。未涉及的需求和场景逐块比对保持一致，包括前次总览变更同步的生命周期、独立项目状态、菜单及紧凑列宽。前次IT项目总览归档目录的9个文件哈希亦核验未改动。

## 命令与真实输出

命令在仓库根目录执行。

| 命令或核验 | 实际输出 |
|---|---|
| `openspec validate --specs --strict` | `Totals: 25 passed, 0 failed (25 items)` |
| `openspec validate fix-it-engineering-operation-log-details --strict`（移动前） | `Change 'fix-it-engineering-operation-log-details' is valid` |
| `git diff --check`（移动前） | 退出码0，无输出 |
| `openspec list --json`（移动后） | `"changes": []`，活动变更为0 |
| `openspec validate --specs --strict`（移动后复验） | `Totals: 25 passed, 0 failed (25 items)` |
| Python重新比对增量与主规格 | 2份全部一致，其余需求保持原文 |
| Python原有文件SHA-256比对 | 7个原有文件一致 |

OpenSpec CLI有用户级全局config.json无效后使用默认配置的提示，根目录解析正确且验证成功；两条正文较长的INFO不属于失败。

原代码、MySQL及浏览器验收保留在[verification.md](verification.md)，本次归档没有重跑应用测试，也未修改旧验证记录或日志数据。验证记录中的“未同步/未归档”反映当时交付阶段；本文件记录本次归档后的状态。旧记录内本地 `_work` 截图、上传和导出为当时临时验收产物，本轮未重新生成或核验这些外部产物。

本次只同步和归档OpenSpec文档，未修改业务代码、数据库或权限策略，未提交、推送或部署。

## 原有文件SHA-256

| 原变更相对路径 | 移动前后相同的SHA-256 |
|---|---|
| `.openspec.yaml` | `0ad492a63d87e00a8bc135b0a1a2b19270dbb9ffd997a69b89fd4ab72015a944` |
| `design.md` | `9b03df0fc952b50779a46739096898d18df9ad084b3053043b56320b350c17c4` |
| `proposal.md` | `e93c31dd53c37e067feac40c605e46a1eb633249174fe2eb382802dd1e0c67fc` |
| `tasks.md` | `511712b05fe450335e063e6b6486edd18fa1e4ddd5a1f41ced9bb96d602e2416` |
| `verification.md` | `52c7e985ac0f415838585e2f336ef02a956fb7330cfe1f185a92fdac70d46c4a` |
| `specs\board\it-engineering\spec.md` | `52c9c2086f760f6884892d6d378d675ec920edd0585d6fdd194af2a329a7731b` |
| `specs\board\system-log\spec.md` | `1d92220c461ca967114fc3c0e1efc88da944f042563126b27861f8c92b4d4c6a` |
