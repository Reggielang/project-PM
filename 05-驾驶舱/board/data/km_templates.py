# -*- coding: utf-8 -*-
"""关键指标标准清单的固定版本（源系统快照：2026-10-09）。"""
from __future__ import annotations


STUDY_SIMPLE = ('处方前研究（原辅料相容性）',
 '参比制剂剖析（处方/工艺反推）',
 '处方筛选与优化',
 '工艺路线确定',
 '关键工艺参数（CPP）确定',
 '中间体控制与中控方法',
 '溶出曲线对比（f2）',
 '影响因素与稳定性初步评价',
 '包装系统选择与相容性初评',
 '批量放大评估')
STUDY_COMPLEX_EXTRA = ('关键质量属性（CQA）识别与 QbD 设计空间',
 '功能性/特殊辅料评估',
 '粒径与晶型（多晶型）控制',
 '载药与释放机制研究',
 '体外释放方法开发（IVRT）',
 '体内外相关性（IVIVC）评价',
 '灭菌/无菌工艺验证策略',
 '给药装置与制剂匹配性',
 '特殊包材可提取物与浸出物研究')
DOSSIER_SEED = {'中国': ('模块一 1.0 药品名称与申请事项',
        '模块一 1.3 证明性文件（营业执照/GMP/授权）',
        '模块一 1.4 药学研究资料综述',
        '模块一 1.6 药品说明书与标签设计样稿',
        '模块二 2.3 质量综述（QOS）',
        '模块三 3.2.S 原料药（含关联登记号）',
        '模块三 3.2.P 制剂',
        '模块三 3.2.A 附录（灭菌/外源因子/赋形剂）',
        '模块三 3.2.R 区域性信息（工艺信息表/BE批生产）',
        '模块四 非临床研究报告',
        '模块五 临床研究报告（BE 报告）',
        '申报前自查表与形式审查'),
 '美国': ('Module 1.2 Form FDA 356h / Application Form',
        'Module 1.3 Administrative（LOA/DMF 授权信/Debarment）',
        'Module 1.14 Labeling（Package Insert / Container Label）',
        'Module 1.12 Patent & Exclusivity（Paragraph 认证）',
        'Module 2.3 Quality Overall Summary',
        'Module 3.2.S Drug Substance（或引用 DMF）',
        'Module 3.2.P Drug Product',
        'Module 3.2.R Regional Information（Executed Batch Records/CoA）',
        'Module 4 Nonclinical Study Reports',
        'Module 5 Clinical（BE Study Report / Bioanalytical）',
        'eCTD 电子递交格式校验与 ESG 通道'),
 '欧洲': ('Module 1.2 Application Form',
        'Module 1.3 SmPC / Labelling / Package Leaflet',
        'Module 1.3.4 可读性测试（User Testing）',
        'Module 1.5 特殊要求（仿制药 Art.10(1) 依据）',
        'Module 2.3 Quality Overall Summary',
        'Module 3.2.S 原料药（或引用 ASMF/CEP）',
        'Module 3.2.P 制剂',
        'Module 3.2.R 区域性信息（工艺验证方案/医疗器械符合性）',
        'Module 4 非临床（文献综述）',
        'Module 5 临床（BE 报告 + 生物等效性豁免依据）',
        'eCTD EU 模块校验与 CESP 递交通道')}
