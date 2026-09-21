# -*- coding: utf-8 -*-
"""bridge.js 的写回接口。

每个接口独立校验权限位，不依赖前端按钮是否可见。编辑一律按行提交——
整表覆盖会让并发编辑的人互相抹掉对方刚写入的其它行。
"""
from __future__ import annotations

import hashlib
import json
import logging
import uuid
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from api.deps import board_identity, require_grant, require_permission
from auth.permissions import (
    PERM_DIRECT,
    PERM_EXPORT_MONTHLY,
    PERM_IMPORT_EXPORT,
    PERM_REPORT,
)
from data.datasets import (
    DATASET_NAMES,
    DATASETS_BY_NAME,
    EDITABLE_FIELDS,
    META_DATASET,
    patch_errors,
    row_key_for,
)
from data import projects as project_rules
from data import spreadsheet
from data.payload import EDITABLE_DATASETS, build_board_payload
from data import spend
from db import engine


router = APIRouter()
LOGGER = logging.getLogger(__name__)

SHARED_DIRECTIVES = "directives"


class RowEdit(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    dataset: str = Field(min_length=1, max_length=32)
    row_key: str = Field(alias="rowKey", min_length=1, max_length=191)
    patch: dict | None = None
    # 提交时带上「我读到这一行时它是第几版」。不带就退回旧的后写覆盖行为。
    version: int | None = Field(default=None, ge=1)


class RowEditBatch(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    changes: list[RowEdit] = Field(default_factory=list, max_length=500)
    # 网格页点「保存」之后，全站都得跟着变：改一笔月度投入会连带项目的年度支出、
    # 成本页顶上的 KPI、年度目标的达成汇总。带上它就在同一个响应里把重算后的
    # 整份 payload 返回，前端整体换掉内存里那份，省一次往返也不会漏掉哪一项。
    with_payload: bool = Field(default=False, alias="withPayload")


class NewRow(BaseModel):
    dataset: str = Field(min_length=1, max_length=32)
    payload: dict


class UserState(BaseModel):
    state: dict


class LogEntries(BaseModel):
    entries: list[dict] = Field(default_factory=list, max_length=200)


class SharedPayload(BaseModel):
    payload: list | dict


class DatasetRows(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    rows: list[dict] = Field(default_factory=list, max_length=20000)
    # 导入的原始 CSV 原文与文件名，用于留档；桥接层能拿到就一并送来。
    source_text: str | None = Field(default=None, alias="sourceText", max_length=12_000_000)
    filename: str | None = Field(default=None, max_length=255)
    # 调用方读到这张底单时的指纹。对不上说明期间有人改过，拒绝覆盖（见 engine.replace_dataset）。
    base_token: str | None = Field(default=None, alias="baseToken", max_length=64)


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


def _writable(principal, grant) -> dict:
    """当前登录人可以写哪些行。

    直接复用 ``build_board_payload()``——它算的就是页面下发的那份可见集合，
    所以「看得见」与「改得了」永远是同一个判定，不会各算各的。
    """
    identity = board_identity(principal, grant)
    try:
        payload = build_board_payload(identity.scope, identity.department, identity.person)
    except Exception as exc:  # noqa: BLE001 - 读不到可见集合时必须拒绝，不能放行
        LOGGER.error("board_scope_unavailable error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="暂时无法确认你的可见范围，请稍后重试。") from exc
    return {
        "rowKeys": {name: set(keys) for name, keys in payload["rowKeys"].items()},
        "codes": {str(row.get("code")) for row in payload["data"].get("projects", []) if row.get("code")},
    }


def _check_fields(dataset: str, patch: dict | None, creating: bool = False) -> None:
    """只接受该底单的表单真的会写的字段。

    不设白名单就等于开放任意写：实测可以塞进不存在的字段名、把 totB 写成字符串、
    甚至改掉 projects 的 code —— 而 code 是 row_key 的来源，改了覆盖层就和底单行对不上，
    这条编辑下次加载直接消失。dept 更要命，它决定谁能看见这条记录。
    """
    if not patch:
        return
    allowed = EDITABLE_FIELDS.get(dataset, frozenset())
    if creating:
        # 主键在建行时必须能写（新项目的 code 就是它的 row_key），建完才锁死。
        allowed = allowed | set(DATASETS_BY_NAME[dataset].key_fields)
    unknown = sorted(set(patch) - allowed)
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"底单 {dataset} 不接受这些字段：{'、'.join(unknown)}",
        )
    # 字段名对了还要看值。白名单管不到值：实测能把本月投入写成 "abc"、
    # 完成进度写成 9999、实际完成日写成「随便填」，全部静默落库。
    bad = patch_errors(dataset, patch)
    if bad:
        detail = "；".join(f"{field} {reason}" for field, reason in sorted(bad.items()))
        raise HTTPException(status_code=422, detail=f"这些值填得不对：{detail}")


def _check_row_visible(dataset: str, row_key: str, scope: dict) -> None:
    """写之前确认这一行在自己的可见范围内。

    读有隔离、写没有，等于隔离没做：实测科室主任可以直接 POST 改写别的科室的项目。
    """
    if row_key not in scope["rowKeys"].get(dataset, set()):
        raise HTTPException(status_code=403, detail="这一行不在你的可见范围内，无法修改。")


def _check_code_visible(dataset: str, code, scope: dict) -> None:
    """问题 / 风险的 ``code`` 是「这条记录挂在哪个项目」的**引用**，表单里可改——
    可以留空（全所级事项，与 V6 的 fCode() 语义一致），但不能指向看不见的项目。

    projects / goals 的 ``code`` 是它们自己的**主键**，不是引用，跳过这条校验：
    新建项目时它本来就还不在任何人的可见集合里。
    """
    if "code" in DATASETS_BY_NAME[dataset].key_fields:
        return
    text = str(code or "").strip()
    if text and text not in scope["codes"]:
        raise HTTPException(status_code=403, detail=f"项目 {text} 不在你的可见范围内。")


@router.post("/api/edits")
def save_edits(request: Request, body: RowEditBatch):
    """提交行编辑；patch 为空表示撤销该行的修改。"""
    principal, grant = require_permission(request, PERM_REPORT)
    scope = _writable(principal, grant)
    for change in body.changes:
        _check_dataset(change.dataset, editable_only=True)
        _check_row_visible(change.dataset, change.row_key, scope)
        _check_fields(change.dataset, change.patch)
        if change.patch and "code" in change.patch:
            _check_code_visible(change.dataset, change.patch["code"], scope)
    changes = [
        {"dataset": item.dataset, "rowKey": item.row_key, "patch": item.patch, "version": item.version}
        for item in body.changes
    ]
    try:
        engine.apply_row_edits(changes, actor=principal.user_id, actor_name=grant.display_name)
    except engine.RowVersionConflict as exc:
        # 冲突不是故障：告诉用户刷新后重来，比默默把别人的改动抹掉强。
        LOGGER.info("board_edit_conflict dataset=%s row=%s", exc.dataset, exc.row_key)
        raise HTTPException(
            status_code=409,
            detail="这一行在你打开之后已被其他人修改，请刷新页面后重新填写。",
        ) from exc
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
        result["payload"] = build_board_payload(
            identity.scope, identity.department, identity.person)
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
    principal, grant = require_permission(request, PERM_REPORT)
    _check_dataset(body.dataset, editable_only=True)
    _check_fields(body.dataset, body.payload, creating=True)
    # 新增行还没有 row_key 可校验，能卡的是它挂在哪个项目上。
    _check_code_visible(body.dataset, body.payload.get("code"), _writable(principal, grant))
    dataset = DATASETS_BY_NAME[body.dataset]
    # 自然主键（如 projects.code）若存在就沿用，否则给一个不会与序号冲突的新键。
    row_key = row_key_for(dataset, body.payload, -1)
    if row_key.startswith("#"):
        row_key = f"new-{uuid.uuid4().hex[:16]}"
    try:
        engine.append_dataset_row(body.dataset, row_key, body.payload, actor=principal.user_id)
    except Exception as exc:
        LOGGER.error("board_row_create_failed error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="新增失败，请稍后重试。") from exc
    spend_result = _refresh_spend_if_needed({body.dataset}, principal.user_id)
    return {"rowKey": row_key, "spend": spend_result}


# 只有「能新增的」才谈得上删除：问题与风险是人在页面上建出来的，
# 项目与年度目标来自整表导入，要去掉就重新导一份底单。
DELETABLE_DATASETS = ("issues", "risks")


@router.delete("/api/rows/{dataset}/{row_key}")
def delete_row(request: Request, dataset: str, row_key: str, version: int | None = None):
    """标记删除一行。误增的一条问题原本永远去不掉，只能靠改描述遮盖。"""
    principal, grant = require_permission(request, PERM_REPORT)
    _check_dataset(dataset, editable_only=True)
    if dataset not in DELETABLE_DATASETS:
        raise HTTPException(
            status_code=422,
            detail=f"底单 {dataset} 的行来自整表导入，要去掉请重新导入底单。",
        )
    _check_row_visible(dataset, row_key, _writable(principal, grant))
    try:
        engine.soft_delete_row(dataset, row_key, actor=principal.user_id,
                               actor_name=grant.display_name, version=version)
    except engine.RowVersionConflict as exc:
        raise HTTPException(
            status_code=409,
            detail="这一行在你打开之后已被其他人修改，请刷新页面后再确认删除。",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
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


@router.post("/api/log")
def append_log(request: Request, body: LogEntries):
    """追加操作日志；actor 以服务端会话为准，不信前端传来的身份。"""
    principal, _grant = require_grant(request)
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
    principal, _grant = require_permission(request, PERM_DIRECT)
    _check_directives_append_only(body.payload)
    engine.save_shared_state(SHARED_DIRECTIVES, body.payload, updated_by=principal.user_id)
    return {"status": "saved"}


# 月度投入变了、或项目主数据换了（期初/立项预算在里面），项目的支出就得重算。
SPEND_SOURCES = ("monthly", "projects")


def refresh_project_spend(actor: str) -> dict:
    """按月度投入重算项目的年度支出 / 项目累计支出，写回底单。

    读的是库里的原始行，不带任何可见范围过滤——加和必须看到全部月度行，
    否则一个科室主任导一次月度底单，别的科室的钱就被算没了。
    """
    rows = engine.fetch_dataset_rows_with_keys(SPEND_SOURCES)
    projects = [row for _key, row in rows.get("projects", [])]
    monthly = [row for _key, row in rows.get("monthly", [])]
    outcome = spend.recompute(projects, monthly)
    written = engine.merge_payload_fields("projects", outcome["updates"], actor)
    # 成本页顶上的「年度总预算 / 年度已使用」读的是 meta，不跟着项目行走，
    # 不一起重算的话同一行 KPI 里会有两个月份的数。
    engine.merge_payload_fields(META_DATASET, {META_DATASET: outcome["meta"]}, actor)
    report = outcome["report"]
    if report["orphans"]:
        # 这些钱挂不到任何项目上，不会出现在任何一张页面上。宁可吵也不能静默。
        LOGGER.warning(
            "board_spend_orphan_codes year=%s count=%d amount=%s codes=%s",
            outcome["year"], len(report["orphans"]), report["orphanAmount"],
            ",".join(report["orphans"][:20]),
        )
    return {"year": outcome["year"], "projects": written, "meta": outcome["meta"], **report}


@router.put("/api/datasets/{name}")
def replace_dataset(request: Request, name: str, body: DatasetRows):
    """整表导入：调用方明确要求替换整张底单，覆盖是预期行为。"""
    principal, grant = require_permission(request, PERM_IMPORT_EXPORT)
    _check_dataset(name)
    dataset = DATASETS_BY_NAME[name]
    prepared: list[tuple[str, dict]] = []
    seen: dict[str, int] = {}
    for index, row in enumerate(body.rows):
        if name == "projects":
            # 底单里没有「团队」这一列，不在这里补，teamN 会一直停在上一轮的值。
            row = project_rules.with_team(row)
        key = row_key_for(dataset, row, index)
        if key in seen:
            seen[key] += 1
            key = f"{key}#{seen[key]}"
        else:
            seen[key] = 0
        prepared.append((key, row))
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
    except Exception as exc:
        LOGGER.error("board_import_snapshot_failed dataset=%s error_type=%s", name, type(exc).__name__)
        raise HTTPException(status_code=503, detail="无法保存覆盖前快照，已取消导入。") from exc

    try:
        written = engine.replace_dataset(
            name, prepared, updated_by=principal.user_id, expect_token=body.base_token)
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
    permission = PERM_EXPORT_MONTHLY if body.category == "report" else PERM_IMPORT_EXPORT
    principal, grant = require_permission(request, permission)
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
    principal, grant = require_permission(request, PERM_IMPORT_EXPORT)
    owner = None if grant.can_view_all else principal.user_id
    rows = engine.list_files(limit=max(1, min(int(limit), 500)), owner=owner)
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
            for row in rows
        ]
    }


@router.get("/api/files/{file_id}")
def download_archived_file(request: Request, file_id: int, fmt: str = "xlsx"):
    """下载一份留档。留档可能是全量底单，因此非全量可见的人只能取回自己的。"""
    principal, grant = require_permission(request, PERM_IMPORT_EXPORT)
    owner = None if grant.can_view_all else principal.user_id
    record = engine.fetch_file(file_id, owner=owner)
    if record is None:
        raise HTTPException(status_code=404, detail="留档不存在。")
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
