# -*- coding: utf-8 -*-
"""V6 看板的 12 张底单定义。

``row_key`` 与 V6 的编辑覆盖层 key 保持一致：projects 用 ``code``、goals 用
``code|goal``、其余按行序号。``scoped`` 表示该表随项目可见范围过滤，语义
照搬 V6 的 ``fCode()``：行上没有 code 的一律保留。
"""
from __future__ import annotations

import re
import math
from dataclasses import dataclass
from datetime import date


META_DATASET = "meta"
META_ROW_KEY = "meta"


# 每张可编辑底单允许写入的字段。取自 V6 的编辑表单实际会写的键：
# projects 是 PROJ_FIELDS 22 项加上 saveProject() 重算的 team/teamN/yrBelong；
# saveProject() 也会算 totR，但它由桥接层在提交前剥掉——见下面 totR 那条注释；
# risks 是 RISK_FIELDS 8 项；issues 取「编辑」与「新增」两条路径的并集。
#
# 不在表里的字段一律拒收。要紧的是 projects/goals 的**主键字段不可写**：
# row_key 由 code（goals 还有 goal）算出，放任改 code 会让覆盖层和底单行对不上，
# 编辑下次加载就凭空消失。issues/risks 的 code 是「这条问题挂在哪个项目」的引用字段，
# 表单里本来就能改，所以允许——但要另外校验改成的项目在不在可写范围内。
EDITABLE_FIELDS: dict[str, frozenset[str]] = {
    "staff_efficiency_depts": frozenset({"capacityNote"}),
    "staff_efficiency_projects": frozenset({"sourceStage", "stageFactor", "difficultyFactor", "workloadFactor",
        "formulationPeople", "qualityPeople", "projectTotal", "remark"}),
    "engineering_worklist": frozenset({
        "sourceNo", "importance", "workItem",
        "responsibleDept", "owner", "dueText", "progressPct", "progressNote",
    }),
    "it_projects": frozenset({
        "sourceNo", "site", "requestDept", "projectName", "priority",
        "completionCriteria", "dueText", "itOwner", "businessOwner", "currentStage", "projectStatus",
        "progressPct", "currentDone", "nextPlan", "remarks", "reportYm",
    }),
    "projects": frozenset({
        "name", "big", "sub", "dept", "owner", "stage", "mkt", "spec", "batch", "shop",
        "start", "dur", "totB", "totS", "yrB", "yrS", "pw", "cat", "src",
        "tech", "qa", "pharm",
        # totR（立项预算使用率）不在这里：它在每个读取点由 totS / totB 现算，
        # 库里那一列是死列。留在白名单里就等于允许手填一个和分子分母对不上的比率，
        # 而现算之后它谁也影响不了——写得进去、读不出来，最难查。
        "team", "teamN", "yrBelong",
        # 优先度两列在白名单里，但另外还要过一道**角色**关，见 ROLE_LOCKED_FIELDS。
        "prio", "prioCat",
    }),
    "goals": frozenset({"planLast", "fin", "status", "ontime"}),
    # 年度目标类型（达成明细的参照表）。goal + big 是主键，建行时可写、建成锁死，
    # 所以不在这里；planN 也不在——它由 recount_achieve() 按当前目标行每次现算，
    # 手填的值写得进去、读不出来。真正能改的只有 KPI 分组。
    "achieve": frozenset({"group"}),
    "issues": frozenset({
        "cat", "prio", "code", "desc", "respDept", "resp",
        "raiseYm", "targetYm", "prog", "status", "detail",
        # 这条问题算不算绩效。空 ≠ 否：空是「还没定」，一律写「否」之后这两种
        # 情况就再也分不开了，所以不回填存量行。
        "inPerf",
    }),
    "risks": frozenset({"type", "code", "owner", "level", "prob", "impact", "status", "desc"}),
    # 下面五张是网格编辑（底单详情页）才开的，字段取 IMPMAP 里那张表的导入列。
    # tasks 的 code 是「这条计划属于哪个项目」的引用，可改，同样要校验挂靠范围。
    "tasks": frozenset({
        "code", "ms", "work", "owner", "plan", "latest", "fin", "ontime", "status", "reason",
    }),
    # nodes 的 code + seq 是主键，不在这里——挪一个节点的序号等于换一行，要插队就新建。
    # raw / statusRaw 是《研发项目关键节点进度计划表》的原文，留着可改：源表本身就会
    # 改口径，锁死的话只能眼看着它和上面几列对不上，没有任何补救入口。
    "nodes": frozenset({
        "node", "st", "stp", "en", "enp", "status", "statusRaw",
        "bud", "spend", "owner", "mentor", "raw",
    }),
    # monthly 的 code + ym 是主键，不在这里——改了这两个等于换一行，要新增就建新行。
    # amt 是「本月投入」，改它必须跟着重算项目支出，见 routes_state.save_edits。
    "monthly": frozenset({"amt"}),
    "people": frozenset({"no", "name", "dept", "pos"}),
    # depts 的 dept 是主键，同上。
    "depts": frozenset({"director", "n"}),
    # 偏离分析与纠偏措施。一个项目一行（code 是主键，不可改）。
    # 它和 tasks / goals 不是一个粒度：那两张是里程碑级、目标级，这张是**项目级**的
    # 「今年为什么偏了、怎么纠、纠到哪一步了」，来源是《年度计划偏离分析及纠编措施
    # 落实进度表》的两个 sheet 合成一行。
    "deviation": frozenset({
        "delay", "reason", "cause",
        "rdAct", "njAct", "promote", "actDept", "actOwner",
        "actDue", "actDueRaw", "actProg", "actPct",
    }),
}