DHF_SEED = (('Design and Development plan', 'Desgin development plan', '按列表顺序'),
 ('Design and Development plan', 'Target product profile', '按列表顺序'),
 ('Design and Development plan', 'Applicable Standards', '按列表顺序'),
 ('Design Inputs', 'use specification', '按列表顺序'),
 ('Design Inputs', 'user needs', '按列表顺序'),
 ('Design Inputs', 'RLD Characterisation plan', '按列表顺序'),
 ('Design Inputs', 'Design Inputs（Design traceability matrix）', '按列表顺序'),
 ('Design Inputs', 'Desgin input review', '按列表顺序'),
 ('Design Inputs', 'RLD Characterisation report', '按列表顺序'),
 ('Design Outputs',
  'Combination product specification（各组件材质、质量标准、图纸信息；说明书与标签设计信息）',
  '按列表顺序；包材定稿后评估是否要升级；确认各组件/包材与拟定成品标准是否符合识别的 Applicable Standards'),
 ('Design Outputs',
  'Design Outputs（Design traceability matrix updated）',
  '与 Combination product specification 同步开展'),
 ('Design Verification', 'Test Method Validation protocol', '按列表顺序'),
 ('Design Verification', 'Test Method Validation report', '按列表顺序'),
 ('Design Verification', 'Verification Readiness review', '按列表顺序'),
 ('Design Verification', 'Design Verification Plan（Design traceability matrix updated）', '按列表顺序'),
 ('Design Verification', 'Stability protocol', '按列表顺序'),
 ('Design Verification',
  'chemical characterization + Biocompatibility Testing',
  '按列表顺序；chemical characterization 自行完成（参照 ISO 10993-18）；Biocompatibility Testing '
  '委外——报美国选药明康德，仅报欧洲则 CNAS/CMA 资质即可'),
 ('Design Verification', 'Transport Validation report', '按列表顺序；按最终商业运输包装（打托）做，包装形式需提前确定'),
 ('Design Verification', 'Performance analysis report for aged and shipped samples', '按列表顺序'),
 ('Design Verification', 'Design Verification report（Design traceability matrix updated）', '按列表顺序'),
 ('Design Validation（美国）', 'Human Factors Engineering Plan', 'Desgin development plan 完成后即可开展'),
 ('Design Validation（美国）', 'Comparative Analysis', 'Design Verification report 完成之后、uFMEA 之前'),
 ('Design Validation（美国）', 'Human Factors Engineering report', 'uFMEA 完成之后'),
 ('Design Validation（欧洲）', 'Human Factors', '美国与欧洲的使用方法、用途、患者人群如不一致，这部分需分开评估'),
 ('Design Validation（欧洲）', 'Human Factors Plan', ''),
 ('Design Validation（欧洲）', 'Intended Use / Application Specification', ''),
 ('Design Validation（欧洲）', 'Formative Studies (if required)', ''),
 ('Design Validation（欧洲）', 'Comparative Task Analysis', ''),
 ('Design Validation（欧洲）', 'Labelling Comparison to RLD', ''),
 ('Design Validation（欧洲）', 'Summative Studies (if required)', ''),
 ('Design Validation（欧洲）', 'Human Factors Report', ''),
 ('Design Transfer', 'Design Transfer Plan', '按列表顺序'),
 ('Design Transfer', 'Design Transfer Report', '按列表顺序'),
 ('Design Transfer', 'review of DHF Complete', '按列表顺序'),
 ('Risk Management', 'Risk Management Plan 风险管理计划', 'Applicable Standards 适用标准文件完成之后'),
 ('Risk Management', 'Known Use Issues Report 已知使用问题报告', '与 Risk Management Plan 同步开展'),
 ('Risk Management',
  'Hazard List 危害清单',
  'Risk Management Plan 完成之后、Design Inputs（Design traceability matrix）之前完成'),
 ('Risk Management',
  'dFMEA',
  'Hazard List 完成后。建议分两阶段：设计输出阶段同步开展；Design Verification report 完成后再升级一次'),
 ('Risk Management', 'uFMEA', 'Comparative Analysis 完成后开展'),
 ('Risk Management', 'pFMEA', 'dFMEA 与 Design Verification report 完成后'),
 ('Risk Management', 'Risk Management Report 风险管理报告', '按列表顺序'))
