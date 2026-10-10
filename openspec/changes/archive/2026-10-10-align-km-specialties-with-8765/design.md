# Design

## Context

见 [proposal.md](proposal.md) 的 Why。PM 当前以 `data/km.py` 定义 14 张按项目加载的台账，`routes_km.py` 直接写行并记历史，`km.js` 动态渲染。现有 `attach` 类型仅占位，`km_formula` 只有研究项目行，`km_stability` 只有条件行，`km_fda` 只有风险行。原系统源码位于仓库根的 `项目管理预警系统/`；它作为模板依据，不作为 PM 的运行依赖。该目录当前是独立的未跟踪源码，故本文件末尾固化模板快照。

## Goals / Non-Goals

**Goals:**

- 14 个专项仍按项目与专项懒加载；新增章节和附件遵守相同的服务端可见范围。
- 标准清单按原系统固定版本生成，替换范围明确，失败可回滚，成功可审计并恢复。
- 稳定性趋势判定由可复算的数值规则得出，原因与处置由人填写。

**Non-Goals:**

- 本次不实现稳定性条件审批，且不把原系统的审批状态迁进 PM。
- 不同步原系统在线数据，不修改 `项目管理预警系统/` 源码。
- 不新增 FDA 483/EIR 缺陷整改子台账、DHF 时序预警或自动 AI 结论；现有到期预警继续按 PM 规则运行。后续若接入 AI，只能作为用户手动触发的建议，不能改写检测值、限度或人工结论。

## Decisions

### D1. 保留 14 张台账，专项章节另存明细

| 数据 | 设计 |
|---|---|
| 处方研究项目 | 继续使用 `board_km_frm` 对应的现有 `km_formula` 行；增加每项目一份处方档案和按步序存放的反应步骤 |
| 稳定性条件 | 继续使用现有 `km_stability` 行，按行主键关联检测点；新增每项目的质量指标限度、检测点和趋势分析记录 |
| 申报资料、DHF、FDA 风险 | 继续使用现有 `km_dossier`、`km_device`、`km_fda` 行 |
| FDA 检查信息 | 每项目一份独立记录，避免把检查信息重复写进 15 条风险行 |
| 附件 | 独立附件表，以项目和专项关联；公共附件无行/章节标识，记录或章节附件再带对应标识 |
| 清单替换 | 独立替换批次表，记录范围、快照、模板版本、操作人与时间 |

这些新增关系用明确的表承载，不把章节塞入任意一条台账行；否则首条风险或研究项目被删除时章节会一起丢失。新表按项目代码建索引。原台账字段新增仍走 `km_schema.py` 的补列机制，不重建旧表、不改旧行主键。

### D2. 生成是显式的范围内事务替换

处方研究项目、DHF、FDA 风险按「项目＋专项」替换；申报资料按「项目＋市场」替换。点击生成后，页面显示旧行数和将生成的条数，再提交一次明确动作。服务端在同一事务中锁定该范围、写可恢复快照、软删旧活动行、插入标准行，并写行历史与替换批次。快照失败或任一行失败时整笔回滚。旧行附件随旧行保留但从活动视图隐藏；恢复批次时恢复旧行和关联附件。恢复只允许在该批次之后目标范围未被再编辑时执行，避免覆盖新工作。

2026-10-10 用户确认的最终界面：生成按钮显示「生成标准清单」，说明和确认弹窗明确生成数量及替换已有记录的影响；稳定性导入显示「导入检测数据（Excel）」。批次记录继续展示，页面移除「恢复旧清单」按钮及其点击逻辑。服务端批次恢复接口和快照保留，以上调整不改变生成或恢复的数据事务。

原系统 `dosSeed`、`fdaSeed` 是追加，`dhfSeed` 与 `fmSeedItems` 是补缺；这里按用户回复改为替换。部署与读页面均不执行替换。模板由源文件复制为 PM 内的固定常量，并在测试中断言条目、顺序和数量；运行时不访问 8765。

### D3. 生成的草稿允许空日期

原系统模板创建的资料、DHF、FDA 风险可能尚无计划日期。当前 PM 对 `km_dossier.due`、`km_device.plan`、`km_fda.due` 的必填校验会阻止生成，因此这三列改为允许草稿留空；有对应目标递交日或预计检查日时带入日期初值。未填日期的行不产生到期预警，页面显示待补日期提示。已有非空日期与既有预警规则不变。