# 在 EDITABLE_FIELDS 里、但还要另过一道**角色**关的列。
#
# 这是本系统第一个按列的权限。现有模型里「能改哪些行」由 routes_state._writable 按
# 可见范围算，「能改哪些列」是 EDITABLE_FIELDS 这张全局表——没有「这个人能改这几列」
# 这一层。优先度需要它：那是立项管理部按季度发布的正式排序，谁都能改的话，
# 一来项目负责人能把自己排到第一，二来下次发布跑一遍导入就把手改的静默盖掉。
#
# 实现方式是**裁白名单**而不是加一道判断：editable_fields_for() 按角色算出这个人
# 真正能写的列，服务端拿它校验、也拿它下发给网格。网格本来就是照着下发的这份
# 决定哪几列变灰的（bridge-grid.js 的 col.ro），所以前端一行不用改。
#
# 注意：整表导入（PUT /api/datasets）不过 _check_fields，得单独堵，
# 见 routes_state._check_locked_fields_unchanged。
ROLE_LOCKED_FIELDS: dict[str, frozenset[str]] = {
    "projects": frozenset({"prio", "prioCat"}),
    # 年度目标类型是全所口径：加一行，所有科室的达成明细都多一行；改一行，
    # 所有人看到的分组跟着变。主键列一并锁住——建行也得是管理员。
    "achieve": frozenset({"goal", "big", "group"}),
}

# 被挡下来时给人看的理由。跟字段表放一起：拒绝的理由和拒绝的规则分在两个文件里，
# 改了规则忘了改话术，用户看到的就是一句对不上的解释。
ROLE_LOCKED_REASON: dict[str, str] = {
    "projects": "项目优先度由立项管理部按季度发布，只有管理员 / PMO 能改。",
    "achieve": "年度目标类型是全所口径，改一行所有科室的达成明细都会跟着变，只有管理员 / PMO 能改。",
}


def editable_fields_for(dataset: str, *, with_locked: bool) -> frozenset[str]:
    """这个人在这张底单上真正能写的列。

    ``with_locked`` 由调用方按角色给（``grant.can_edit_priority``）。这里不 import auth——
    data 层不认识权限模型，认识了就成了双向依赖。
    """
    allowed = EDITABLE_FIELDS.get(dataset, frozenset())
    if with_locked:
        return allowed
    return allowed - ROLE_LOCKED_FIELDS.get(dataset, frozenset())


