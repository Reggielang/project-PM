# -*- coding: utf-8 -*-
"""新增 / 删除项目的纯逻辑。

单独成文件是为了能脱库测。关联代码一旦展开错，删一个项目会顺手带走另一个在管
项目的底单——那是最难发现、也最难恢复的一类错，值得有自己的用例。
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from data.km import PROJECT_SPLITS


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
CASCADE_DATASETS = ("tasks", "goals", "nodes", "issues", "risks")

# 不跟着删的底单。财务底单是权威源，看板不替财务销账：删了它全所年度支出会跟着
# 变小，而下次财务导月度底单这些行又原样回来，期间的数字对不上财务账。留下的
# 孤儿行 refresh_project_spend() 本来就会报出来。
KEEP_DATASETS = ("cost", "monthly")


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
    row["team"] = [row["owner"]]
    row["teamN"] = 1
    row["totR"] = None
    # 年度预算还没填，按看板的口径归入机动预算（board.html saveProject 同一判断）。
    row["yrBelong"] = "其他预算(机动项目预算)"
    return row
