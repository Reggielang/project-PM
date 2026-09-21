# -*- coding: utf-8 -*-
"""V6 看板的 12 张底单定义。

``row_key`` 与 V6 的编辑覆盖层 key 保持一致：projects 用 ``code``、goals 用
``code|srcGoal``、其余按行序号。``scoped`` 表示该表随项目可见范围过滤，语义
照搬 V6 的 ``fCode()``：行上没有 code 的一律保留。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date


META_DATASET = "meta"
META_ROW_KEY = "meta"


# 每张可编辑底单允许写入的字段。取自 V6 的编辑表单实际会写的键：
# projects 是 PROJ_FIELDS 22 项加上 saveProject() 重算的 team/teamN/totR/yrBelong；
# risks 是 RISK_FIELDS 8 项；issues 取「编辑」与「新增」两条路径的并集。
#
# 不在表里的字段一律拒收。要紧的是 projects/goals 的**主键字段不可写**：
# row_key 由 code（goals 还有 srcGoal）算出，放任改 code 会让覆盖层和底单行对不上，
# 编辑下次加载就凭空消失。issues/risks 的 code 是「这条问题挂在哪个项目」的引用字段，
# 表单里本来就能改，所以允许——但要另外校验改成的项目在不在可写范围内。
EDITABLE_FIELDS: dict[str, frozenset[str]] = {
    "projects": frozenset({
        "name", "big", "sub", "dept", "owner", "stage", "mkt", "spec", "batch", "shop",
        "start", "dur", "totB", "totS", "yrB", "yrS", "pw", "cat", "src",
        "tech", "qa", "pharm",
        "team", "teamN", "totR", "yrBelong",
    }),
    "goals": frozenset({"planLast", "fin", "status", "ontime"}),
    "issues": frozenset({
        "cat", "prio", "code", "desc", "respDept", "resp",
        "raiseYm", "targetYm", "prog", "status", "detail",
    }),
    "risks": frozenset({"type", "code", "owner", "level", "prob", "impact", "status", "desc"}),
    # 下面四张是网格编辑（底单详情页）才开的，字段取 IMPMAP 里那张表的导入列。
    # tasks 的 code 是「这条计划属于哪个项目」的引用，可改，同样要校验挂靠范围。
    "tasks": frozenset({
        "code", "ms", "work", "owner", "plan", "latest", "fin", "ontime", "status", "reason",
    }),
    # monthly 的 code + ym 是主键，不在这里——改了这两个等于换一行，要新增就建新行。
    # amt 是「本月投入」，改它必须跟着重算项目支出，见 routes_state.save_edits。
    "monthly": frozenset({"amt"}),
    "people": frozenset({"no", "name", "dept", "pos"}),
    # depts 的 dept 是主键，同上。
    "depts": frozenset({"director", "n"}),
}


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

ENUM_RULES: dict[str, dict] = {
    "projects.big": {"values": ("制剂", "原料药")},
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
    "risks.type": {"values": ("投资成本预警", "客户/项目交付信用", "设备交付进度",
                              "人员效率不佳", "进度滞后", "合规审查缺陷整改")},
    "risks.level": {"values": ("高", "中", "低")},
    "risks.status": {"values": ("未处置", "处置中", "已处置")},
}

FIELD_RULES: dict[str, dict] = {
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
    "totR": {"kind": "num", "min": -100_000, "max": 100_000},
    # —— 日期 YYYY-MM-DD ——
    # tasks 的 plan / latest / fin 实测 134 行全是标准日期，没有「延至三季度」这类文字。
    "planFirst": {"kind": "date"},
    "planLast": {"kind": "date"},
    "fin": {"kind": "date"},
    "start": {"kind": "date"},
    "plan": {"kind": "date"},
    "latest": {"kind": "date"},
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
}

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


def patch_errors(dataset: str, patch: dict | None) -> dict[str, str]:
    """整个 patch 里所有不合格式的字段 → 理由。"""
    if not patch:
        return {}
    found = {}
    for field, value in patch.items():
        reason = field_error(dataset, field, value)
        if reason:
            found[field] = reason
    return found


@dataclass(frozen=True)
class Dataset:
    name: str
    key_fields: tuple[str, ...]   # 空元组表示按行序号生成 row_key
    scoped: bool                  # 是否随项目可见范围过滤


DATASETS: tuple[Dataset, ...] = (
    Dataset("projects", ("code",), True),
    Dataset("tasks", (), True),
    Dataset("goals", ("code", "srcGoal"), True),
    Dataset("achieve", (), False),
    Dataset("cost", (), True),
    Dataset("depts", ("dept",), False),
    Dataset("people", (), False),
    Dataset("issues", (), True),
    Dataset("risks", (), True),
    Dataset("nodes", (), True),
    Dataset("directives", (), False),
    # 一个项目一个月一行；按行序号生成主键的话，导入顺序一变，同一行就换了身份。
    Dataset("monthly", ("code", "ym"), True),
)

DATASETS_BY_NAME = {item.name: item for item in DATASETS}
DATASET_NAMES = tuple(item.name for item in DATASETS)
SCOPED_DATASETS = frozenset(item.name for item in DATASETS if item.scoped)


def row_key_for(dataset: Dataset, row: dict, index: int) -> str:
    """生成稳定的行主键；缺少主键字段时退回行序号，保持导入顺序。"""
    if not dataset.key_fields:
        return f"#{index}"
    parts = [str(row.get(field) or "").strip() for field in dataset.key_fields]
    if not any(parts):
        return f"#{index}"
    return "|".join(parts)