# 只在建行时可写的列。建成之后锁死——改它等于换一条记录的归属或口径。
#
# 2026-09-24 实测的洞：_check_fields(creating=True) 原来只额外放行自然主键列，
# 而新增表单把整张表的列都摆出来（createFields 只给 projects 配过）。建一条年度目标
# 时填了大类 / KPI分组 / 是否纳入年度KPI 一律 422——建出来的行挂不上达成明细、
# 也进不了 KPI 口径，而人在页面上看不出是哪几格惹的祸。
CREATE_ONLY_FIELDS: dict[str, frozenset[str]] = {
    "goals": frozenset({"name", "big", "sub", "dept", "owner", "group", "inKpi", "planFirst"}),
}


def creatable_fields_for(dataset: str, *, with_locked: bool) -> frozenset[str]:
    """建一行时接受的列：可写列 ∪ 自然主键列 ∪ 建行专用列。

    新增表单该出哪几格，取的也是这一份（``routes_board`` 下发 ``createFields``）。
    两边各算一份的话，页面上填得进去、保存说不接受——正是这个函数要消灭的症状。
    """
    if dataset in {"staff_efficiency_depts", "staff_efficiency_projects"}:
        return frozenset()
    item = DATASETS_BY_NAME.get(dataset)
    keys = frozenset(item.key_fields) if item else frozenset()
    if dataset in {"it_projects", "engineering_worklist"}:
        keys = frozenset()  # 标识由服务端生成，不是新增表单输入项。
    return (editable_fields_for(dataset, with_locked=with_locked)
            | keys | CREATE_ONLY_FIELDS.get(dataset, frozenset()))


# 字段值的**格式**约束。上面的白名单管「能不能写这个字段」，这里管「值长什么样」。
#
# 不设的话，白名单等于只拦字段名：2026-09-21 实测可以把本月投入写成 "abc"、
# 把完成进度写成 9999、把实际完成日写成「随便填」、把科室人数写成一个字典，
# 14 种非法值一条都没被拦下，全部落库。
#
# **只管格式，不管值域**。底单里的状态、类别这些存量值五花八门（问题状态里有
# 「持续跟进」这种不在下拉里的），硬校验值域会把存量行锁死——改这一行别的字段
# 不受影响（patch 只带改动的字段），但这个字段自己就再也存不回去了。
# 值域靠网格的下拉引导，这里拦的是「金额写成一句话」那一类。
#
# 范围按库里实测的取值定（2026-09-21）：本月投入有负数（冲销，最低 -45.84），
# 年度支出也有负数，所以这两个不能设下限为 0；完成进度实测 0–100；里程碑 1–6。
_TEXT_LONG = 2000      # desc / detail / work / reason，实测最长 352
_TEXT_SHORT = 500

# 枚举字段的值域。键优先取 '数据集.字段'，取不到再退回 '字段'——同名字段在不同底单里
# 值域不一样：status 在年度目标是「已完成/滞后…」，在问题闭环是「进行中/已闭环」，
# 在风险是「未处置/处置中/已处置」；cat 在项目主数据是疾病领域，在问题闭环是问题类别。
#
# 值域 = 2026-09-21 库里实测的取值 ∪ 编辑表单里能选的选项。存量值一个不少，
# 表单里点得到的也都在，所以锁上以后不会挡住任何一次正常填报。
# ``multi`` 表示这一列存的是顿号分隔的多选（「发补阶段、已获批」），逐项校验。
#
# 不锁的三个：projects.cat（13 种疾病领域）、issues.respDept（31 种部门名）、
# people.pos（49 种岗位）——基数高且会随业务增长，锁了等于每加一个岗位就要改代码。
_STAGES = ("待启动", "实验室研究", "已备案", "非临床批", "临床",
           "申报资料撰写及稳定性考察", "技术转移阶段", "发补阶段", "待获批", "已获批")
