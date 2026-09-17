# -*- coding: utf-8 -*-
"""关键指标模块（V8 新增）的台账定义。

与 V6 的 12 张底单**分开注册**，不进 ``DATASETS``：那 12 张是整块注入
``window.__DATA__`` 的，关键指标一律按需拉取（决策 1）。混在一起的话，
``payload.build_board_payload`` 会把台账也注入首屏，正是要避免的事。

写入也不走 ``board_row_edits`` 覆盖层（决策 2）：这些台账没有"导入底单 +
人工改几格"的二元结构，行本身就是数据，直接写 ``board_dataset_rows.payload``，
但仍然逐次写 ``board_row_history`` 留痕。
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass


# ---------------------------------------------------------------------------
# 项目代码：关键指标台账挂在哪个代码上
# ---------------------------------------------------------------------------
# 项目主数据底单里 CR287/CA288 是合并的一行（立项总预算 23,764.23 万未拆），
# 但成本底单是分开记的（CA288 9,788.06 + CR287 13,976.17 = 23,764.23），
# 按 2026-09-16 决策，关键指标按两个项目分别呈现。
#
# 可见范围仍以主数据那一行为准：子代码的可见性 = 父代码的可见性。
# 不这么做的话，``visibility`` 用主数据算出的可见代码集合里没有 CA288 / CR287，
# 这两个项目的台账会被整批判为不可见。
PROJECT_SPLITS: dict[str, tuple[str, ...]] = {
    "CR287/CA288": ("CR287", "CA288"),
}

# 子代码 → 主数据里的父代码
SPLIT_PARENT: dict[str, str] = {
    child: parent for parent, children in PROJECT_SPLITS.items() for child in children
}


# 名称口径未确认时可以在这里登记，关键指标里就只显示代码。
# AB300 曾因两边名称不一致（旧系统「AB300 注射液(药械组合)」vs 主数据「阿巴帕肽注射液」）
# 短暂登记在此；2026-09-17 决定与其它项目保持一致，照常显示主数据名称。
NAME_SUPPRESSED: frozenset[str] = frozenset()


def canonical_code(code: str | None) -> str:
    """把台账上的项目代码换算成项目主数据里的代码，用于可见范围判定。"""
    text = str(code or "").strip()
    return SPLIT_PARENT.get(text, text)


def expand_codes(codes) -> list[str]:
    """把主数据代码展开成关键指标里实际呈现的代码（拆分项目展开成子代码）。"""
    output: list[str] = []
    for code in codes:
        output.extend(PROJECT_SPLITS.get(code, (code,)))
    return output


# ---------------------------------------------------------------------------
# 字段与模块定义
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str = "text"          # text | longtext | date | month | enum | chain | attach
    required: bool = False
    options: tuple[str, ...] = ()
    hint: str = ""


@dataclass(frozen=True)
class Module:
    key: str                     # 前端页签内的模块标识，如 "ref"
    dataset: str                 # 落库时的 dataset 名，如 "km_ref"
    title: str
    icon: str
    anchor_field: str            # 驱动到期预警的日期字段
    anchor_label: str            # 预警锚点的说明，前端直接显示
    fields: tuple[Field, ...]
    enabled: bool = False        # P1 只开参比制剂与项目瓶颈
    chain: tuple[str, ...] = ()  # 有进度链的模块，链上的步骤名
    chain_gate: int = -1         # 链上的硬卡点下标（-1 表示没有）
    # 卡点那一步的完成日期同时就是某个字段的值（参比制剂：第 5 步完成日 = 进口批件下发时间）。
    # 登记在这里由服务端同步，避免同一个日期要人手填两遍、两边还对不上。
    chain_gate_field: str = ""
    draft: bool = False          # 字段是建议稿，各专业尚未确认；页面上挂提示条
    status_field: str = ""       # 表示"这行还要不要盯"的状态字段
    done_states: tuple[str, ...] = ()   # 落到这些状态就不再预警
    extra_anchors: tuple[str, ...] = ()  # 除主锚点外还要盯的日期字段
    summary: str = ""            # 备用说明


def chain_field(module: "Module") -> str:
    """进度链存在哪个字段里。真实 schema 用的是 ``steps``，别再硬编码 ``chain``。"""
    for f in module.fields:
        if f.kind == "chain":
            return f.key
    return ""


def label_field(module: "Module") -> str:
    """预警标题里用哪个字段点名这一行——取第一个必填的短文本/枚举字段。"""
    for f in module.fields:
        if f.required and f.kind in ("text", "enum"):
            return f.key
    for f in module.fields:
        if f.kind in ("text", "enum"):
            return f.key
    return ""


def normalize_chain(value, length: int) -> list[str]:
    """把进度链归一成「每步一个完成日期」的定长数组，空串表示未完成。

    接受三种形态：旧版的整数（完成到第 N 步，就地升级但日期未知）、
    日期字符串数组，以及 8765 的 ``[{name, done, date, _by, _at}, …]``——
    迁移进来的行就是最后这一种，取其中的 ``date``。
    """
    out = [""] * length
    if isinstance(value, bool):
        return out
    if isinstance(value, int) or (isinstance(value, str) and value.isdigit()):
        return out          # 旧整数只知道"做了几步"，没有日期可留
    if isinstance(value, list):
        for i in range(min(len(value), length)):
            item = value[i]
            if isinstance(item, dict):
                # 8765 的步骤对象：done 为真但 date 为空时，留空表示"已完成、日期待补"
                item = item.get("date") or item.get("d") or ""
            out[i] = str(item or "").strip()
    return out


def sync_gate_field(module: "Module", row: dict) -> dict:
    """把卡点那一步的完成日期同步进对应字段，两处永远一致。"""
    if not module.chain_gate_field or module.chain_gate < 0:
        return row
    chain = row.get(chain_field(module))
    if not isinstance(chain, list) or module.chain_gate >= len(chain):
        return row
    step = chain[module.chain_gate]
    if isinstance(step, dict):
        step = step.get("date") or ""
    row[module.chain_gate_field] = str(step or "").strip()
    return row


def chain_done_count(chain) -> int:
    """已填完成日期的步数。"""
    return sum(1 for item in (chain or []) if str(item or "").strip())


# ---------------------------------------------------------------------------
# 以下字段定义与步骤链由 8765（智能项目管理系统）的 schema.py 真实定义生成，
# 不是我方拟稿——2026-09-17 决定「先按真实字段重写」。生成脚本见
# scratchpad/gen_modules.py；本文件只做「挑哪张台账、哪个字段当预警锚点」的映射。
#
# 有三个专项（方法开发、非临床、稳定性）在旧系统里就没有计划/截止日期列，
# 只有实际完成日，所以不产生到期预警——不是漏了，是原本就无从算起。
# ---------------------------------------------------------------------------

REF_STEPS = (
    "提出采购申请",
    "供应商比价",
    "签订合同",
    "付款",
    "进口批件下发",
    "供应商备货",
    "发货",
    "海关清关",
    "签收",
    "入库",
)

EQ_STEPS = (
    "需求评估",
    "URS批准",
    "技术交流",
    "招标比价",
    "定标",
    "签订合同",
    "付款",
    "供应商生产",
    "FAT发货",
    "到货",
    "安装调试",
    "4Q验证",
)

MAT_STEPS = (
    "质量要求确定",
    "候选供应商筛选",
    "样品索取与评估",
    "供应商问卷/资质审核",
    "供应商审计(现场/书面)",
    "审评结论(合格供应商)",
    "质量协议签订",
    "商务谈判与比价",
    "签订采购合同",
    "付款",
    "杂质对照品采购",
    "首批下单",
    "到货检验放行",
    "登记关联/备案",
)

PV_STEPS = (
    "工艺开发报告签批(研发)",
    "工艺开发报告签批(生产质量线上流程)",
    "技术转移方案签批(研发)",
    "技术转移方案签批(生产质量)",
)

BE_STEPS = (
    "CRO合同签订",
    "临床中心立项",
    "伦理会议",
    "伦理批件获取",
    "BE备案资料提交",
    "BE备案截止时间",
    "中心启动会",
    "首次给药",
    "入组完成",
    "生物样本寄送",
    "生物样本检测开始",
    "生物样本检测结束",
    "数据上传",
    "临床报告",
)


MODULES: tuple[Module, ...] = (
    Module(
        key="ref", dataset="km_ref", title="参比制剂", icon="🎯",
        anchor_field="exp_date", anchor_label="有效期至 · 到期前 1 个月转黄、已过期转红；另盯 建议到货日",
        enabled=True,
        extra_anchors=("sug_arrival",), chain=REF_STEPS, chain_gate=4, chain_gate_field="permit_eta",
        fields=(
            Field("batch_no", "批号", required=True, hint="必填，本表内唯一"),
            Field("spec", "规格", hint="如 5ml:100mg / 10mg×30片"),
            Field("mfr", "生产厂家"),
            Field("market", "上市国家"),
            Field("bottles", "每批瓶数", kind="num"),
            Field("sug_arrival", "建议到货日", kind="date", hint="次锚点，同样会预警"),
            Field("exp_date", "有效期至", kind="date", required=True, hint="到期前 1 个月自动预警（AR-D09），过期报 P1；驱动预警"),
            Field("import_permit", "一次性进口", kind="enum", options=("已办理", "办理中", "未办理", "不需要",)),
            Field("permit_eta", "进口批件下发时间", hint="与「一次性进口」配套；批件不下发，后面的备货发货全卡住"),
            Field("note", "备注", kind="longtext"),
            Field("steps", "采购进度", kind="chain"),
        ),
    ),
    Module(
        key="bn", dataset="km_bottleneck", title="项目瓶颈", icon="🚧",
        anchor_field="deadline", anchor_label="目标解决日 · 到期前 1 个月转黄、已过期转红",
        enabled=True,
        status_field="status", done_states=("已解决",),
        fields=(
            Field("title", "瓶颈标题", required=True, hint="必填，本表内唯一"),
            Field("area", "涉及专项"),
            Field("owner", "牵头人", required=True),
            Field("deadline", "目标解决日", kind="date", required=True, hint="驱动预警"),
            Field("status", "状态", kind="enum", required=True, options=("未解决", "解决中", "已解决",)),
            Field("desc", "描述与影响", kind="longtext"),
            Field("measure", "解决措施与进展", kind="longtext"),
        ),
    ),
    Module(
        key="eq", dataset="km_equipment", title="生产设备评估与建设", icon="🏭",
        anchor_field="need_date", anchor_label="需求到位日期 · 到期前 1 个月转黄、已过期转红；另盯 供应商承诺交期",
        enabled=True,
        extra_anchors=("promise_date",), chain=EQ_STEPS, chain_gate=6,
        fields=(
            Field("name", "设备/产线名称", required=True, hint="必填，本表内唯一"),
            Field("finish_date", "完成时间", hint="派生值：12 步链最后一步「4Q验证」的完成日期，不入库"),
            Field("category", "类别", hint="如 新购 / 改造 / 新建产线"),
            Field("urs_no", "关键URS编号"),
            Field("urs_status", "URS状态", kind="enum", options=("未起草", "已起草", "已批准",)),
            Field("vendors_engaged", "已技术交流供应商数", kind="num", hint="建议 ≥2 家，单一来源在 AR-D08 会被标风险"),
            Field("tender", "采购方式", hint="招标 / 比价 / 单一来源"),
            Field("need_date", "需求到位日期", kind="date", required=True, hint="驱动预警"),
            Field("promise_date", "供应商承诺交期", kind="date", hint="晚于需求日会自动标「逾期风险」；次锚点，同样会预警"),
            Field("vendor_note", "供应商生产/反馈进度与风险备注", kind="longtext"),
            Field("steps", "建设进度", kind="chain"),
        ),
    ),
    Module(
        key="mat", dataset="km_material", title="关键物料", icon="🧱",
        anchor_field="need_date", anchor_label="需求日 · 到期前 1 个月转黄、已过期转红；另盯 预计到货",
        enabled=True,
        extra_anchors=("eta",), chain=MAT_STEPS, chain_gate=9,
        fields=(
            Field("name", "物料名称", required=True, hint="必填。特殊品种写清楚，如 PLGA / 给药装置 / SM1 中间体"),
            Field("cat", "分类", kind="enum", options=("原料药", "起始物料", "关键辅料", "试剂", "包材",), hint="必填，与名称、供应商合起来是这一行的身份"),
            Field("supplier", "供应商名称", hint="同一物料有多家供应商时，每家单独一行"),
            Field("code", "代号", hint="如 SM1 / SM2"),
            Field("role", "供应商定位", hint="主供 / 候选 / 备选"),
            Field("backup", "备选供应商"),
            Field("reg_no", "登记号/状态", hint="如 Y20250xxxx / 状态 A；未登记要写清预计提交时间"),
            Field("reg_cn", "中国申报", kind="enum", options=("满足", "不满足", "待确认",)),
            Field("reg_us", "美国申报", kind="enum", options=("满足", "不满足", "待确认",)),
            Field("reg_eu", "欧盟申报", kind="enum", options=("满足", "不满足", "待确认",)),
            Field("special", "是否有特殊要求", kind="enum", options=("是", "否",), hint="低内毒素/无菌级/特殊粒径/特殊包装等，选「是」请在下一栏写清"),
            Field("special_note", "特殊要求说明", kind="longtext"),
            Field("qualified", "是否为合格供应商", kind="enum", options=("是", "否", "审计中",), hint="注册核查必查项：未通过审计的供应商不得用于注册批"),
            Field("audit_need", "有无审计需求", kind="enum", options=("是", "否",)),
            Field("audit", "审计状态", hint="如 现场审计通过（2025-10）/ 书面审计中"),
            Field("custom", "需定制", kind="enum", options=("是", "否",), hint="定制件交期长，需单独盯采购链"),
            Field("need_date", "需求日", kind="date", required=True, hint="驱动预警"),
            Field("eta", "预计到货", kind="date", hint="次锚点，同样会预警"),
            Field("arrived", "实际到货", kind="date"),
            Field("status", "状态", hint="如 未启动 / 已放行"),
            Field("quality", "质量要求", kind="longtext"),
            Field("risk_note", "物料风险分析", kind="longtext", hint="断供风险、登记风险、质量风险及应对"),
            Field("price", "价格"),
            Field("budget", "成本预算"),
            Field("impurity_count", "杂质对照品数", kind="num"),
            Field("impurity_budget", "杂质对照品预算"),
            Field("nego_points", "谈判要点", kind="longtext"),
            Field("note", "备注", kind="longtext"),
            Field("steps", "采购进度", kind="chain"),
        ),
    ),
    Module(
        key="mth", dataset="km_method", title="方法开发 / 验证 / 转移", icon="🔬",
        anchor_field="", anchor_label="本台账无日期锚点，不产生到期预警",
        enabled=True,
        summary="另有「方法开发-问题反馈」子台账（序号/问题描述/责任人/完成时间/完成进度/进度详情/完成状态），待接入",
        fields=(
            Field("name", "方法名称", required=True, hint="必填，本表内唯一"),
            Field("dev", "方法开发完成", kind="date"),
            Field("dev_report", "开发报告", kind="date"),
            Field("valid", "方法验证", kind="date"),
            Field("valid_report", "验证报告", kind="date"),
            Field("transfer", "方法转移", kind="date"),
        ),
    ),
    Module(
        key="frm", dataset="km_formula", title="处方 / 工艺开发", icon="⚗️",
        anchor_field="finish", anchor_label="完成时间 · 到期前 1 个月转黄、已过期转红",
        enabled=True,
        status_field="status", done_states=("已完成",),
        summary="另有「处方工艺-反应步骤」及总览/制剂/制剂类型三个章节，待接入",
        fields=(
            Field("name", "研究项目", required=True, hint="必填，本表内唯一"),
            Field("group", "所属", kind="enum", options=("简单制剂", "复杂制剂追加",)),
            Field("status", "状态", kind="enum", options=("未开始", "进行中", "已完成", "不适用",)),
            Field("owner", "负责人"),
            Field("finish", "完成时间", kind="date", hint="驱动预警"),
            Field("note", "结论/备注", kind="longtext"),
        ),
    ),
    Module(
        key="pv", dataset="km_pv", title="生产预试与验证", icon="🏗️",
        anchor_field="start", anchor_label="预计生产开始 · 到期前 1 个月转黄、已过期转红",
        enabled=True,
        status_field="status", chain=PV_STEPS,
        fields=(
            Field("batch_no", "批号", required=True, hint="必填，本表内唯一"),
            Field("seg", "所属段", kind="enum", options=("", "原料药", "制剂", "辅料/包材", "不区分",), hint="原料药 / 制剂 / 辅料包材"),
            Field("type", "批次类型", kind="enum", options=("预试批", "中试批", "验证批", "工艺验证(PV)批", "注册批", "清洁验证", "其他",)),
            Field("batch_size", "批量", hint="如 10万片 / 50kg"),
            Field("workshop", "车间"),
            Field("start", "预计生产开始", kind="date", hint="开产前 7 天自动提醒（AR-C10）；驱动预警"),
            Field("finish", "结束时间", kind="date"),
            Field("status", "状态", kind="enum", options=("未开始", "生产中", "已完成", "偏差处理中",)),
            Field("risk", "风险评估", kind="longtext", hint="偏差/OOS/放大风险及其影响"),
            Field("risk_control", "风险控制措施", kind="longtext", hint="与「风险评估」成对填写；只写风险不写措施的批次会在页脚提示"),
            Field("lessons", "结束后的经验总结", kind="longtext", hint="批次转「已完成」后填写，会自动汇总到总览的「经验与总结」"),
            Field("steps", "开产前签批", kind="chain"),
        ),
    ),
    Module(
        key="nc", dataset="km_nonclinical", title="非临床研究", icon="🐭",
        anchor_field="", anchor_label="本台账无日期锚点，不产生到期预警",
        enabled=True,
        fields=(
            Field("type", "试验类型", kind="enum", options=("单次给药毒性", "重复给药毒性", "安全药理", "药代动力学", "遗传毒性", "生殖毒性", "局部耐受", "免疫原性", "致癌性", "其他",)),
            Field("name", "试验名称/编号", required=True, hint="必填，本表内唯一"),
            Field("species", "动物种属", hint="如 SD大鼠 / 比格犬"),
            Field("lab", "GLP试验单位"),
            Field("dosing", "给药时间", kind="date"),
            Field("bleed_end", "采血结束", kind="date"),
            Field("assay_done", "检测完成", kind="date", hint="填了之后 60 天仍无报告会自动提醒（AR-K03）"),
            Field("report_done", "报告完成", kind="date"),
            Field("note", "备注", kind="longtext"),
        ),
    ),
    Module(
        key="be", dataset="km_clinical", title="临床与 BE", icon="🧬",
        anchor_field="ec_expiry", anchor_label="批件到期日 · 到期前 1 个月转黄、已过期转红；另盯 预计试验结束日",
        enabled=True,
        extra_anchors=("end_plan",), chain=BE_STEPS,
        fields=(
            Field("type", "试验类型", kind="enum", options=("I期临床", "预BE", "正式BE", "II期临床", "III期临床", "其他",)),
            Field("name", "试验名称/编号", required=True, hint="必填，本表内唯一"),
            Field("budget", "临床预算(万元)", kind="num"),
            Field("protocol", "试验方案"),
            Field("rld", "参比制剂"),
            Field("rld_market", "参比上市国"),
            Field("population", "给药人群"),
            Field("dose", "给药剂量"),
            Field("pi", "PI（主要研究者）"),
            Field("site", "临床试验单位"),
            Field("planned", "计划入组例数", kind="num"),
            Field("enrolled", "已入组例数", kind="num"),
            Field("sampling", "受试者取样安排", kind="longtext"),
            Field("bio_lab", "生物样品分析单位"),
            Field("bio_plan", "生物样品分析计划", kind="longtext"),
            Field("ec_no", "伦理批件号"),
            Field("ec_months", "批件有效期(月)", kind="num", hint="填了就能由批件获取日自动算到期日"),
            Field("ec_expiry", "批件到期日", kind="date", hint="留空则按 批件获取日 + 有效期月数 推算；盖不住试验全程会报 P1（AR-K05）；驱动预警"),
            Field("end_plan", "预计试验结束日", kind="date", hint="次锚点，同样会预警"),
            Field("conclusion", "预BE放行结论", kind="enum", options=("", "通过（可推进正式BE）", "有条件通过（需调整方案）", "不通过（需重做/改处方）", "终止",), hint="仅预BE 填。非「通过」时系统自动登记一条项目瓶颈"),
            Field("decider", "放行决策人"),
            Field("decide_date", "放行决策日", kind="date"),
            Field("stats", "统计分析结果", kind="longtext"),
            Field("report", "临床试验报告"),
            Field("steps", "临床进度", kind="chain"),
        ),
    ),
    Module(
        key="stb", dataset="km_stability", title="稳定性研究", icon="🌡️",
        anchor_field="", anchor_label="本台账无日期锚点，不产生到期预警",
        enabled=True,
        summary="另有「关键质量指标限度」子台账（指标/单位/警戒线/货架期限度），待接入",
        fields=(
            Field("type", "试验类型", required=True, hint="如 加速试验(40℃/75%RH) / 长期试验(25℃/60%RH) / 中间条件"),
            Field("spec", "试验规格", hint="必须写具体规格，不能写「全部规格」；原料药/辅料填「不适用」"),
            Field("start", "投样日期", kind="date", hint="取样点按投样日+月数推算，提前 1 周提醒（AR-C09）"),
            Field("temp", "温度"),
            Field("rh", "相对湿度"),
            Field("points", "考察时间点", hint="月数，逗号分隔，如 0,1,2,3,6"),
            Field("batches", "考察批号", hint="逗号分隔；填了才能按批×指标核对数据完整性"),
            Field("attrs", "考察指标", hint="逗号分隔；缺任一指标将单独报 P2"),
        ),
    ),
    Module(
        key="dos", dataset="km_dossier", title="申报资料撰写与审核", icon="📄",
        anchor_field="due", anchor_label="完成时间 · 到期前 1 个月转黄、已过期转红",
        enabled=True,
        status_field="status", done_states=("已定稿", "不适用",),
        fields=(
            Field("market", "市场", kind="enum", options=("中国", "美国", "欧洲",), hint="必填"),
            Field("section", "资料模块/章节", required=True, hint="必填，如 模块三 3.2.P 制剂 / Module 2.3 QOS"),
            Field("owner", "责任人"),
            Field("due", "完成时间", kind="date", required=True, hint="逾期未定稿报 P1（AR-M01）；14 天内进度不足 80% 报 P2（AR-M02）；驱动预警"),
            Field("pct", "目前进度%", kind="num", hint="0-100 的整数，不要写百分号"),
            Field("status", "状态", kind="enum", options=("未开始", "撰写中", "内审中", "已定稿", "不适用",), hint="标「已定稿」按 100% 计；「不适用」不计入整体进度"),
            Field("note", "备注", kind="longtext"),
        ),
    ),
    Module(
        key="rp", dataset="km_pathway", title="关键注册路径", icon="🧭",
        anchor_field="submit_plan", anchor_label="目标递交日 · 到期前 1 个月转黄、已过期转红",
        enabled=True,
        fields=(
            Field("market", "市场", kind="enum", required=True, options=("中国", "美国", "欧洲",), hint="必填，三个市场各一行"),
            Field("path", "注册途径", hint="中国如 化学药品4类（仿制）；美国如 ANDA / 505(b)(2)；欧洲如 DCP 分散程序 / ASMF"),
            Field("submit_plan", "目标递交日", kind="date", required=True, hint="距该日 60 天内整体进度不足 90% 报 P2、30 天内 P1（AR-M03）；驱动预警"),
            Field("owner", "市场负责人"),
            Field("note", "备注（法规要点/差异项）", kind="longtext"),
        ),
    ),
    Module(
        key="dev", dataset="km_device", title="器械验证", icon="🧩",
        anchor_field="plan", anchor_label="计划完成日 · 到期前 1 个月转黄、已过期转红；另盯 实际完成日",
        enabled=True,
        extra_anchors=("actual",), status_field="status",
        fields=(
            Field("task", "DHF 文件", required=True, hint="必填，本表内唯一"),
            Field("stage", "阶段", kind="enum", options=("Design and Development plan", "Design Inputs", "Design Outputs", "Design Verification", "Design Validation（美国）", "Design Validation（欧洲）", "Design Transfer", "Risk Management",)),
            Field("owner", "负责人"),
            Field("plan", "计划完成日", kind="date", required=True, hint="逾期未定稿报 P1；临期 14 天内进度不足 80% 报 P2；驱动预警"),
            Field("actual", "实际完成日", kind="date", hint="次锚点，同样会预警"),
            Field("pct", "进度%", kind="num", hint="0-100 的整数，不要写百分号"),
            Field("status", "状态", kind="enum", options=("未开始", "撰写中", "内审中", "已定稿", "不适用",)),
            Field("note", "时序要求与备注", kind="longtext", hint="系统预置的时序约束写在这里；改动前先确认不影响追溯链"),
        ),
    ),
    Module(
        key="fda", dataset="km_fda", title="FDA 迎检", icon="🛂",
        anchor_field="due", anchor_label="完成期限 · 到期前 1 个月转黄、已过期转红",
        enabled=True,
        status_field="status",
        summary="另有「FDA缺陷整改」子台账（类型/编号/缺陷/CAPA/答复期限/关闭日期）与「检查信息」章节，待接入",
        fields=(
            Field("area", "检查域", kind="enum", options=("批记录与生产", "质量体系与QA", "实验室与QC", "数据完整性", "设施设备与公用系统", "物料与仓储", "验证与确认", "变更与偏差CAPA", "文件与SOP", "人员与培训", "翻译与陪同", "其他",)),
            Field("title", "迎检风险点", required=True, hint="必填，本表内唯一"),
            Field("solution", "解决方案", kind="longtext"),
            Field("status", "完成情况", kind="enum", options=("未开始", "进行中", "已完成", "不适用",)),
            Field("progress", "进展说明"),
            Field("owner", "责任人"),
            Field("due", "完成期限", kind="date", required=True, hint="驱动预警"),
            Field("evidence", "证据/文件位置"),
        ),
    ),
)
MODULES_BY_KEY = {m.key: m for m in MODULES}
MODULES_BY_DATASET = {m.dataset: m for m in MODULES}
KM_DATASETS = frozenset(m.dataset for m in MODULES)
ENABLED_MODULES = tuple(m for m in MODULES if m.enabled)


def module_or_none(key: str) -> Module | None:
    return MODULES_BY_KEY.get(str(key or "").strip())


def new_row_key() -> str:
    """关键指标台账没有业务主键，由服务端生成稳定行主键。"""
    return "km-" + uuid.uuid4().hex[:16]


def field_keys(module: Module) -> frozenset[str]:
    return frozenset(f.key for f in module.fields)


def module_meta(module: Module) -> dict:
    """下发给前端的模块定义，前端据此画表头与详情表单。"""
    return {
        "key": module.key,
        "title": module.title,
        "icon": module.icon,
        "enabled": module.enabled,
        "anchorField": module.anchor_field,
        "anchorLabel": module.anchor_label,
        "summary": module.summary,
        "chain": list(module.chain),
        "chainGate": module.chain_gate,
        "chainGateField": module.chain_gate_field,
        "draft": module.draft,
        "statusField": module.status_field,
        "doneStates": list(module.done_states),
        "fields": [
            {
                "key": f.key, "label": f.label, "kind": f.kind,
                "required": f.required, "options": list(f.options), "hint": f.hint,
            }
            for f in module.fields
        ],
    }