### D4. 附件使用受控接口和数据库存储

每个附件保存文件名、类型、字节数、哈希、上传人/时间、项目、专项、可选的行或章节位置及软删时间。图片和常用文件（PDF、Word、Excel）通过同一入口上传；图片预览，其他文件下载。单文件上限暂定 20 MB，扩展名、声明类型和实际文件特征需一致；返回头禁止浏览器执行上传内容。按项目可见范围验证每次列取、读取、下载，写操作再验 `编辑/导出` 权限。上传使用 PM 已有的 JSON/base64 请求方式，服务端解码后存 BLOB；不向浏览器暴露磁盘路径。选数据库是为了让单容器部署的备份与软删恢复包含附件，不另加文件卷。

### D5. 稳定性检测点按条件行主键关联

来源模板八列为「试验条件、批号、指标、单位、时间点月、数值、标准下限、标准上限」。上传前先解析和预检，使用条件类型与规格匹配 PM 的稳定性条件行；匹配不到或匹配多个时整份上传不写入。检测点的活动唯一键为项目、条件行主键、批号、指标、时间点月。先展示新增/更新差异，确认后在事务中写入和留痕。批号、指标、时间点月相同时更新旧点，不覆盖其他时间点。空下限保持空值，不转为 0。

质量指标限度按项目和指标名称维护，与检测点按名称关联。判定沿用原系统 `qclimit.py`：数值大于上限或小于下限为超限；等于或越过警戒线为警戒；超限优先。无相关限度时只画数据，不推断合格。趋势按条件、批号、指标分组，按时间点排序，图与表读取同一组点；预警按一条曲线的最严重数据点汇总。项目级原因/处置记录独立于条件填写，保留作者与时间。AI 可复用现有只读分析接口，但不进入本次必交付任务。

### D6. 前端仍由 `km.js` 扩展

继续由 `/api/km/meta` 和专项按需接口驱动，不改 `board.html`。各专项详情增加相应章节；新增表格和图表只在进入稳定性专项时取数。非临床仅调整备注标签和详情显示。FDA 检查信息使用源系统 `fda.py` 的五种类型和七种状态，15 项风险以 `dashboard.py` 的 `FDA_SEED` 为准。DHF 以 `dhf.py` 的八阶段 41 项为准，市场专属设计确认项按项目目标市场置「不适用」。资料清单以 `dossier.py` 为准，研究框架以 `schema.py` 为准。

## Risks / Trade-offs

| 风险及证伪方式 | 缓解与验收 |
|---|---|
| 清单替换丢失已填内容：先在测试库放入自定义行、附件及修改历史，执行生成后恢复，逐字段比较快照 | 替换前持久化快照、事务提交、批次恢复；测试快照写失败和插入第 N 行失败时旧行及附件完全不变 |
| 并发编辑与替换相撞：两会话同时编辑同一项目同一市场或生成两次 | 范围锁和版本检查；后到请求明确冲突，不出现重复行或半套模板 |
| 不可见项目附件泄露：直接改项目代码或附件 ID 请求下载 | 所有附件入口重新计算服务端可见范围，权限测试覆盖列表、预览、下载、删除 |
| 同名稳定性条件把检测点错挂：构造同类型/规格两行或无法匹配条件 | 导入预检列出歧义并拒绝写入；检测点永久引用条件行主键 |
| 数值误判：测试等于警戒线、等于货架期限度、空下限、0 值和缺限度 | 以源系统 `qclimit.judge` 为对照，前后端共用服务端结果 |
| 20 MB BLOB 增加数据库体积 | 限大小、按需下载、备份核对附件总字节数；不把附件混入首屏 |
| 原系统源码是当前未跟踪目录，后续工作可能拿不到 | 下方固化本轮核实的模板条目；实施时由 PM 自身常量提供模板 |

## Migration Plan

1. 在测试环境建立新表与必要补列，启动两次检查幂等；先不调用任何模板生成。
2. 对现有台账做项目、专项、行数与附件关联的基线快照。部署后核对旧行读回、权限与预警结果。
3. 先开放附件和新章节，再开放标准清单生成；对有旧行的项目逐次执行，记录替换批次和旧/新数量。不得在部署脚本中批量执行生成。
4. 每批替换后核对条目名称、顺序、数量、目标范围外行数、附件可恢复性；异常时用批次恢复旧行。旧表和旧列只补不删，回退应用代码后旧台账仍可读。