_GOAL_STATUS = ("进行中", "已完成", "滞后", "滞后完成", "已取消")
_ONTIME = ("按期", "逾期", "无计划日期")
# 关键节点的状态自成一套，和年度目标那套不通用（它有「计划中」「未启动」，没有「滞后」）。
# 值域取自看板画时间轴用的 NODE_COL 配色表（static/board.html）——那张表定义了哪些状态
# 有颜色，落进来一个表外的值，时间轴上那一条就是无色的，界面上看不出是数据错了。
# 库里实测 6 种（已完成 103 / 未启动 78 / 进行中 67 / 计划中 9 / 待启动 5 / 暂停 1），
# 「未完成」只在配色表里有、还没有人用过，一并锁进来。
_NODE_STATUS = ("待启动", "未启动", "计划中", "进行中", "已完成", "未完成", "暂停")
# 优先度的排序类别：《化学药物研究所研发优先顺序表》里四张表，去掉制剂/原料药这一维
# （它已经在 projects.big 上了），剩下的就是这两档。源表第 3、4 张叫「研发阶段」，
# 这里用「在研」——旁边已经有个 projects.stage 叫「项目阶段」，两个「阶段」摆在
# 同一排筛选条上分不清谁是谁。
_PRIO_CATS = ("（待）已申报", "在研")
# 项目大类。项目主数据、年度目标、年度目标类型三张表都用它，配对键也靠它，
# 三处各写一份的话，哪天多一类就会有一张表选不到、静默挂不上。
_BIG = ("制剂", "原料药")
# 计划开始 / 完成的日期精度：源表里写到月的那些，日期是补出来的月末，不是真的那一天。
_DATE_PREC = ("月", "日")

ENUM_RULES: dict[str, dict] = {
    "it_projects.priority": {"values": ("高", "中", "低")},
    "it_projects.currentStage": {"values": ("需求与方案", "开发与实施", "测试与验证", "上线试运行", "验收")},
    "it_projects.projectStatus": {"values": ("正常", "项目暂停", "项目终止")},
    "projects.big": {"values": _BIG},
    "achieve.big": {"values": _BIG},
    # 值域取自 meta.subtypes（编辑项目的子类下拉读它）：制剂四种 + 原料药两种。
    "projects.sub": {"values": ("固体制剂", "普通制剂", "复杂制剂", "改良新药", "辅料", "原料药")},
    "projects.stage": {"values": _STAGES, "multi": True},
    "projects.mkt": {"values": ("中国", "欧洲", "美国"), "multi": True},
    "projects.src": {"values": ("汇宇", "北美客户", "欧洲客户", "欧美客户", "客户"), "multi": True},
    "projects.yrBelong": {"values": ("项目年度预算", "其他预算(机动项目预算)")},
    "goals.status": {"values": _GOAL_STATUS},
    "goals.ontime": {"values": _ONTIME},
    "tasks.status": {"values": _GOAL_STATUS},
    "tasks.ontime": {"values": _ONTIME},
    # 值域取自 meta.issueCats（新增问题、筛选面板的下拉都读它），**不是**库里已经
    # 出现过的那 8 种。只按存量定的话，下拉里点得到、库里还没人用过的 9 个类别
    # 全会被拒——「批示事项」尤其要命：批示转问题是程序自动写的，锁窄了整个功能挂掉。
    # tests/test_state_routes.py 有用例守着这份表不许比 meta.issueCats 窄。
    "issues.cat": {"values": ("项目相关", "AI相关", "知识萃取", "立项评估", "质量管理",
                              "设备管理", "人员招聘", "人效测算", "欧洲GMP检查", "采购",
                              "设备及车间建设", "注册", "专利", "IT", "土建", "工程",
                              "批示事项")},
    "issues.prio": {"values": ("高", "中", "低")},
    "issues.status": {"values": ("进行中", "已闭环")},
    "issues.inPerf": {"values": ("是", "否")},
    "risks.type": {"values": ("投资成本预警", "客户/项目交付信用", "设备交付进度",
                              "人员效率不佳", "进度滞后", "合规审查缺陷整改")},
    "risks.level": {"values": ("高", "中", "低")},
    "risks.status": {"values": ("未处置", "处置中", "已处置")},
    "projects.prioCat": {"values": _PRIO_CATS},
    "nodes.status": {"values": _NODE_STATUS},
    "nodes.stp": {"values": _DATE_PREC},
    "nodes.enp": {"values": _DATE_PREC},
}

