# -*- coding: utf-8 -*-
"""新增 / 删除项目的纯逻辑。

单独成文件是为了能脱库测。关联代码一旦展开错，删一个项目会顺手带走另一个在管
项目的底单——那是最难发现、也最难恢复的一类错，值得有自己的用例。
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from data.km import KM_DATASETS, PROJECT_SPLITS


# 新建时可填的字段。PROJ_FIELDS 有 22 项，建项目只收这 6 项：够把项目定位到
# 科室与负责人，其余的预算、人员、规格在项目总览里双击补——那条路径已经有字段
# 白名单、可见范围与行版本号三道校验，不必在建项目这里再走一遍。
CREATE_FIELDS = ("code", "name", "big", "dept", "owner", "stage")
REQUIRED_FIELDS = ("code", "name", "dept", "owner")

BIG_OPTIONS = ("", "制剂", "原料药")

# 项目代码同时是 row_key 和 URL 路径的一段，所以收紧到这个字符集。现有 76 个
# 代码里有 CR287/CA288、HY-0001-Plan A-X1 这种写法，斜杠、点、空格都得留着。
CODE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-./ ]{0,62}$")

MAX_TEXT = 120

# 删项目时跟着软删的底单：这几张表的 code 是「这一行属于哪个项目」。
CASCADE_DATASETS = ("tasks", "goals", "nodes", "issues", "risks", "deviation")

# 周度未更新提醒认这些项目业务数据。财务底单、组织数据和系统自动重算不在内。
UPDATE_TRACKED_DATASETS = frozenset(("projects",) + CASCADE_DATASETS) | KM_DATASETS

# 派生列：这些底单里的这些字段，唯一真源是项目主数据，它们只是导出时顺带带一份出来。
#
# 为什么要有这张表：改项目只写 projects 一张，不级联。2026-09-22 实测库里已经漂了 26 处——
# AV319 的项目名在年度目标里是「AV319-AVACINCAPTAD PEGOL SODIUM玻璃体内注射液」、
# 在项目主数据里是「VACINCAPTAD…」（被剥掉了 AV319-A 这串前缀，连首字母 A 一起吃掉了）；
# 另有 24 行的大类 / 子类是项目建好之后才补的，派生表里还停在空值上。
# 表现是同一个项目在两个页面上叫两个名字、按子类筛选时筛不出来。
#
# **这张表随首屏下发给前端**（routes_board 的 derivedFromProject），载入时归一一次，
# 所以页面、统计和导出看到的永远是项目主数据的当前值。前端不再自己抄一份清单——
# 抄了就会出现「后端加了一个字段、前端还是旧的三个」而且没人发现。
#
# 两个刻意的例外，加字段前先想清楚：
# * ``nodes.owner`` 是**节点**负责人，不是项目负责人。库里有「临床部」「张瑜（项目经理）」
#   这种值，按项目覆盖会抹掉真信息（实测 95 行会被改）。
# * ``dept`` 不跟。目标和风险可以跨科室（GO086-1 写「化学研究一室、二室」），
#   项目主数据只记牵头科室，覆盖过去等于把「二室也有份」这件事删了。
DERIVED_FROM_PROJECT: dict[str, tuple[str, ...]] = {
    "goals": ("owner", "name", "big", "sub"),
    "tasks": ("owner", "big", "sub"),
    "risks": ("owner",),
}


# 上游表里的项目代码 → 库里的项目代码。
#
# 立项管理部的优先顺序表、药物研究院的纠偏表，都按**单个品种**写代码；库里有几个
# 项目是合并在管的（CR287 与 CA288 合成一条 CR287/CA288，MT002-2 并进 MT002-2/3）。
# 不配别名的话，这些行在每次导入里都算「库里没有这个项目」被跳过，而报表上看不出
# 少了谁——只会觉得这几个项目「还没排序」「没做纠偏分析」。
#
# 只放**确实指同一个在管项目**的那几条，不做模糊匹配：猜错一条就是把 A 项目的
# 排名或纠偏措施挂到 B 项目上，页面上分辨不出来。
# 注意 MT002-3 库里**有**单独一个项目，走精确匹配，不在这张表里。
SOURCE_CODE_ALIASES = {
    "CR287": "CR287/CA288",
    "CA288": "CR287/CA288",
    "MT002-2": "MT002-2/3",
}

_PAREN = re.compile(r"（[^）]*）|\([^)]*\)")


def resolve_source_code(raw: str, known: set[str]) -> list[str]:
    """上游表里的一个代码 → 库里的 0~n 个项目代码。

    顺序要紧：**先整体精确匹配**。库里的 ``CR287/CA288`` 自己就带斜杠，
    先按斜杠拆的话会拆成两个都对不上的代码。
    一行覆盖两个项目的写法（``GO086（中美英加）/GO086-1（中英加）``）走拆分这一步。
    """
    text = str(raw or "").strip()
    if not text:
        return []
    if text in known:
        return [text]
    cleaned = _PAREN.sub("", text).strip()
    hits = [part.strip() for part in cleaned.split("/") if part.strip() in known]
    if hits:
        return hits
    aliased = SOURCE_CODE_ALIASES.get(text) or SOURCE_CODE_ALIASES.get(cleaned)
    return [aliased] if aliased and aliased in known else []

# 不跟着删的底单。财务底单是权威源，看板不替财务销账：删了它全所年度支出会跟着
# 变小，而下次财务导月度底单这些行又原样回来，期间的数字对不上财务账。留下的
# 孤儿行 refresh_project_spend() 本来就会报出来。
KEEP_DATASETS = ("cost", "monthly")


# 团队 = 负责人 + 工艺 + 质量 + 药理，去重保序。与 board.html 的 saveProject() 同一算法。
TEAM_SOURCES = ("tech", "qa", "pharm")

# 人员串的分隔符，与 saveProject() 里那条正则一致。
_PEOPLE_SPLIT = re.compile(r"[、,，;；]")


class ProjectInputError(ValueError):
    """建项目的入参不合格；调用方转成 422。"""


def related_codes(code: str, all_project_codes: Iterable[str]) -> set[str]:
    """删除 ``code`` 时，关联底单里还应当认领哪些代码。

    拆分项目在台账里按子代码记账——``CR287/CA288`` 的参比制剂与处方工艺台账挂在
    ``CA288`` 名下，只认主代码的话这些行会变成永远删不掉的孤儿。

    但**子代码自己也是一个在管项目时，绝不能认领**：主数据里 ``MT002-2/3`` 与
    ``MT002-3`` 是并存的两个项目（同名同科室同负责人），认领子代码会把后者的
    进度、年度目标、关键节点一起删掉。所以展开之后要减去其它在管项目的代码。
    """
    code = str(code or "").strip()
    if not code:
        return set()
    others = {str(item).strip() for item in all_project_codes} - {code}
    claimed = {code}
    for part in PROJECT_SPLITS.get(code, ()):
        part = str(part).strip()
        if part and part not in others:
            claimed.add(part)
    return claimed


def people_of(value: Any) -> list[str]:
    """人员字段归一成姓名列表。

    CSV 导入按看板的 ``LISTF`` 已经转成数组了，但手工构造或接口直传的行可能还是
    顿号串，两种都收。
    """
    if value is None or value == "":
        return []
    items = value if isinstance(value, list) else _PEOPLE_SPLIT.split(str(value))
    return [str(item).strip() for item in items if str(item).strip()]


def team_of(project: dict[str, Any]) -> list[str]:
    """项目团队：负责人打头，再依次是工艺、质量、药理，去重保序。"""
    names: list[str] = []
    for field in ("owner",) + TEAM_SOURCES:
        for name in people_of(project.get(field)):
            if name not in names:
                names.append(name)
    return names


def with_team(project: dict[str, Any]) -> dict[str, Any]:
    """补上 ``team`` / ``teamN``，返回新行。

    整表导入必须过这一道：项目主数据底单里根本没有「团队」这一列（``IMPMAP`` 的
    映射表里只有工艺 / 质量 / 药理），导入只更新了人员三列，``team`` 与 ``teamN``
    还是上一轮的值。页面上的表现是人员效率页的团队人数不跟着变——2026-09-18 实测
    76 个项目里 3 个对不上，HY-1024-F 的负责人刘慕华根本不在团队里、teamN 是 null。

    编辑那条路不用管，``saveProject()`` 保存时自己就重算了这两项。
    """
    team = team_of(project)
    return dict(project, team=team, teamN=len(team))


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def clean_new_project(payload: dict[str, Any]) -> dict[str, Any]:
    """校验并归一一行新项目，返回可直接落库的 payload。

    只认 :data:`CREATE_FIELDS`，多送的字段直接报错而不是静默丢弃——静默丢弃会让
    「我明明填了预算」这类问题查不出来。
    """
    if not isinstance(payload, dict):
        raise ProjectInputError("项目内容必须是一个对象。")
    unknown = sorted(set(payload) - set(CREATE_FIELDS))
    if unknown:
        raise ProjectInputError(
            "新建项目只接受这些字段：%s；不认识：%s"
            % ("、".join(CREATE_FIELDS), "、".join(unknown))
        )

    row = {field: _text(payload.get(field)) for field in CREATE_FIELDS}
    row["owner"] = "、".join(dict.fromkeys(people_of(row["owner"])))
    missing = [field for field in REQUIRED_FIELDS if not row[field]]
    if missing:
        labels = {"code": "项目代码", "name": "项目名称", "dept": "牵头科室", "owner": "负责人"}
        raise ProjectInputError("必填项未填：" + "、".join(labels[f] for f in missing))
    if not CODE_PATTERN.match(row["code"]):
        raise ProjectInputError(
            "项目代码只能用字母、数字与 - . / 空格，且以字母或数字开头（最多 63 个字符）。"
        )
    if row["big"] not in BIG_OPTIONS:
        raise ProjectInputError("项目大类只能是：制剂 / 原料药，或留空。")
    for field in ("name", "dept", "owner", "stage"):
        if len(row[field]) > MAX_TEXT:
            raise ProjectInputError("%s 超长（上限 %d 字）。" % (field, MAX_TEXT))

    # saveProject() 保存时会重算这几项，新建时一并给出，否则人员效率页与成本页
    # 会把这个项目当成「团队 0 人、预算口径未定」来算。
    row = with_team(row)
    # totR 不在这里置空了：它是现算指标，新建行上根本没有这一列，读取点按
    # totS / totB 算不出来就显示「无预算」。写一个 None 进去只是多一列死数据。
    # 年度预算还没填，按看板的口径归入机动预算（board.html saveProject 同一判断）。
    row["yrBelong"] = "其他预算(机动项目预算)"
    return row
