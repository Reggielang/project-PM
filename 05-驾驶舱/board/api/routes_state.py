# -*- coding: utf-8 -*-
"""bridge.js 的写回接口。

每个接口独立校验权限位，不依赖前端按钮是否可见。编辑一律按行提交——
整表覆盖会让并发编辑的人互相抹掉对方刚写入的其它行。
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import logging
import uuid
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from api.deps import (board_identity, check_dataset_page, check_dataset_write, check_page, require_grant,
                      require_permission)
from auth.page_access import DIRECTIVE_PAGES
from auth.permissions import (
    PERM_DIRECT,
    PERM_EXPORT_MONTHLY,
    PERM_EDIT_EXPORT,
    SCOPE_ALL,
)
from data.datasets import (
    GoalCompletionError,
    require_goal_completion,
    DATASET_NAMES,
    DATASETS_BY_NAME,
    META_DATASET,
    ROLE_LOCKED_FIELDS,
    ROLE_LOCKED_REASON,
    creatable_fields_for,
    editable_fields_for,
    patch_errors,
    row_key_for,
)
from data import projects as project_rules
from data import spreadsheet
from data.payload import EDITABLE_DATASETS, build_board_payload
from data import issue_departments, spend, staff_efficiency
from db import engine
from errors import FinanceInputError


router = APIRouter()
LOGGER = logging.getLogger(__name__)

SHARED_DIRECTIVES = "directives"


class RowEdit(BaseModel):
    financeVersion: int | None = Field(default=None,ge=0)
    model_config = ConfigDict(populate_by_name=True)

    dataset: str = Field(min_length=1, max_length=32)
    row_key: str = Field(alias="rowKey", min_length=1, max_length=191)
    patch: dict | None = None
    # 提交时带上「我读到这一行时它是第几版」。不带就退回旧的后写覆盖行为。
    version: int | None = Field(default=None, ge=1)


class RowEditBatch(BaseModel):
    year: int | None = Field(default=None, ge=2000, le=2100)
    model_config = ConfigDict(populate_by_name=True)

    changes: list[RowEdit] = Field(default_factory=list, max_length=500)
    # 网格页点「保存」之后，全站都得跟着变：改一笔月度投入会连带项目的年度支出、
    # 成本页顶上的 KPI、年度目标的达成汇总。带上它就在同一个响应里把重算后的
    # 整份 payload 返回，前端整体换掉内存里那份，省一次往返也不会漏掉哪一项。
    with_payload: bool = Field(default=False, alias="withPayload")


class NewRow(BaseModel):
    year: int | None = Field(default=None, ge=2000, le=2100)
    dataset: str = Field(min_length=1, max_length=32)
    payload: dict


class UserState(BaseModel):
    state: dict


class LogEntries(BaseModel):
    entries: list[dict] = Field(default_factory=list, max_length=200)


class SharedPayload(BaseModel):
    payload: list | dict


class DatasetRows(BaseModel):
    year: int | None = Field(default=None, ge=2000, le=2100)
    model_config = ConfigDict(populate_by_name=True)

    rows: list[dict] = Field(default_factory=list, max_length=20000)
    # 导入的原始 CSV 原文与文件名，用于留档；桥接层能拿到就一并送来。
    source_text: str | None = Field(default=None, alias="sourceText", max_length=12_000_000)
    filename: str | None = Field(default=None, max_length=255)
    # 调用方读到这张底单时的指纹。对不上说明期间有人改过，拒绝覆盖（见 engine.replace_dataset）。
    base_token: str | None = Field(default=None, alias="baseToken", max_length=64)


class XlsxUpload(BaseModel):
    """一份待解析的 .xlsx。内容按 base64 走 JSON，不用 multipart。

    走 multipart 要装 python-multipart，为一个接口加一条部署依赖不划算；
    这份文件是人手填的月度表，十几到几百 KB，base64 撑得住。
    """

    model_config = ConfigDict(populate_by_name=True)

    filename: str = Field(default="", max_length=255)
    # base64 比原文大 1/3，按原文 6MB 留口子。
    content_b64: str = Field(alias="contentB64", min_length=1, max_length=8_000_000)
    sheet: str | None = Field(default=None, max_length=64)


class FileArchive(BaseModel):
    """一次导出的留档请求。"""

    model_config = ConfigDict(populate_by_name=True)

    category: str = Field(default="dataset", max_length=16)
    dataset: str | None = Field(default=None, max_length=64)
    filename: str = Field(min_length=1, max_length=255)
    content: str = Field(max_length=12_000_000)


def _check_dataset(name: str, editable_only: bool = False) -> None:
    if name not in DATASET_NAMES:
        raise HTTPException(status_code=422, detail=f"未知底单：{name}")
    if editable_only and name not in EDITABLE_DATASETS:
        raise HTTPException(status_code=422, detail=f"底单 {name} 不支持行编辑。")


def _writable(principal, grant, year=None) -> dict:
    """当前登录人可以写哪些行。

    直接复用 ``build_board_payload()``——它算的就是页面下发的那份可见集合，
    所以「看得见」与「改得了」永远是同一个判定，不会各算各的。
    """
    identity = board_identity(principal, grant)
    try:
        if grant.issue_categories is None and not grant.issue_all_projects:
            payload = build_board_payload(identity.scope, identity.department, identity.person,
                                          grant.allowed_datasets, **({"year":year} if year else {}))
        else:
            payload = build_board_payload(identity.scope, identity.department, identity.person,
                                          grant.allowed_datasets,
                                          issue_categories=grant.issue_categories,
                                          issue_all_projects=grant.issue_all_projects, **({"year":year} if year else {}))
    except Exception as exc:  # noqa: BLE001 - 读不到可见集合时必须拒绝，不能放行
        LOGGER.error("board_scope_unavailable error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="暂时无法确认你的可见范围，请稍后重试。") from exc
    return {
        "rowKeys": {name: set(keys) for name, keys in payload["rowKeys"].items()},
        "staffRows": {name: dict(zip(payload["rowKeys"].get(name, []), payload["data"].get(name, [])))
                      for name in staff_efficiency.DATASETS},
        "staffVersions": {name: dict(zip(payload["rowKeys"].get(name, []), payload.get("rowVersions", {}).get(name, [])))
                          for name in staff_efficiency.DATASETS},
        "itRows": dict(zip(payload["rowKeys"].get("it_projects", []),
                           payload["data"].get("it_projects", []))),
        "engineeringVersions": dict(zip(payload["rowKeys"].get("engineering_worklist", []),
                                         payload.get("rowVersions", {}).get("engineering_worklist", []))),
        "itVersions": dict(zip(payload["rowKeys"].get("it_projects", []),
                               payload.get("rowVersions", {}).get("it_projects", []))),
        "codes": {str(row.get("code")) for row in payload["data"].get("projects", []) if row.get("code")},
    }


def _check_fields(dataset: str, patch: dict | None, creating: bool = False,
                  with_locked: bool = True, previous: dict | None = None) -> None:
    """只接受该底单的表单真的会写的字段。

    不设白名单就等于开放任意写：实测可以塞进不存在的字段名、把 totB 写成字符串、
    甚至改掉 projects 的 code —— 而 code 是 row_key 的来源，改了覆盖层就和底单行对不上，
    这条编辑下次加载直接消失。dept 更要命，它决定谁能看见这条记录。

    ``with_locked`` 是按角色开的那几列（项目优先度），由调用方传 ``grant.can_edit_priority``。
    不传就是放行——这个默认值只给不涉及锁定列的调用方省事，业务路径必须显式传。
    """
    if not patch:
        return
    # 先单独挡按角色锁的那几列。混进下面的「不接受这些字段」里报的话，人看到的是
    # 「底单 projects 不接受 prio」——而它明明是这张底单的列，只是不该由你来改。
    if not with_locked:
        locked = set(patch) & ROLE_LOCKED_FIELDS.get(dataset, frozenset())
        if locked:
            raise HTTPException(status_code=403, detail=ROLE_LOCKED_REASON.get(
                dataset, f"底单 {dataset} 的这几列只有管理员能改。"))
    # 建行时接受的列由注册表算：可写 ∪ 主键 ∪ 建行专用。主键在建行时必须能写
    # （新项目的 code 就是它的 row_key），建完才锁死；建行专用列同理。
    allowed = (creatable_fields_for(dataset, with_locked=with_locked) if creating
               else editable_fields_for(dataset, with_locked=with_locked))
    unknown = sorted(set(patch) - allowed)
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"底单 {dataset} 不接受这些字段：{'、'.join(unknown)}",
        )
    # 字段名对了还要看值。白名单管不到值：实测能把本月投入写成 "abc"、
    # 完成进度写成 9999、实际完成日写成「随便填」，全部静默落库。
    bad = patch_errors(dataset, patch, previous=previous)
    if bad:
        detail = "；".join(f"{field} {reason}" for field, reason in sorted(bad.items()))
        raise HTTPException(status_code=422, detail=f"这些值填得不对：{detail}")


def _check_issue_departments(patches: list[dict]) -> None:
    requested = [patch for patch in patches if patch.get("respDept")]
    if not requested:
        return
    catalog = issue_departments.directory(engine.fetch_shared_state(issue_departments.SNAPSHOT_KEY))
    paths = {"-".join(parts) for parts in catalog["paths"]}
    if not paths:
        raise HTTPException(status_code=503, detail="暂无钉钉部门，请联系门户管理员同步通讯录。")
    for patch in requested:
        selected = []
        for item in patch["respDept"].split("、"):
            name = item.strip()
            path = name if name in paths else catalog["aliases"].get(name)
            if not path:
                raise HTTPException(status_code=422, detail="责任部门未匹配或存在同名，请从钉钉部门树重新选择。")
            if path not in selected:
                selected.append(path)
        patch["respDept"] = "、".join(selected)
        _check_fields("issues", {"respDept": patch["respDept"]})


def _check_row_visible(dataset: str, row_key: str, scope: dict) -> None:
    """写之前确认这一行在自己的可见范围内。

    读有隔离、写没有，等于隔离没做：实测科室主任可以直接 POST 改写别的科室的项目。
    """
    if row_key not in scope["rowKeys"].get(dataset, set()):
        raise HTTPException(status_code=403, detail="这一行不在你的可见范围内，无法修改。")


def _check_goal_completion(dataset: str, row: dict) -> None:
    try:
        require_goal_completion(dataset, row)
    except GoalCompletionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _check_engineering_required(row: dict) -> None:
    if not str(row.get("workItem") or "").strip():
        raise HTTPException(status_code=422, detail="工程部工作清单必填：项目")


def _check_it_required(row: dict) -> None:
    for field in ("site", "projectName", "reportYm"):
        if not str(row.get(field) or "").strip():
            raise HTTPException(status_code=422, detail=f"IT工程必填：{field}")


def _check_code_visible(dataset: str, code, scope: dict) -> None:
    """问题 / 风险的 ``code`` 是「这条记录挂在哪个项目」的**引用**，表单里可改——
    可以留空（全所级事项，与 V6 的 fCode() 语义一致），但不能指向看不见的项目。

    只有 projects 跳过这条校验：它的 ``code`` 就是这一行自己的身份，新建项目时
    它本来就还不在任何人的可见集合里，拿可见集合去卡等于谁也建不了。

    goals / nodes / monthly 的 ``code`` 是复合主键的一半，但它指的仍然是**一个已经
    存在的项目**，该卡。原来这里写的是 ``"code" in key_fields``，把这三张表一并
    放行了——科室主任可以给别的科室的项目挂一个关键节点或年度目标，读侧的隔离
    在写侧漏了个口子。判定改成「code 是不是唯一的主键字段」。
    """
    if DATASETS_BY_NAME[dataset].key_fields == ("code",):
        return
    text = str(code or "").strip()
    if text and text not in scope["codes"]:
        raise HTTPException(status_code=403, detail=f"项目 {text} 不在你的可见范围内。")


@router.post("/api/edits")
def save_edits(request: Request, body: RowEditBatch):
    """提交行编辑；patch 为空表示撤销该行的修改。"""
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    scope = _writable(principal, grant, body.year) if body.year else _writable(principal, grant)
    for change in body.changes:
        _check_dataset(change.dataset, editable_only=True)
        check_dataset_write(grant, change.dataset)
        if change.dataset in staff_efficiency.DATASETS:
            if change.dataset == staff_efficiency.DEPTS and change.row_key == "__all__":
                raise HTTPException(status_code=403, detail="合计行承接情况不可修改。")
            if change.dataset == staff_efficiency.DEPTS and not staff_efficiency.can_edit_capacity(grant.role, grant.scope):
                raise HTTPException(status_code=403, detail="承接情况仅管理员和本科室主任可修改。")
            _check_row_visible(change.dataset, change.row_key, scope)
            if change.version is None:
                raise HTTPException(status_code=422, detail="人效比编辑需携带行版本，请刷新后重试。")
            if change.version != scope["staffVersions"][change.dataset].get(change.row_key):
                raise HTTPException(status_code=409, detail="这一行已被其他人修改，请刷新后重试。")
            if not change.patch:
                raise HTTPException(status_code=422, detail="人效比底稿不能清空，请提交需要修改的字段。")
            _check_fields(change.dataset, change.patch, with_locked=grant.can_edit_priority,
                          previous=scope["staffRows"][change.dataset][change.row_key])
        if change.dataset == "engineering_worklist":
            if change.version is None:
                raise HTTPException(status_code=422, detail="工程部编辑需携带行版本，请刷新后重试。")
            if change.row_key in scope["engineeringVersions"] and change.version != scope["engineeringVersions"][change.row_key]:
                raise HTTPException(status_code=409, detail="这一行已被其他人修改，请刷新后重试。")
            if change.patch and "workItem" in change.patch:
                _check_engineering_required(change.patch)
        if change.dataset == "it_projects" and change.version is None:
            raise HTTPException(status_code=422, detail="IT工程编辑需携带行版本，请刷新后重试。")
        _check_row_visible(change.dataset, change.row_key, scope)
        if (change.dataset == "it_projects" and change.row_key in scope["itVersions"]
                and change.version != scope["itVersions"][change.row_key]):
            raise HTTPException(status_code=409, detail="这一行已被其他人修改，请刷新后重新填写。")
        _check_fields(change.dataset, change.patch, with_locked=grant.can_edit_priority,
                      previous=scope["itRows"].get(change.row_key) if change.dataset == "it_projects" else None)
        if (change.dataset == "issues" and grant.issue_categories is not None and
                change.patch and "cat" in change.patch and
                change.patch["cat"] not in grant.issue_categories):
            raise HTTPException(status_code=403, detail="不能将问题改为无权查看的类别。")
        if (change.dataset == "issues" and grant.issue_categories is not None and
                grant.scope != SCOPE_ALL and not grant.issue_all_projects and change.patch and
                "code" in change.patch and not str(change.patch["code"] or "").strip()):
            raise HTTPException(status_code=403, detail="当前问题类别权限要求关联本人可见项目。")
        if change.patch and "code" in change.patch:
            _check_code_visible(change.dataset, change.patch["code"], scope)
    _check_issue_departments([item.patch for item in body.changes if item.dataset == "issues" and item.patch])
    changes = [
        {"dataset": item.dataset, "rowKey": item.row_key, "patch": item.patch, "version": item.version,
         **({"year":body.year,"financeVersion":item.financeVersion} if body.year else {})}
        for item in body.changes
    ]
    try:
        engine.apply_row_edits(changes, actor=principal.user_id, actor_name=grant.display_name)
    except HTTPException:
        raise
    except GoalCompletionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except engine.RowVersionConflict as exc:
        # 冲突不是故障：告诉用户刷新后重来，比默默把别人的改动抹掉强。
        LOGGER.info("board_edit_conflict dataset=%s row=%s", exc.dataset, exc.row_key)
        raise HTTPException(
            status_code=409,
            detail="这一行在你打开之后已被其他人修改，请刷新页面后重新填写。",
        ) from exc
    except FinanceInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.error("board_edit_save_failed error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="编辑保存失败，请稍后重试。") from exc
    # 改了月度投入就得跟着重算项目支出——整表导入那条路是这么做的，网格逐行改
    # 也必须做，否则成本页的年度支出停在改动之前，和月度明细对不上。
    spend_result = _refresh_spend_if_needed({item["dataset"] for item in changes}, principal.user_id)
    result: dict = {"saved": len(changes), "spend": spend_result}
    if body.with_payload:
        # 必须重算一次，不能复用开头那份 scope 快照——那是写入**之前**的数据。
        identity = board_identity(principal, grant)
        allowed_datasets = grant.allowed_datasets
        if grant.issue_categories is None and not grant.issue_all_projects:
            result["payload"] = build_board_payload(
                identity.scope, identity.department, identity.person, allowed_datasets, **({"year":body.year} if body.year else {}))
        else:
            result["payload"] = build_board_payload(
                identity.scope, identity.department, identity.person,
                allowed_datasets, grant.issue_categories, grant.issue_all_projects, **({"year":body.year} if body.year else {}))
    return result


def _refresh_spend_if_needed(datasets: set[str], actor: str) -> dict | None:
    """改过月度投入就重算一次项目支出。失败只记日志，不回滚已写入的行。

    **只认 monthly**，不像整表导入那样连 projects 一起。导入 projects 要重算是因为
    项目集合换了一批，新项目得把月度底单里的钱挂上；而单行编辑改不动支出归属——
    code 不可写，recompute 只按它认项目。跟着重算的话，表单里手填的
    totS / yrS 会被月度口径当场顶掉（e2e 用例 2.1 实测），而且每改一个字段
    就要把 76 个项目 × 428 行月度全加一遍。
    """
    if "monthly" not in datasets:
        return None
    try:
        return refresh_project_spend(actor)
    except Exception as exc:  # noqa: BLE001 - 重算失败不该让已保存的编辑看起来失败
        LOGGER.error("board_spend_refresh_after_edit_failed error_type=%s", type(exc).__name__)
        return {"error": "项目支出重算失败，成本页的数字可能暂时偏旧。"}


@router.post("/api/rows")
def create_row(request: Request, body: NewRow):
    """新增一行底单（V6 的新增问题、批示转问题）。"""
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    _check_dataset(body.dataset, editable_only=True)
    check_dataset_write(grant, body.dataset)
    if body.dataset in staff_efficiency.DATASETS:
        raise HTTPException(status_code=422, detail="人效比为固定底稿，不能新增项目或科室。")
    _check_fields(body.dataset, body.payload, creating=True,
                  with_locked=grant.can_edit_priority)
    _check_goal_completion(body.dataset, body.payload)
    if body.dataset == "engineering_worklist":
        _check_engineering_required(body.payload)
        body.payload["id"] = uuid.uuid4().hex
    if body.dataset == "it_projects":
        _check_it_required(body.payload)
        body.payload["id"] = uuid.uuid4().hex
        body.payload["projectStatus"] = body.payload.get("projectStatus") or "正常"
    if (body.dataset == "issues" and grant.issue_categories is not None and
            body.payload.get("cat") not in grant.issue_categories):
        raise HTTPException(status_code=403, detail="不能新增无权查看类别的问题。")
    if (body.dataset == "issues" and grant.issue_categories is not None and
            grant.scope != SCOPE_ALL and not grant.issue_all_projects and
            not str(body.payload.get("code") or "").strip()):
        raise HTTPException(status_code=403, detail="当前问题类别权限要求关联本人可见项目。")
    # 新增行还没有 row_key 可校验，能卡的是它挂在哪个项目上。
    _check_code_visible(body.dataset, body.payload.get("code"), _writable(principal, grant))
    if body.dataset == "issues":
        _check_issue_departments([body.payload])
    dataset = DATASETS_BY_NAME[body.dataset]
    # 自然主键（如 projects.code）若存在就沿用，否则给一个不会与序号冲突的新键。
    if body.year and body.dataset=="goals":
        body.payload["year"]=body.year
    row_key = row_key_for(dataset, body.payload, -1)
    if row_key.startswith("#"):
        row_key = f"new-{uuid.uuid4().hex[:16]}"
    try:
        # 走 create_dataset_row 而不是 append_dataset_row：后者是裸 INSERT，撞唯一键
        # 只能兜成「请稍后重试」。这条路原本只有问题（主键是 new-<uuid>，永不撞）走，
        # 现在关键节点和年度目标的主键是**人填的**（项目代码|节点序号 / 项目代码|年度目标），
        # 重号是常事，必须报成「已经有这一行了」。
        # 它还顺带解决另一件事：唯一键不看 deleted_at，删掉 IF145|3 之后再建同一个，
        # 裸 INSERT 会永久撞键——这个序号就此不可用。create_dataset_row 会把它复活。
        created = engine.create_dataset_row(body.dataset, row_key, body.payload,
                                  actor=principal.user_id, actor_name=grant.display_name,
                                  **({"year":body.year} if body.dataset=="projects" and body.year else {}))
    except HTTPException:
        raise
    except engine.DuplicateRowKey as exc:
        raise HTTPException(
            status_code=409,
            detail=f"{row_key} 这一行已经存在了，换一个再试（同一个项目下的序号不能重复）。",
        ) from exc
    except FinanceInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.error("board_row_create_failed error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="新增失败，请稍后重试。") from exc
    spend_result = _refresh_spend_if_needed({body.dataset}, principal.user_id)
    return {"rowKey": created if body.year and body.dataset=="goals" and created else row_key, "spend": spend_result}


# 只有「能新增的」才谈得上删除：问题与风险是人在页面上建出来的，
# 项目与年度目标来自整表导入，要去掉就重新导一份底单。
# nodes 跟着「弹窗里能新增关键节点」一起加进来：能建不能删，误加的那一行就永远挂在
# 项目的时间轴上，只能靠改节点名遮盖——这正是 issues / risks 当初开删除的理由，
# 见下面 delete_row 的说明。其余底单的行来自整表导入，要去掉请重新导入。
# achieve 跟着「年度目标类型可维护」一起加进来：这张表的行从此是人建出来的，
# 误建一行就会在所有科室的达成明细里多出一行，只能靠改名遮盖——和 issues 当初
# 开删除是同一个理由。软删不级联，挂在它下面的年度目标行不受影响。
DELETABLE_DATASETS = ("issues", "risks", "nodes", "achieve", "it_projects", "engineering_worklist")


@router.delete("/api/rows/{dataset}/{row_key}")
def delete_row(request: Request, dataset: str, row_key: str, version: int | None = None, year: int | None = None):
    """标记删除一行。误增的一条问题原本永远去不掉，只能靠改描述遮盖。"""
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    _check_dataset(dataset, editable_only=True)
    check_dataset_write(grant, dataset)
    if dataset == "engineering_worklist" and version is None:
        raise HTTPException(status_code=422, detail="工程部删除需携带行版本，请刷新后重试。")
    if dataset == "it_projects" and version is None:
        raise HTTPException(status_code=422, detail="IT工程删除需携带行版本，请刷新后重试。")
    if dataset not in DELETABLE_DATASETS and not (dataset=="goals" and year and version):
        raise HTTPException(
            status_code=422,
            detail=f"底单 {dataset} 的行来自整表导入，要去掉请重新导入底单。",
        )
    _check_row_visible(dataset, row_key, _writable(principal, grant, year) if year else _writable(principal, grant))
    try:
        engine.soft_delete_row(dataset, row_key, actor=principal.user_id,
                               actor_name=grant.display_name, version=version, **({"year": year} if year else {}))
    except engine.RowVersionConflict as exc:
        raise HTTPException(
            status_code=409,
            detail="这一行在你打开之后已被其他人修改，请刷新页面后再确认删除。",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FinanceInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.error("board_row_delete_failed dataset=%s error_type=%s", dataset, type(exc).__name__)
        raise HTTPException(status_code=503, detail="删除失败，请稍后重试。") from exc
    LOGGER.info("board_row_deleted dataset=%s row=%s by=%s", dataset, row_key, principal.user_id)
    return {"deleted": row_key}


@router.put("/api/user-state")
def save_user_state(request: Request, body: UserState):
    """个人页面状态（页签/月份/筛选），按人隔离，无需额外权限。"""
    principal, _grant = require_grant(request)
    engine.save_user_state(principal.user_id, body.state)
    return {"status": "saved"}


@router.get("/api/engineering-worklist/{row_key}/history")
def engineering_worklist_history(request: Request, row_key: str, page: int = Query(default=1, ge=1)):
    _principal, grant = require_grant(request)
    check_dataset_page(grant, "engineering_worklist")
    result = engine.engineering_worklist_history(row_key, page)
    if result is None:
        raise HTTPException(status_code=404, detail="工程部工作项不存在。")
    return result


@router.get("/api/it-projects/{row_key}/history")
def it_project_history(request: Request, row_key: str, page: int = Query(default=1, ge=1)):
    _principal, grant = require_grant(request)
    check_dataset_page(grant, "it_projects")
    result = engine.it_project_history(row_key, page)
    if result is None:
        raise HTTPException(status_code=404, detail="IT项目不存在。")
    return result


@router.post("/api/log")
def append_log(request: Request, body: LogEntries):
    """追加操作日志；actor 以服务端会话为准，不信前端传来的身份。"""
    principal, _ = require_grant(request)
    written = engine.append_action_log(principal.user_id, body.entries)
    return {"saved": written}


def _check_directives_append_only(incoming) -> None:
    """批示存的是整个数组，一次 PUT 覆盖全部——发一个空数组就能把全所的批示历史清光。

    看板里批示只有两种动作：``ds.push(d)`` 下达新批示、``ds[i].fb = ...`` 回填反馈，
    **没有删除入口**。所以在服务端把这条业务规则钉死：只许变长、已有条目的
    「批示内容 + 日期」不许变。真要删只能走数据库，不该是一个 PUT 的副作用。
    """
    stored = engine.fetch_shared_state(SHARED_DIRECTIVES)
    if not isinstance(stored, list) or not stored:
        return
    if not isinstance(incoming, list) or len(incoming) < len(stored):
        raise HTTPException(status_code=409, detail="批示只能新增或回填反馈，不能删除已有记录。")
    for index, before in enumerate(stored):
        after = incoming[index]
        if not isinstance(after, dict) or not isinstance(before, dict):
            raise HTTPException(status_code=409, detail="批示记录格式不对，已拒绝写入。")
        for field in ("txt", "date"):
            if before.get(field) != after.get(field):
                raise HTTPException(
                    status_code=409,
                    detail=f"第 {index + 1} 条批示已被改动或顺序错乱，已拒绝写入。",
                )


@router.put("/api/shared/directives")
def save_directives(request: Request, body: SharedPayload):
    principal, grant = require_permission(request, PERM_DIRECT)
    if not DIRECTIVE_PAGES.intersection(grant.effective_pages):
        raise HTTPException(status_code=403, detail="当前人员不能访问批示页面。")
    _check_directives_append_only(body.payload)
    engine.save_shared_state(SHARED_DIRECTIVES, body.payload, updated_by=principal.user_id)
    return {"status": "saved"}


# 月度投入变了、或项目主数据换了（期初/立项预算在里面），项目的支出就得重算。
SPEND_SOURCES = ("monthly", "projects")


def refresh_project_spend(actor: str) -> dict:
    """锁内读取基数与全部月度行，在同一事务写回项目及全所金额。"""
    result = engine.refresh_finance(actor)
    if result["orphans"]:
        LOGGER.warning(
            "board_spend_orphan_codes year=%s count=%d amount=%s codes=%s",
            result["year"], len(result["orphans"]), result["orphanAmount"],
            ",".join(result["orphans"][:20]))
    return result


def _same_locked_value(incoming, stored) -> bool:
    """CSV 走一圈回来，空格子是 ''、库里是 None，这两者算同一个值。"""
    if incoming in (None, "") and stored in (None, ""):
        return True
    return incoming == stored


def _check_locked_fields_unchanged(dataset: str, prepared: list[tuple[str, dict]]) -> None:
    """整表导入**不过** ``_check_fields``，按角色锁的列必须在这儿再挡一次。

    2026-09-22 复查发现的洞：``PUT /api/datasets/{name}`` 是整行原样写入，只看
    「编辑/导出」这一位（库里 41 个人有）。界面上没有 projects 的整表导入按钮
    （``IMPORTABLE`` 只开了 monthly），但接口是敞开的，直接发一个请求就能绕过列权限
    把优先度改掉。

    做法是**逐行比对**而不是整次拒绝：非管理员照常「导出 → 改别的列 → 回导」，
    导出的优先度原样带回来，比对一致就放行；真动了才拦，并指出是哪几行哪几列。

    文件里**没有**这一列同样算改动——整表替换是先删后插，缺列的那次导入会把全表的
    优先度一起抹掉，而且不报错。
    """
    locked = ROLE_LOCKED_FIELDS.get(dataset) or frozenset()
    if not locked:
        return
    stored = dict(engine.fetch_dataset_rows_with_keys([dataset]).get(dataset, []))
    changed: list[str] = []
    for row_key, row in prepared:
        before = stored.get(row_key) or {}
        for field in sorted(locked):
            if not _same_locked_value(row.get(field), before.get(field)):
                changed.append(f"{row_key} 的 {field}")
                if len(changed) >= 6:
                    break
        if len(changed) >= 6:
            break
    if changed:
        raise HTTPException(
            status_code=403,
            detail=(ROLE_LOCKED_REASON.get(dataset, f"底单 {dataset} 的这几列只有管理员能改。") +
                    f"这份文件改动了：{'、'.join(changed)}（可能还有更多）。"
                    "如果你没打算改它，多半是文件里缺了这几列——整表导入会把缺的列清空。"),
        )


@router.post("/api/import/xlsx")
def parse_xlsx(request: Request, body: XlsxUpload):
    """.xlsx → CSV 文本，交回前端走它原来那条导入管线。

    为什么绕服务端一圈：浏览器自己解不了 xlsx，要么引一个前端库，要么在这儿转。
    转完回前端而不是直接落库，是为了**不另开一条导入路径**——表头匹配、底单类型
    判错的拦截、老格式（累计数当月投入）的拦截、按主键合并、留档，全在那条路上，
    另写一份等于把那些教训再踩一遍。
    """
    _principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    check_page(grant, "data")
    try:
        blob = base64.b64decode(body.content_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail="文件内容传坏了，请重新选一次。") from exc
    try:
        text, sheet = spreadsheet.xlsx_to_csv(blob, body.sheet)
    except spreadsheet.NotASpreadsheet as exc:
        # 这条最可能的成因是本机的加密软件（深信服 DLP）把文件加密了。
        # 报「表头不匹配」会把人往「选错底单类型」上引，真正的原因一个字都不提。
        raise HTTPException(
            status_code=422,
            detail=(f"{exc} 如果这个文件在 Excel 里打得开，多半是本机的加密软件"
                    "（DLP）加密了它：另存一份到桌面，或者先另存为 CSV 再导。"),
        ) from exc
    try:
        spreadsheet.check_size(text)
    except spreadsheet.ContentTooLarge as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"csv": text, "sheet": sheet, "rows": text.count("\n")}


def _import_engineering_worklist(principal, grant, body: DatasetRows):
    if not body.base_token:
        raise HTTPException(status_code=422, detail="工程部导入需携带底单指纹，请刷新后重试。")
    for row in body.rows:
        _check_fields("engineering_worklist", {k: v for k, v in row.items() if k != "id"},
                      creating=True, with_locked=grant.can_edit_priority)
    try:
        written = engine.merge_engineering_worklist(body.rows, principal.user_id, body.base_token, grant.display_name)
    except engine.DatasetChanged as exc:
        raise HTTPException(status_code=409, detail="底单已被其他人修改，请刷新后重新导入。") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.error("engineering_import_failed error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="快照或导入保存失败，本次没有写入，请稍后重试。") from exc
    file_id = None
    if body.source_text:
        try:
            file_id = _archive(kind="import", category="dataset", dataset="engineering_worklist",
                               filename=body.filename or "导入_工程部工作清单.csv", content=body.source_text,
                               row_count=written, principal=principal, grant=grant)
        except Exception as exc:
            LOGGER.error("engineering_import_archive_failed error_type=%s", type(exc).__name__)
    return {"dataset": "engineering_worklist", "rows": written, "fileId": file_id, "spend": None,
            "token": engine.dataset_tokens(("engineering_worklist",))["engineering_worklist"]}


@router.put("/api/datasets/{name}")
def replace_dataset(request: Request, name: str, body: DatasetRows):
    """整表导入：调用方明确要求替换整张底单，覆盖是预期行为。"""
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    _check_dataset(name)
    check_page(grant, "data")
    check_dataset_page(grant, name)
    if grant.role in {"IT部", "工程部"}:
        check_dataset_write(grant, name)
    if name in staff_efficiency.DATASETS:
        raise HTTPException(status_code=422, detail="人效比为固定底稿，不接受整表替换。")
    if name == "engineering_worklist":
        return _import_engineering_worklist(principal, grant, body)
    if name == "it_projects" and not body.base_token:
        raise HTTPException(status_code=422, detail="IT工程导入需携带底单指纹，请刷新后重试。")
    dataset = DATASETS_BY_NAME[name]
    # 整表导入是「先删后插」。发起人只看得见自己范围内的行，浏览器推上来的也只有那些——
    # 落库等于把看不见的那些一起删了，不报错、不留痕，只有等别人发现自己的填报没了。
    # 按项目范围过滤的底单一律要求「查看全部项目」；不过滤的（科室编制、人员名册）不受限。
    if (dataset.scoped and grant.scope != SCOPE_ALL) or (
            name == "issues" and grant.issue_categories is not None):
        raise HTTPException(
            status_code=403,
            detail=(f"整表导入会用这份文件替换整张「{name}」底单，而你只看得到其中一部分行——"
                    "导进去会把看不到的那些删掉。整表导入需要全部项目及全部问题类别权限；"
                    "只改自己范围内的行，请在底单详情页里逐行改。"),
        )
    stored_it = (dict(engine.fetch_dataset_rows_with_keys([name]).get(name, []))
                 if name == "it_projects" else {})
    if name == "it_projects" and engine.dataset_tokens([name])[name] != body.base_token:
        # 先报告旧文件的冲突，避免被“历史阶段已标准化”的值校验遮住。
        # replace_dataset 事务内仍会再次校验指纹，保证并发写入安全。
        raise HTTPException(status_code=409, detail="底单已被其他人修改，请刷新后重新导入。")
    prepared: list[tuple[str, dict]] = []
    seen: dict[str, int] = {}
    for index, row in enumerate(body.rows):
        _check_goal_completion(name, row)
        if name == "it_projects":
            row = dict(row)
            identifier = row.pop("id", None)
            if identifier:
                if not isinstance(identifier, str) or len(identifier) != 32:
                    raise HTTPException(status_code=422, detail="记录标识无效，请使用标准导出格式。")
                try:
                    identifier = uuid.UUID(hex=identifier).hex
                except ValueError as exc:
                    raise HTTPException(status_code=422, detail="记录标识无效。") from exc
            before = stored_it.get(identifier, {})
            _check_fields(name, row, creating=True, with_locked=grant.can_edit_priority, previous=before)
            _check_it_required(row)
            if "projectStatus" not in row:
                row["projectStatus"] = before.get("projectStatus") or "正常"
            row["id"] = identifier or uuid.uuid4().hex
        if name == "projects":
            # 底单里没有「团队」这一列，不在这里补，teamN 会一直停在上一轮的值。
            row = project_rules.with_team(row)
        key = row_key_for(dataset, row, index)
        if key in seen:
            if name == "it_projects":
                raise HTTPException(status_code=422, detail="IT工程文件包含重复记录标识。")
            seen[key] += 1
            key = f"{key}#{seen[key]}"
        else:
            seen[key] = 0
        prepared.append((key, row))
    if not grant.can_edit_priority:
        _check_locked_fields_unchanged(name, prepared)
    if name=="goals" and body.year:
        from db.years import import_goals
        from data.rd import check
        for _, row in prepared:
            check(set(row)<=set(creatable_fields_for("goals",with_locked=True)) | {"year","sourceId","ms","stage"}, "目标列无效")
        result=import_goals(body.year,body.rows,body.base_token,principal.user_id)
        file_id=None
        if body.source_text:
            try:
                file_id=_archive(kind="import",category="dataset",dataset=name,
                                 filename=f"{body.year}_"+(body.filename or "年度目标.csv"),
                                 content=body.source_text,row_count=result["written"],principal=principal,grant=grant)
            except Exception as exc:
                LOGGER.error("board_import_archive_failed dataset=goals error_type=%s",type(exc).__name__)
        return dict(dataset=name,rows=result["written"],snapshotVersion=result["snapshotVersion"],
                    fileId=file_id,token=result["token"],spend=None)
    # 整表导入不可逆：先把覆盖前的全量行留一份快照，否则误导入就没有回退路径。
    try:
        previous = [row for _key, row in engine.fetch_dataset_rows_with_keys().get(name, [])]
        if previous:
            snapshot = json.dumps(previous, ensure_ascii=False)
            digest = hashlib.sha256(snapshot.encode("utf-8")).hexdigest()
            # 反复导入同一份底单很常见（改一格重导一次），内容没变就不重复存快照。
            if engine.latest_snapshot_hash(name) != digest:
                engine.save_file(
                    "snapshot",
                    f"覆盖前快照_{name}.json",
                    dataset=name,
                    content_text=snapshot,
                    content_xlsx=None,
                    row_count=len(previous),
                    created_by=principal.user_id,
                    created_by_name=grant.display_name,
                    content_hash=digest,
                )
    except FinanceInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.error("board_import_snapshot_failed dataset=%s error_type=%s", name, type(exc).__name__)
        raise HTTPException(status_code=503, detail="无法保存覆盖前快照，已取消导入。") from exc

    try:
        written = engine.replace_dataset(
            name, prepared, updated_by=principal.user_id, expect_token=body.base_token,
            **({"year":body.year} if name=="projects" and body.year else {}))
    except HTTPException:
        raise
    except engine.DatasetChanged as exc:
        # 冲突不是故障：整表导入会把别人刚写的整张表抹掉，宁可让他重来一次。
        # actor 那列存的是钉钉 userId，不是姓名，摆给用户看既看不懂又是多余的信息，
        # 只报时间；要查是谁，日志里有 last_by。
        LOGGER.warning("board_import_conflict dataset=%s last_by=%s at=%s",
                       name, exc.actor_name, exc.changed_at)
        when = f"（最近一次改动在 {exc.changed_at}）" if exc.changed_at else ""
        raise HTTPException(
            status_code=409,
            detail=(f"这张底单在你打开页面之后已经被其他人改过{when}。"
                    "整表导入会把那些改动全部覆盖掉，所以这次没有写入。"
                    "请刷新页面看过最新内容之后再导一次。"),
        ) from exc
    except FinanceInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.error("board_dataset_replace_failed dataset=%s error_type=%s", name, type(exc).__name__)
        raise HTTPException(status_code=503, detail="导入失败，请稍后重试。") from exc
    spend_result = None
    if name in SPEND_SOURCES:
        # 加和失败不能让已经写进去的月度行没人算——报 503 让人重导一次，导入本身是幂等的。
        try:
            spend_result = refresh_project_spend(principal.user_id)
        except Exception as exc:
            LOGGER.error("board_spend_refresh_failed dataset=%s error_type=%s", name, type(exc).__name__)
            raise HTTPException(status_code=503, detail="底单已写入，但项目支出重算失败，请重新导入一次。") from exc
    file_id = None
    if body.source_text:
        # 留档失败不应让已经成功的导入报错，但要留下日志。
        try:
            file_id = _archive(
                kind="import",
                category="dataset",
                dataset=name,
                filename=body.filename or f"导入_{name}.csv",
                content=body.source_text,
                row_count=written,
                principal=principal,
                grant=grant,
            )
        except Exception as exc:
            LOGGER.error("board_import_archive_failed dataset=%s error_type=%s", name, type(exc).__name__)
    # 带上写完之后的新指纹：不回传的话，同一个页面连导两次，第二次会拿着导入前的旧指纹
    # 去比，撞上自己刚造成的变化——报一个「被别人改过」的假冲突。
    token = engine.dataset_tokens((name,)).get(name)
    return {"dataset": name, "rows": written, "fileId": file_id, "spend": spend_result,
            "token": token}


def _archive(*, kind, category, dataset, filename, content, row_count, principal, grant) -> int:
    """把一份导入/导出的原文存进留档表，CSV 另存一份 xlsx。"""
    spreadsheet.check_size(content)
    xlsx = None
    if spreadsheet.looks_like_csv(filename):
        try:
            xlsx = spreadsheet.csv_to_xlsx(content, title=dataset or category)
        except Exception as exc:
            # 转换失败不影响原文留档，原文才是可回溯的依据。
            LOGGER.warning("board_xlsx_convert_failed filename=%s error_type=%s", filename[:64], type(exc).__name__)
    return engine.save_file(
        kind,
        filename,
        dataset=dataset,
        content_text=content,
        content_xlsx=xlsx,
        row_count=row_count,
        created_by=principal.user_id,
        created_by_name=grant.display_name,
    )


@router.post("/api/files")
def archive_export(request: Request, body: FileArchive):
    """导出留档：内容由浏览器送来，服务端存原文并另存 xlsx。"""
    permission = PERM_EXPORT_MONTHLY if body.category == "report" else PERM_EDIT_EXPORT
    principal, grant = require_permission(request, permission)
    if grant.role == "工程部" and (body.category != "dataset" or body.dataset != "engineering_worklist"):
        raise HTTPException(status_code=403, detail="工程部仅可导出工程部工作清单。")
    if body.dataset == "engineering_worklist":
        if body.category != "dataset":
            raise HTTPException(status_code=403, detail="工程部清单须使用底单导出。")
        check_dataset_write(grant, body.dataset)
    elif grant.role == "IT部":
        if body.category != "dataset" or body.dataset not in {"issues", "it_projects"}:
            raise HTTPException(status_code=403, detail="IT部仅可导出问题闭环与IT工程底单。")
        check_dataset_write(grant, body.dataset)
    else:
        check_page(grant, None if body.category == "report" else "data")
    if body.dataset:
        check_dataset_page(grant, body.dataset)
        if body.dataset in staff_efficiency.DATASETS:
            raise HTTPException(status_code=422, detail="人效比暂不提供文件导出或留档入口。")
    try:
        file_id = _archive(
            kind="export",
            category=body.category,
            dataset=body.dataset,
            filename=body.filename,
            content=body.content,
            row_count=None,
            principal=principal,
            grant=grant,
        )
    except spreadsheet.ContentTooLarge as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.error("board_export_archive_failed error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="留档失败。") from exc
    return {"fileId": file_id}


@router.get("/api/files")
def list_archived_files(request: Request, limit: int = 100):
    """留档列表。没有「查看全部项目」权限的人只能看到自己的留档。"""
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    check_page(grant, "data")
    owner = None if grant.can_view_all else principal.user_id
    rows = engine.list_files(limit=max(1, min(int(limit), 500)), owner=owner,
                             it_access="it_projects" in grant.allowed_datasets,
                             engineering_access="engineering_worklist" in grant.allowed_datasets)
    return {
        "files": [
            {
                "id": row["id"],
                "kind": row["kind"],
                "dataset": row["dataset"],
                "filename": row["filename"],
                "rowCount": row["row_count"],
                "createdBy": row["created_by_name"],
                "createdAt": row["created_at"].isoformat() if row["created_at"] else None,
                "xlsxBytes": row["xlsx_bytes"],
            }
            for row in rows if row["dataset"] not in staff_efficiency.DATASETS
        ]
    }


@router.get("/api/files/{file_id}")
def download_archived_file(request: Request, file_id: int, fmt: str = "xlsx"):
    """下载一份留档。留档可能是全量底单，因此非全量可见的人只能取回自己的。"""
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    if not {"it_projects", "engineering_worklist"}.intersection(grant.allowed_datasets):
        check_page(grant, "data")
    owner = None if grant.can_view_all else principal.user_id
    record = engine.fetch_file(file_id, owner=owner,
                               it_access="it_projects" in grant.allowed_datasets,
                             engineering_access="engineering_worklist" in grant.allowed_datasets)
    if record is None:
        raise HTTPException(status_code=404, detail="留档不存在。")
    if record["dataset"] not in {"it_projects", "engineering_worklist"}:
        check_page(grant, "data")
    else:
        check_dataset_page(grant, record["dataset"])
    if record["dataset"] in staff_efficiency.DATASETS:
        raise HTTPException(status_code=403, detail="人效比来源文件不可通过通用留档下载。")
    name = record["filename"]
    if fmt == "xlsx" and record["content_xlsx"]:
        return Response(
            content=record["content_xlsx"],
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{quote(name.rsplit(".", 1)[0])}.xlsx"'},
        )
    return Response(
        content=(record["content_text"] or "").encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{quote(name)}"'},
    )