FIELD_RULES: dict[str, dict] = {
    "engineering_worklist.progressPct": {"kind": "num", "min": 0, "max": 100},
    "engineering_worklist.workItem": {"kind": "text", "max": _TEXT_LONG},
    "engineering_worklist.progressNote": {"kind": "text", "max": _TEXT_LONG},
    "it_projects.progressPct": {"kind": "num", "min": 0, "max": 100},
    "it_projects.reportYm": {"kind": "month"},
    "it_projects.completionCriteria": {"kind": "text", "max": _TEXT_LONG},
    "it_projects.currentDone": {"kind": "text", "max": _TEXT_LONG},
    "it_projects.nextPlan": {"kind": "text", "max": _TEXT_LONG},
    "it_projects.remarks": {"kind": "text", "max": _TEXT_LONG},
    # —— 数字 ——
    "amt": {"kind": "num", "min": -1_000_000, "max": 1_000_000},
    "n": {"kind": "int", "min": 0, "max": 100_000},
    "prog": {"kind": "num", "min": 0, "max": 100},
    "prob": {"kind": "num", "min": 0, "max": 100},
    "impact": {"kind": "num", "min": 0, "max": 100},
    "pw": {"kind": "num", "min": 0, "max": 1000},
    "dur": {"kind": "num", "min": 0, "max": 600},
    "ms": {"kind": "int", "min": 1, "max": 6},
    "teamN": {"kind": "int", "min": 0, "max": 1000},
    "totB": {"kind": "num", "min": 0, "max": 10_000_000},
    "yrB": {"kind": "num", "min": 0, "max": 10_000_000},
    "totS": {"kind": "num", "min": -10_000_000, "max": 10_000_000},
    "yrS": {"kind": "num", "min": -10_000_000, "max": 10_000_000},
    # 死列：不再写入也不再读取。值由「累计支出 ÷ 立项总预算」在每个读取点现算，
    # 库里存着的是 2026-09-23 之前加和写回的历史值。规则留着是因为整表导入的文件里
    # 仍可能带这一列，带了要按格式校验而不是直接炸；写不进 board_dataset_rows。
    "totR": {"kind": "num", "min": -100_000, "max": 100_000},
    # 节点序号是 row_key 的一半（code|seq），必须是整数：库里 265 行存的是 1.0 这种浮点，
    # 迁移时统一成 int——不统一的话，新增一行填 1 得到 'X|1'、老行是 'X|1.0'，
    # 同一个节点会变成两行，而且两行都建得出来。min 从 1 起：row_key_for 用的是
    # `str(值 or "")`，seq=0 会被当成空值退化成按行序号生成主键。
    "nodes.seq": {"kind": "int", "min": 1, "max": 999},
    # 优先度名次。源表四张表各自从 1 排起，最长那张 23 行；留到 999 是给以后加项目的余量。
    # 只收整数：名次要能排序，收了 "1（暂缓）" 这种就排不了了——那类写法由装载脚本
    # 汇总上报，不落库（2026-09-24 删掉 prioRaw 之后就没有承接它的列了）。
    "prio": {"kind": "int", "min": 1, "max": 999},
    # 年度目标类型的计划数。只读（现算），规则留着是因为导入的文件里带这一列，
    # 带了要按格式校验而不是当文本收下。
    "planN": {"kind": "int", "min": 0, "max": 9999},
    # 纠偏措施的完成进度。源表那一列是 0–1 的小数（0 / 0.1 / 0.2 / 0.3 / 0.6 / 1），
    # 导入时 ×100 存成 0–100，跟问题闭环的 prog 同一个口径——两个口径摆在同一张
    # 项目详情里，人得先想一下「这个 0.3 是 30% 还是 0.3%」。
    "actPct": {"kind": "num", "min": 0, "max": 100},
    # 节点预算 / 节点累计支出，万元。实测预算 12.9–14832.9、支出 0–2810.15。
    # 支出留负数：和 totS / yrS 同口径，冲销做得出来。
    "bud": {"kind": "num", "min": 0, "max": 100_000},
    "spend": {"kind": "num", "min": -100_000, "max": 100_000},
    # —— 日期 YYYY-MM-DD ——
    # tasks 的 plan / latest / fin 实测 134 行全是标准日期，没有「延至三季度」这类文字。
    "planFirst": {"kind": "date"},
    "planLast": {"kind": "date"},
    "fin": {"kind": "date"},
    "start": {"kind": "date"},
    "plan": {"kind": "date"},
    "latest": {"kind": "date"},
    # 关键节点的计划开始 / 计划完成。实测 265 行里非空的全是标准日期，没有文字写法；
    # 源表写到月的那些已经在装载时补成了月末，精度记在 stp / enp 上。
    # 用带前缀的键：st / en 是两个字母的通名，将来别的底单再出现一个同名字段，
    # 不带前缀就会被这条日期规则误伤。
    "nodes.st": {"kind": "date"},
    "nodes.en": {"kind": "date"},
    # 纠偏措施的预计完成时间。源表一列里混着三种写法：2026.09.30、
    # 2026-08-31 00:00:00（真 datetime）、「已完成」「持续进行」（文字）。
    # 认得出的归一成日期存这里，认不出的原样进 actDueRaw——不猜一个日子。
    "actDue": {"kind": "date"},
    # —— 月份 YYYY-MM ——
    "ym": {"kind": "month"},
    "raiseYm": {"kind": "month"},
    "targetYm": {"kind": "month"},
    # —— 人名列表（顿号分隔，存成数组）——
    "tech": {"kind": "list"},
    "qa": {"kind": "list"},
    "pharm": {"kind": "list"},
    "team": {"kind": "list"},
    # —— 长文本 ——
    "desc": {"kind": "text", "max": _TEXT_LONG},
    "detail": {"kind": "text", "max": _TEXT_LONG},
    "work": {"kind": "text", "max": _TEXT_LONG},
    "reason": {"kind": "text", "max": _TEXT_LONG},
    # 纠偏的那几段长文。源表实测最长 443 字（研发措施），留到 2000 跟别的长文一个口径。
    # 原因大类不锁值域：18 种写法里有「车间排产、滤芯堵塞」这种把两件事写在一起的，
    # 锁了以后每加一种就要改代码，跟 projects.cat、issues.respDept 同一个判断。
    "rdAct": {"kind": "text", "max": _TEXT_LONG},
    "njAct": {"kind": "text", "max": _TEXT_LONG},
    "promote": {"kind": "text", "max": _TEXT_LONG},
    "actProg": {"kind": "text", "max": _TEXT_LONG},
}