## Template Snapshot

以下是 2026-10-09 从用户提供的 `项目管理预警系统/` 源码读取的标准模板。模板文字与顺序是本次实施的核对依据；原系统后续变化不自动改变 PM 的模板。

### 处方/工艺研究项目（schema.py:691-723）

| 序号 | 类别 | 研究项目 |
|---:|---|---|
| 1 | 简单制剂 | 处方前研究（原辅料相容性） |
| 2 | 简单制剂 | 参比制剂剖析（处方/工艺反推） |
| 3 | 简单制剂 | 处方筛选与优化 |
| 4 | 简单制剂 | 工艺路线确定 |
| 5 | 简单制剂 | 关键工艺参数（CPP）确定 |
| 6 | 简单制剂 | 中间体控制与中控方法 |
| 7 | 简单制剂 | 溶出曲线对比（f2） |
| 8 | 简单制剂 | 影响因素与稳定性初步评价 |
| 9 | 简单制剂 | 包装系统选择与相容性初评 |
| 10 | 简单制剂 | 批量放大评估 |
| 11 | 复杂制剂追加 | 关键质量属性（CQA）识别与 QbD 设计空间 |
| 12 | 复杂制剂追加 | 功能性/特殊辅料评估 |
| 13 | 复杂制剂追加 | 粒径与晶型（多晶型）控制 |
| 14 | 复杂制剂追加 | 载药与释放机制研究 |
| 15 | 复杂制剂追加 | 体外释放方法开发（IVRT） |
| 16 | 复杂制剂追加 | 体内外相关性（IVIVC）评价 |
| 17 | 复杂制剂追加 | 灭菌/无菌工艺验证策略 |
| 18 | 复杂制剂追加 | 给药装置与制剂匹配性 |
| 19 | 复杂制剂追加 | 特殊包材可提取物与浸出物研究 |

### 申报资料（dossier.py:43-85）

| 市场 | 序号 | 标准章节 |
|---|---:|---|
| 中国 | 1 | 模块一 1.0 药品名称与申请事项 |
| 中国 | 2 | 模块一 1.3 证明性文件（营业执照/GMP/授权） |
| 中国 | 3 | 模块一 1.4 药学研究资料综述 |
| 中国 | 4 | 模块一 1.6 药品说明书与标签设计样稿 |
| 中国 | 5 | 模块二 2.3 质量综述（QOS） |
| 中国 | 6 | 模块三 3.2.S 原料药（含关联登记号） |
| 中国 | 7 | 模块三 3.2.P 制剂 |
| 中国 | 8 | 模块三 3.2.A 附录（灭菌/外源因子/赋形剂） |
| 中国 | 9 | 模块三 3.2.R 区域性信息（工艺信息表/BE批生产） |
| 中国 | 10 | 模块四 非临床研究报告 |
| 中国 | 11 | 模块五 临床研究报告（BE 报告） |
| 中国 | 12 | 申报前自查表与形式审查 |
| 美国 | 1 | Module 1.2 Form FDA 356h / Application Form |
| 美国 | 2 | Module 1.3 Administrative（LOA/DMF 授权信/Debarment） |
| 美国 | 3 | Module 1.14 Labeling（Package Insert / Container Label） |
| 美国 | 4 | Module 1.12 Patent & Exclusivity（Paragraph 认证） |
| 美国 | 5 | Module 2.3 Quality Overall Summary |
| 美国 | 6 | Module 3.2.S Drug Substance（或引用 DMF） |
| 美国 | 7 | Module 3.2.P Drug Product |
| 美国 | 8 | Module 3.2.R Regional Information（Executed Batch Records/CoA） |
| 美国 | 9 | Module 4 Nonclinical Study Reports |
| 美国 | 10 | Module 5 Clinical（BE Study Report / Bioanalytical） |
| 美国 | 11 | eCTD 电子递交格式校验与 ESG 通道 |
| 欧洲 | 1 | Module 1.2 Application Form |
| 欧洲 | 2 | Module 1.3 SmPC / Labelling / Package Leaflet |
| 欧洲 | 3 | Module 1.3.4 可读性测试（User Testing） |
| 欧洲 | 4 | Module 1.5 特殊要求（仿制药 Art.10(1) 依据） |
| 欧洲 | 5 | Module 2.3 Quality Overall Summary |
| 欧洲 | 6 | Module 3.2.S 原料药（或引用 ASMF/CEP） |
| 欧洲 | 7 | Module 3.2.P 制剂 |
| 欧洲 | 8 | Module 3.2.R 区域性信息（工艺验证方案/医疗器械符合性） |
| 欧洲 | 9 | Module 4 非临床（文献综述） |
| 欧洲 | 10 | Module 5 临床（BE 报告 + 生物等效性豁免依据） |
| 欧洲 | 11 | eCTD EU 模块校验与 CESP 递交通道 |