FDA_SEED = (('批记录与生产', '批记录填写不规范、二次复核签名缺失（近12个月关键批）', '抽近12个月全部关键批批记录自查，缺签名/涂改不合规的逐批出说明并由QA复核归档'),
 ('批记录与生产', '工艺验证批的偏差处理与结论支持性不足', '梳理PV三批全部偏差，确认每条均已关闭且不影响验证结论，必要时补充风险评估'),
 ('质量体系与QA', 'SOP 现行版本与实际操作不一致、培训记录缺失', '按检查域清点在用SOP现行版，操作与文件不符的先改文件再培训，补齐培训签到与考核'),
 ('质量体系与QA', '变更控制与偏差CAPA 长期挂账未关闭', '导出台账筛出超期未关闭项，逐条定关闭计划；确无法关闭的写明理由与风险评估'),
 ('实验室与QC', '分析方法验证/转移报告与原始图谱无法追溯', '按品种建立方法—报告—图谱索引，核对图谱编号、审计追踪与复核签名齐全'),
 ('实验室与QC', 'OOS/OOT 调查记录不完整、无实验室阶段结论', '按SOP复核全部OOS/OOT，补齐第一阶段实验室调查与根本原因判定，缺项重新调查'),
 ('数据完整性', '仪器审计追踪未开启或未定期复核', '清点全部计算机化系统，未开启的立即开启并评估历史数据；建立按月复核记录'),
 ('数据完整性', '存在共享账号/超权限账号', '排查全部系统账号，取消共享账号、按岗位重设权限，留存权限矩阵与变更记录'),
 ('设施设备与公用系统', '水系统/HVAC 验证到期或日常监测超标未处理', '核对验证有效期与再验证计划，导出监测数据，超标点补齐调查与纠偏记录'),
 ('设施设备与公用系统', '设备确认(IQ/OQ/PQ)或校准超期', '按设备台账核对确认与校准状态，超期设备停用并安排复校，更新状态标识'),
 ('物料与仓储', '关键供应商审计到期、放行记录不完整', '核对供应商审计有效期与放行记录，到期的排审计计划，缺失记录追溯补齐'),
 ('验证与确认', '清洁验证残留限度依据不充分、未覆盖最差条件', '复核限度计算依据（毒理/PDE），确认最差产品与最难清洁部位已覆盖，不足则补验证'),
 ('文件与SOP', '受控文件发放回收记录缺失、现场存在作废版本', '现场清场核对文件版本，回收作废版并留记录，完善发放回收台账'),
 ('人员与培训', '关键岗位资质与GMP培训档案不齐', '按岗位清单核对资质证明与年度GMP培训记录，缺项补训并归档'),
 ('翻译与陪同', '翻译与陪同分工未定、资料调阅流程不清', '指定翻译与各域陪同人员并预演，明确资料调阅、复印与留存的现场流程'))


def seed_rows(kind: str, *, market: str = "", form: str = "", due: str = "", markets=()) -> list[dict]:
    """返回新的草稿行；调用方负责显式替换，不在读取时生成。"""
    if kind == "frm":
        if form not in ("简单制剂", "复杂制剂"):
            raise ValueError("制剂类型必须是简单制剂或复杂制剂")
        names = [("简单制剂", name) for name in STUDY_SIMPLE]
        if form == "复杂制剂":
            names += [("复杂制剂追加", name) for name in STUDY_COMPLEX_EXTRA]
        return [dict(name=name, group=group, status="未开始", owner="", finish="", note="")
                for group, name in names]
    if kind == "dos":
        if market not in DOSSIER_SEED:
            raise ValueError("申报市场必须是中国、美国或欧洲")
        return [dict(market=market, section=name, owner="", due=due, pct="0",
                     status="未开始", note="") for name in DOSSIER_SEED[market]]
    if kind == "dev":
        selected = set(markets)
        rows = []
        for stage, task, note in DHF_SEED:
            exclusive = "美国" if stage == "Design Validation（美国）" else (
                "欧洲" if stage == "Design Validation（欧洲）" else "")
            rows.append(dict(stage=stage, task=task, note=note, owner="", plan="", actual="",
                             pct="0", status="不适用" if exclusive and exclusive not in selected else "未开始"))
        return rows
    if kind == "fda":
        return [dict(area=area, title=title, solution=solution, owner="", due=due,
                     status="未开始", progress="", evidence="") for area, title, solution in FDA_SEED]
    raise ValueError("未知标准清单")
