# -*- coding: utf-8 -*-
"""项目主数据的新增与删除。

为什么单独一个文件、单独一个权限位：

* ``POST /api/rows`` 那条路挂的是「填报任务 / 问题」，科室主任与项目负责人都有。
  而**新建项目没有第二道防线**——``_check_row_visible`` 对还不存在的行无从校验，
  ``_check_code_visible`` 又因为 projects 的 code 是主键而直接跳过。挂在那个权限位
  上等于把「往全所项目池里塞行」开放给所有填报人。这里一律要「导入 / 导出底单」，
  与整表导入同级：反正持有该权限的人导一份单行 CSV 本来就能建项目，
  加这个入口不放大任何人的能力。
* 删项目要级联，跨 6 张底单加 14 张台账，和按行编辑不是一回事。

项目代码里有斜杠（``CR287/CA288``、``MT002-2/3``），所以代码走查询参数不走路径段——
放进路径里，``%2F`` 会在路由之前被还原成分隔符，这两个项目永远命不中。
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from api.deps import board_identity, check_dataset_page, check_dataset_write, require_permission
from api.routes_state import refresh_project_spend
from auth.permissions import PERM_EDIT_EXPORT
from data import projects as project_rules
from data.visibility import project_predicate
from db import engine
from errors import FinanceInputError


router = APIRouter()
LOGGER = logging.getLogger(__name__)

DATASET = "projects"


class NewProject(BaseModel):
    year: int | None = Field(default=None, ge=2000, le=2100)
    payload: dict = Field(default_factory=dict)


def _context(request: Request):
    """(principal, grant, identity, 全部项目行)。

    项目行读的是**全量**，不带可见范围过滤：算「这个子代码是不是另一个在管项目」
    必须看到全部项目，只看自己可见的那些会把别人科室的项目当成不存在，
    进而把它的底单一起删掉。可见范围另外单独判。
    """
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    check_dataset_page(grant, DATASET)
    identity = board_identity(principal, grant)
    try:
        rows = [row for _key, row in
                engine.fetch_dataset_rows_with_keys((DATASET,)).get(DATASET, [])]
    except Exception as exc:
        LOGGER.error("board_projects_read_failed error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="暂时读不到项目主数据，请稍后重试。") from exc
    return principal, grant, identity, rows


def _scope_note(identity) -> str:
    if identity.scope == "dept":
        return "牵头科室需包含「%s」" % (identity.department or "（未能识别你的科室）")
    if identity.scope == "own":
        return "负责人需包含「%s」" % (identity.person or "（未能识别你的身份）")
    return "需在你的可见范围内"


def _find_visible(code: str, rows: list[dict], identity) -> dict:
    """取出这个项目，并确认它在当前登录人的可见范围内。

    「不存在」与「你看不到」回同一个 404：分开报，这个接口就成了探测全所项目清单的工具。
    """
    keep = project_predicate(identity.scope, identity.department, identity.person)
    for row in rows:
        if str(row.get("code") or "").strip() == code:
            if not keep(row):
                break
            return row
    raise HTTPException(status_code=404, detail="项目不存在或不在你的可见范围内。")


def _code_param(code: str) -> str:
    text = str(code or "").strip()
    if not text:
        raise HTTPException(status_code=422, detail="需要指定项目代码。")
    return text


@router.post("/api/projects")
def create_project(request: Request, body: NewProject):
    """新建一个项目。代码撞车回 409，落不进可见范围回 422。"""
    principal, grant, identity, rows = _context(request)
    check_dataset_write(grant, DATASET)
    try:
        row = project_rules.clean_new_project(body.payload)
    except project_rules.ProjectInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    keep = project_predicate(identity.scope, identity.department, identity.person)
    if not keep(row):
        # 建一个自己都看不见的项目，建完就找不着了；对科室主任还意味着可以把行
        # 塞进别的科室。所以新项目必须落在自己的可见范围内。
        raise HTTPException(
            status_code=422,
            detail="新建的项目必须落在你的可见范围内：%s。" % _scope_note(identity),
        )

    try:
        engine.create_dataset_row(DATASET, row["code"], row,
                                  actor=principal.user_id, actor_name=grant.display_name,
                                  **({"year":body.year} if body.year else {}))
    except engine.DuplicateRowKey as exc:
        raise HTTPException(
            status_code=409,
            detail="项目代码 %s 已存在，换一个代码，或到项目总览里编辑那个项目。" % row["code"],
        ) from exc
    except FinanceInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.error("board_project_create_failed error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="新建项目失败，请稍后重试。") from exc

    LOGGER.info("board_project_created code=%s dept=%s by=%s",
                row["code"], row["dept"], principal.user_id)
    # 新代码可能正好接得上月度底单里原本挂不上的孤儿行（实测有 142 个这样的代码），
    # 接上了这个项目就该有支出、全所的 spendProj / nonProj 也要跟着挪。
    spend = _refresh_spend(principal.user_id, "create", row["code"])
    return {"code": row["code"], "row": row, "spend": spend}


@router.get("/api/projects/impact")
def project_impact(request: Request, code: str = Query(default="")):
    """删除预演：只读，告诉调用方会删掉什么、会留下什么。

    确认框上那句「将同时删除 N 条…」就靠它。没有具体数字的确认框等于没有确认框。
    """
    code = _code_param(code)
    _principal, _grant, identity, rows = _context(request)
    row = _find_visible(code, rows, identity)
    codes = project_rules.related_codes(code, [r.get("code") for r in rows])
    try:
        impact = engine.project_impact(code, codes)
    except Exception as exc:
        LOGGER.error("board_project_impact_failed code=%s error_type=%s", code, type(exc).__name__)
        raise HTTPException(status_code=503, detail="暂时算不出影响范围，请稍后重试。") from exc
    return {**impact, "name": str(row.get("name") or ""), "dept": str(row.get("dept") or "")}


@router.delete("/api/projects")
def delete_project(request: Request, code: str = Query(default="")):
    """删除一个项目，连同它名下的进度、目标、节点、问题、风险与关键指标台账。

    全部是软删：行留着、``deleted_at`` 置时间戳，每一行都往 ``board_row_history``
    补一条改动前快照。页面上不给回滚入口，但误删之后捞得回来。

    财务底单（cost / monthly）不动——那是财务的账，看板不替财务销账。
    """
    code = _code_param(code)
    principal, grant, identity, rows = _context(request)
    if not grant.can_admin_projects:
        # 「编辑/导出」这一位 41 个人都有，其中 28 个是项目负责人。级联删整条线
        # 不能挂在它上面——锁到角色，和系统日志同一个口径。
        raise HTTPException(
            status_code=403,
            detail="删除项目会连同它的进度计划、年度目标、关键节点、问题与风险一起移除，"
                   "只有管理员和 PMO 能做。要去掉这个项目，请找他们。",
        )
    row = _find_visible(code, rows, identity)
    codes = project_rules.related_codes(code, [r.get("code") for r in rows])
    try:
        outcome = engine.delete_project_cascade(
            code, codes, actor=principal.user_id, actor_name=grant.display_name)
    except FinanceInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.error("board_project_delete_failed code=%s error_type=%s", code, type(exc).__name__)
        raise HTTPException(status_code=503, detail="删除失败，请稍后重试。") from exc

    # 删项目是本系统影响面最大的单个动作，日志要能单独把它捞出来对账。
    LOGGER.warning(
        "board_project_deleted code=%s name=%s codes=%s by=%s rows=%s km=%s kept=%s",
        code, str(row.get("name") or "")[:40], ",".join(outcome["codes"]),
        principal.user_id, outcome["delete"], outcome["km"], outcome["keep"],
    )
    spend = _refresh_spend(principal.user_id, "delete", code)
    return {**outcome, "spend": spend}


def _refresh_spend(actor: str, action: str, code: str):
    """项目增删之后重算支出。算不出来不回滚——增删本身已经提交，且是幂等可重来的。"""
    try:
        return refresh_project_spend(actor)
    except Exception as exc:
        LOGGER.error("board_project_spend_refresh_failed action=%s code=%s error_type=%s",
                     action, code, type(exc).__name__)
        return None