### DHF（dhf.py:62-145）

| 序号 | 阶段 | 文件 | 时序要求与备注 |
|---:|---|---|---|
| 1 | Design and Development plan | Desgin development plan | 按列表顺序 |
| 2 | Design and Development plan | Target product profile | 按列表顺序 |
| 3 | Design and Development plan | Applicable Standards | 按列表顺序 |
| 4 | Design Inputs | use specification | 按列表顺序 |
| 5 | Design Inputs | user needs | 按列表顺序 |
| 6 | Design Inputs | RLD Characterisation plan | 按列表顺序 |
| 7 | Design Inputs | Design Inputs（Design traceability matrix） | 按列表顺序 |
| 8 | Design Inputs | Desgin input review | 按列表顺序 |
| 9 | Design Inputs | RLD Characterisation report | 按列表顺序 |
| 10 | Design Outputs | Combination product specification（各组件材质、质量标准、图纸信息；说明书与标签设计信息） | 按列表顺序；包材定稿后评估是否要升级；确认各组件/包材与拟定成品标准是否符合识别的 Applicable Standards |
| 11 | Design Outputs | Design Outputs（Design traceability matrix updated） | 与 Combination product specification 同步开展 |
| 12 | Design Verification | Test Method Validation protocol | 按列表顺序 |
| 13 | Design Verification | Test Method Validation report | 按列表顺序 |
| 14 | Design Verification | Verification Readiness review | 按列表顺序 |
| 15 | Design Verification | Design Verification Plan（Design traceability matrix updated） | 按列表顺序 |
| 16 | Design Verification | Stability protocol | 按列表顺序 |
| 17 | Design Verification | chemical characterization + Biocompatibility Testing | 按列表顺序；chemical characterization 自行完成（参照 ISO 10993-18）；Biocompatibility Testing 委外——报美国选药明康德，仅报欧洲则 CNAS/CMA 资质即可 |
| 18 | Design Verification | Transport Validation report | 按列表顺序；按最终商业运输包装（打托）做，包装形式需提前确定 |
| 19 | Design Verification | Performance analysis report for aged and shipped samples | 按列表顺序 |
| 20 | Design Verification | Design Verification report（Design traceability matrix updated） | 按列表顺序 |
| 21 | Design Validation（美国） | Human Factors Engineering Plan | Desgin development plan 完成后即可开展 |
| 22 | Design Validation（美国） | Comparative Analysis | Design Verification report 完成之后、uFMEA 之前 |
| 23 | Design Validation（美国） | Human Factors Engineering report | uFMEA 完成之后 |
| 24 | Design Validation（欧洲） | Human Factors | 美国与欧洲的使用方法、用途、患者人群如不一致，这部分需分开评估 |
| 25 | Design Validation（欧洲） | Human Factors Plan |  |
| 26 | Design Validation（欧洲） | Intended Use / Application Specification |  |
| 27 | Design Validation（欧洲） | Formative Studies (if required) |  |
| 28 | Design Validation（欧洲） | Comparative Task Analysis |  |
| 29 | Design Validation（欧洲） | Labelling Comparison to RLD |  |
| 30 | Design Validation（欧洲） | Summative Studies (if required) |  |
| 31 | Design Validation（欧洲） | Human Factors Report |  |
| 32 | Design Transfer | Design Transfer Plan | 按列表顺序 |
| 33 | Design Transfer | Design Transfer Report | 按列表顺序 |
| 34 | Design Transfer | review of DHF Complete | 按列表顺序 |
| 35 | Risk Management | Risk Management Plan 风险管理计划 | Applicable Standards 适用标准文件完成之后 |
| 36 | Risk Management | Known Use Issues Report 已知使用问题报告 | 与 Risk Management Plan 同步开展 |
| 37 | Risk Management | Hazard List 危害清单 | Risk Management Plan 完成之后、Design Inputs（Design traceability matrix）之前完成 |
| 38 | Risk Management | dFMEA | Hazard List 完成后。建议分两阶段：设计输出阶段同步开展；Design Verification report 完成后再升级一次 |
| 39 | Risk Management | uFMEA | Comparative Analysis 完成后开展 |
| 40 | Risk Management | pFMEA | dFMEA 与 Design Verification report 完成后 |
| 41 | Risk Management | Risk Management Report 风险管理报告 | 按列表顺序 |