for _field in ("stageFactor", "difficultyFactor", "workloadFactor", "formulationPeople", "qualityPeople", "projectTotal"):
    FIELD_RULES["staff_efficiency_projects." + _field] = {"kind": "num", "min": 0}
FIELD_RULES["staff_efficiency_projects.stageFactor"]["max"] = 1
FIELD_RULES["staff_efficiency_projects.sourceStage"] = {"kind": "text", "max": _TEXT_LONG}
FIELD_RULES["staff_efficiency_projects.remark"] = {"kind": "text", "max": _TEXT_LONG}
FIELD_RULES["staff_efficiency_depts.capacityNote"] = {"kind": "text", "max": _TEXT_LONG}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
MULTI_SEP = "、"

# 枚举并进 FIELD_RULES，好让前端只取一张表。
for _key, _spec in ENUM_RULES.items():
    FIELD_RULES[_key] = dict(_spec, kind="enum")


def _rule_for(dataset: str, field: str) -> dict:
    """'数据集.字段' 优先，再退回 '字段'，都没有就当短文本。"""
    return (FIELD_RULES.get(f"{dataset}.{field}")
            or FIELD_RULES.get(field)
            or {"kind": "text", "max": _TEXT_SHORT})


def field_error(dataset: str, field: str, value) -> str:
    """这个值能不能写进这个字段；能写返回空串，不能写返回给人看的理由。"""
    rule = _rule_for(dataset, field)
    kind = rule["kind"]

    # 空值一律放行：清空一个格子是正常操作（撤销完成日、删掉备注）。
    if value is None or value == "":
        return ""

    if kind in ("num", "int"):
        # bool 是 int 的子类，True 会被当成 1 悄悄存进去。
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return f"要填数字，收到的是 {type(value).__name__}"
        if dataset == "engineering_worklist" and field == "progressPct" and not 0 <= value <= 100:
            return "完成比例须为0–100的有限数值"
        if dataset == "staff_efficiency_projects" and not math.isfinite(value):
            return "要填有限数值"
        if kind == "int" and float(value) != int(value):
            return "要填整数"
        if "min" in rule and value < rule["min"]:
            return f"不能小于 {rule['min']}"
        if "max" in rule and value > rule["max"]:
            return f"不能大于 {rule['max']}"
        return ""

    if kind in ("date", "month"):
        if not isinstance(value, str):
            return "日期要填文本"
        pattern, shape = (_DATE_RE, "YYYY-MM-DD") if kind == "date" else (_MONTH_RE, "YYYY-MM")
        if not pattern.match(value):
            return f"格式要写成 {shape}"
        # 格式对不代表日子存在：2026-13-45 匹配得上正则。
        year, month, day = (int(value[:4]), int(value[5:7]), int(value[8:10]) if kind == "date" else 1)
        try:
            date(year, month, day)
        except ValueError:
            return "不是一个真实存在的日期"
        return ""

    if kind == "enum":
        if not isinstance(value, str):
            return "要从给定的选项里选"
        allowed = tuple(rule.get("values") or ())
        parts = ([p.strip() for p in value.split(MULTI_SEP)] if rule.get("multi") else [value])
        outside = [p for p in parts if p and p not in allowed]
        if outside:
            return f"「{MULTI_SEP.join(outside)}」不在可选范围内（{MULTI_SEP.join(allowed)}）"
        return ""

    if kind == "list":
        if not isinstance(value, list):
            return "要填一组人名"
        if any(not isinstance(item, str) for item in value):
            return "人名要是文本"
        if sum(len(item) for item in value) > _TEXT_SHORT:
            return f"整体不能超过 {_TEXT_SHORT} 字"
        return ""

    if not isinstance(value, str):
        return f"要填文本，收到的是 {type(value).__name__}"
    if len(value) > rule.get("max", _TEXT_SHORT):
        return f"不能超过 {rule.get('max', _TEXT_SHORT)} 字"
    return ""


