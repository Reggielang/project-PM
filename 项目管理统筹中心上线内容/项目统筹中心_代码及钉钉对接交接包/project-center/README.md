# 项目统筹中心 · 代码交接

项目管理部 → AI 部门　｜　2026-12-14　｜　本地试用版，第 77 次保存

**仅供公司内部交接。** 原文件和拆分代码均含项目资料、人员姓名、会议记录和 Excel 底表。请在授权环境联调。正式发布前，将业务数据和附件迁入有权限控制的服务端，移除客户端的内置数据与默认管理员入口。

## 快速查看

完整解压后，用 Edge 或 Chrome 打开根目录的 `index.html`。这个文件与交接时的本地试用版逐字节一致，可作为验收对照。浏览器存储键为 `huiyu-pmo-offline-v1`。请用独立浏览器配置进行试验，避免覆盖日常使用的数据。

**迁移前先拿到最新数据。** 在原电脑、原浏览器、平时使用的原文件中点击「导出JSON备份」。另存备份并核对导出日期，按公司内部渠道交给迁移人员。新解压的页面无法自动取回原浏览器中的修改。若多人分别试用，请分开导出、比对后再合并。

## 开发与验证

用 Node.js 在本目录执行以下命令，构建和测试只使用内置模块。交接时验证环境为 Node.js 24.24.0。

```sh
node build.cjs
node --test test/frontend.test.cjs test/weekly.test.cjs
node integration/example.cjs
```

- `dist/index.html` 是从可编辑代码重新生成的本地版。修改后重新构建，本命令保留根目录的原版。
- `dist/weekly-reminders.cjs` 对外提供 `buildWeeklyRows(tasks, asOf)` 和 `weeklyTaskRisk(remaining, priority)`，可用于钉钉接入前的离线联调。示例仅打印虚构数据。
- `docs/integration.md` 说明数据迁移、权限、钉钉接入、周一提醒及验收要点。

## 代码定位

| 入口 | 用途 |
| --- | --- |
| `src/index.template.html`、`src/styles.css`、`src/order.json` | 页面模板、样式、拼装顺序 |
| `src/ui/app.js`、`src/ui/navigation.js` | 主组件 Hp、导航、查询和更新入口 |
| `src/data/local-store.js`、`src/data/mutations.js` | 本地数据读写、版本校验、修改与历史记录 |
| `src/meetings/`、`src/tasks/` | 纪要整理、复核下推、会议及日常事项、表头筛选 |
| `src/alerts/`、`src/reports/` | 风险筛选、按周预警、统计分析 |
| `src/construction/`、`src/launch/` | 工程建设、泽宇、土建、国内上市筹备、上市后成本优化入口 |
| `src/vendor/` | 随原文件分发的运行时、压缩逻辑和许可证声明 |
| `integration/`、`test/` | 本次交接增加的预警调用入口、示例与自动化测试 |

**代码形态。** 当前可交接的原件是已打包的 React 单页应用。`src/` 由该文件按功能拆分、排版，部分变量保留编译后的短名。脚本片段按清单在同一作用域内运行。交接包未包含打包前的 JSX 工程、独立后端、正式数据库或钉钉应用凭据。

现有纪要处理支持本地规则和导入整理结果，分析以本地统计为主。上市后成本优化页待补数据。钉钉免登、多人实时协同、定时投递、内网模型和研发驾驶舱同步需由部署团队接入。

## 交接校验

- 根目录 `index.html` 的 SHA-256 为 `392e8c4498b3b5cf40e4c8a935d06c25b77fbf681ffc16d5dfd2d598ebf8ac03`。
- 交接时对比原版和重建版的脚本语法树，355 个顶层语句节点一致。8 项 Node 测试覆盖底表解析、纪要下推与去重、备份恢复、筛选和预警边界。
- 以上验证覆盖代码逻辑。浏览器交互、钉钉客户端及公司网络环境须在联调时验收。