### FDA 迎检风险（dashboard.py 的 FDA_SEED；fda.py:27-36 提供类型和状态）

| 序号 | 检查域 | 风险点 | 建议解决方案 |
|---:|---|---|---|
| 1 | 批记录与生产 | 批记录填写不规范、二次复核签名缺失（近12个月关键批） | 抽近12个月全部关键批批记录自查，缺签名/涂改不合规的逐批出说明并由QA复核归档 |
| 2 | 批记录与生产 | 工艺验证批的偏差处理与结论支持性不足 | 梳理PV三批全部偏差，确认每条均已关闭且不影响验证结论，必要时补充风险评估 |
| 3 | 质量体系与QA | SOP 现行版本与实际操作不一致、培训记录缺失 | 按检查域清点在用SOP现行版，操作与文件不符的先改文件再培训，补齐培训签到与考核 |
| 4 | 质量体系与QA | 变更控制与偏差CAPA 长期挂账未关闭 | 导出台账筛出超期未关闭项，逐条定关闭计划；确无法关闭的写明理由与风险评估 |
| 5 | 实验室与QC | 分析方法验证/转移报告与原始图谱无法追溯 | 按品种建立方法—报告—图谱索引，核对图谱编号、审计追踪与复核签名齐全 |
| 6 | 实验室与QC | OOS/OOT 调查记录不完整、无实验室阶段结论 | 按SOP复核全部OOS/OOT，补齐第一阶段实验室调查与根本原因判定，缺项重新调查 |
| 7 | 数据完整性 | 仪器审计追踪未开启或未定期复核 | 清点全部计算机化系统，未开启的立即开启并评估历史数据；建立按月复核记录 |
| 8 | 数据完整性 | 存在共享账号/超权限账号 | 排查全部系统账号，取消共享账号、按岗位重设权限，留存权限矩阵与变更记录 |
| 9 | 设施设备与公用系统 | 水系统/HVAC 验证到期或日常监测超标未处理 | 核对验证有效期与再验证计划，导出监测数据，超标点补齐调查与纠偏记录 |
| 10 | 设施设备与公用系统 | 设备确认(IQ/OQ/PQ)或校准超期 | 按设备台账核对确认与校准状态，超期设备停用并安排复校，更新状态标识 |
| 11 | 物料与仓储 | 关键供应商审计到期、放行记录不完整 | 核对供应商审计有效期与放行记录，到期的排审计计划，缺失记录追溯补齐 |
| 12 | 验证与确认 | 清洁验证残留限度依据不充分、未覆盖最差条件 | 复核限度计算依据（毒理/PDE），确认最差产品与最难清洁部位已覆盖，不足则补验证 |
| 13 | 文件与SOP | 受控文件发放回收记录缺失、现场存在作废版本 | 现场清场核对文件版本，回收作废版并留记录，完善发放回收台账 |
| 14 | 人员与培训 | 关键岗位资质与GMP培训档案不齐 | 按岗位清单核对资质证明与年度GMP培训记录，缺项补训并归档 |
| 15 | 翻译与陪同 | 翻译与陪同分工未定、资料调阅流程不清 | 指定翻译与各域陪同人员并预演，明确资料调阅、复印与留存的现场流程 |

### 源码校验

| 文件 | SHA-256 |
|---|---|
| schema.py | `245f7e699f5282899eb40ddbffc288379e59e889b5b19b31ebe405ee7121b2a3` |
| dossier.py | `9c51501d8e0e9d89c7a7236adb6519e13b1d9baccc8205a0ec93b2f16a0b7d1c` |
| dhf.py | `1f184233e7bbb871312902a6e390851e60f6e416c2f18e7a5336ee1bbb0beff9` |
| fda.py | `b4d0995dcf3b8f146ef9381d221bc01f7a8f56f4a21db09c8fa034db1c52a506` |
| dashboard.py | `09bc0fa72fe5bc536e869e0fb654b4fe02ed36d060608822919734c65eb31d2b` |