class GoalCompletionError(ValueError):
    """完成状态缺少有效完成日期。"""


def require_goal_completion(dataset: str, row: dict) -> None:
    if dataset == "goals" and row.get("status") in ("已完成", "滞后完成"):
        if not row.get("fin") or field_error(dataset, "fin", row["fin"]):
            raise GoalCompletionError("选择已完成或滞后完成时，必须填写有效的实际完成日期。")


def patch_errors(dataset: str, patch: dict | None, *, previous: dict | None = None) -> dict[str, str]:
    """整个 patch 里所有不合格式的字段 → 理由。"""
    if not patch:
        return {}
    found = {}
    for field, value in patch.items():
        # 仅允许同一项目保留未改变的历史阶段，不将自由文本开放给新增或改值。
        if (dataset == "it_projects" and field == "currentStage" and previous is not None
                and isinstance(value, str) and len(value) <= _TEXT_SHORT
                and value == previous.get(field)):
            continue
        reason = field_error(dataset, field, value)
        if reason:
            found[field] = reason
    if dataset == "staff_efficiency_projects" and "workloadFactor" in patch:
        value = patch["workloadFactor"]
        limit = {"申报": 0.5, "发补": 1}.get((previous or {}).get("stageCategory"))
        if limit is not None and isinstance(value, (int, float)) and value > limit:
            found["workloadFactor"] = f"该阶段工作量系数不能大于 {limit}"
    return found


@dataclass(frozen=True)
class Dataset:
    name: str
    key_fields: tuple[str, ...]   # 空元组表示按行序号生成 row_key
    scoped: bool                  # 是否随项目可见范围过滤


DATASETS: tuple[Dataset, ...] = (
    Dataset("staff_efficiency_depts", ("dept",), False),
    Dataset("staff_efficiency_projects", ("dept", "sourceCode"), False),
    Dataset("engineering_worklist", ("id",), False),
    Dataset("it_projects", ("id",), False),
    Dataset("projects", ("code",), True),
    Dataset("tasks", (), True),
    Dataset("goals", ("code", "goal"), True),
    # 年度目标类型：一个目标名一个大类一行，是达成明细的参照表。主键就是这两列
    # （原来按行序号 #0…#6，开放维护之后插一行就把后面每一行的身份都往后挪一位）。
    # 迁移脚本：scripts/migrate_achieve_key.py。
    Dataset("achieve", ("goal", "big"), False),
    Dataset("cost", (), True),
    Dataset("depts", ("dept",), False),
    Dataset("people", (), False),
    Dataset("issues", (), True),
    Dataset("risks", (), True),
    # 一个项目一个关键节点一行。原来按行序号生成主键（#0…#264），在弹窗里插一个节点
    # 就把它后面每一行的身份都往后挪一位——改的是 A 行，写进去的是 B 行。
    # 迁移脚本：scripts/migrate_node_keys.py。
    Dataset("nodes", ("code", "seq"), True),
    # 一个项目一行的偏离分析与纠偏措施。主键就是项目代码：源表两个 sheet 都是
    # 按项目组织的，一个项目不会有第二条纠偏记录。
    Dataset("deviation", ("code",), True),
    Dataset("directives", (), False),
    # 一个项目一个月一行；按行序号生成主键的话，导入顺序一变，同一行就换了身份。
    Dataset("monthly", ("code", "ym"), True),
)

DATASETS_BY_NAME = {item.name: item for item in DATASETS}
DATASET_NAMES = tuple(item.name for item in DATASETS)
SCOPED_DATASETS = frozenset(item.name for item in DATASETS if item.scoped)


def _key_part(value) -> str:
    """把一个主键字段渲染成字符串。

    整数值的浮点要按整数渲染：``1`` 和 ``1.0`` 在 JSON 里是两个值，``str()`` 出来是
    ``'1'`` 和 ``'1.0'``，拼成主键就是两行——而它们说的是同一条记录。
    这条路真的走得到：装载时从 Excel 读出来的节点序号是 ``1.0``，浏览器发上来的是
    ``1``（JS 里 1 和 1.0 是同一个数，``JSON.stringify`` 写出来就是 ``1``），
    两边各建一行，页面上是两条一模一样的节点，谁也覆盖不了谁。
    ``field_error`` 拦不住这个：它的 int 规则判的是 ``float(v) != int(v)``，1.0 过得去。
    """
    if isinstance(value, float) and not isinstance(value, bool) and value == int(value):
        return str(int(value))
    return str(value or "").strip()


def row_key_for(dataset: Dataset, row: dict, index: int) -> str:
    """生成稳定的行主键；缺少主键字段时退回行序号，保持导入顺序。"""
    if not dataset.key_fields:
        return f"#{index}"
    parts = [_key_part(row.get(field)) for field in dataset.key_fields]
    if not any(parts):
        return f"#{index}"
    return "|".join(parts)
