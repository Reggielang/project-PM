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

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from api.deps import require_grant, require_permission
from auth.permissions import (
    PERM_CONFIG_AI,
    PERM_DIRECT,
    PERM_EXPORT_MONTHLY,
    PERM_IMPORT_EXPORT,
    PERM_REPORT,
)
from data.datasets import DATASET_NAMES, DATASETS_BY_NAME, row_key_for
from data import spreadsheet
from data.payload import EDITABLE_DATASETS
from db import engine


router = APIRouter()
LOGGER = logging.getLogger(__name__)

SHARED_DIRECTIVES = "directives"
SHARED_AI = "ai"


class RowEdit(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    dataset: str = Field(min_length=1, max_length=32)
    row_key: str = Field(alias="rowKey", min_length=1, max_length=191)
    patch: dict | None = None


class RowEditBatch(BaseModel):
    changes: list[RowEdit] = Field(default_factory=list, max_length=500)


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


@router.post("/api/edits")
def save_edits(request: Request, body: RowEditBatch):
    """提交行编辑；patch 为空表示撤销该行的修改。"""
    principal, grant = require_permission(request, PERM_REPORT)
    for change in body.changes:
        _check_dataset(change.dataset, editable_only=True)
    changes = [
        {"dataset": item.dataset, "rowKey": item.row_key, "patch": item.patch}
        for item in body.changes
    ]
    try:
        engine.apply_row_edits(changes, actor=principal.user_id, actor_name=grant.display_name)
    except Exception as exc:
        LOGGER.error("board_edit_save_failed error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="编辑保存失败，请稍后重试。") from exc
    return {"saved": len(changes)}


@router.post("/api/rows")
def create_row(request: Request, body: NewRow):
    """新增一行底单（V6 的新增问题、批示转问题）。"""
    principal, _grant = require_permission(request, PERM_REPORT)
    _check_dataset(body.dataset, editable_only=True)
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
    return {"rowKey": row_key}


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


@router.put("/api/shared/directives")
def save_directives(request: Request, body: SharedPayload):
    principal, _grant = require_permission(request, PERM_DIRECT)
    engine.save_shared_state(SHARED_DIRECTIVES, body.payload, updated_by=principal.user_id)
    return {"status": "saved"}


@router.put("/api/shared/ai")
def save_ai_config(request: Request, body: SharedPayload):
    principal, _grant = require_permission(request, PERM_CONFIG_AI)
    engine.save_shared_state(SHARED_AI, body.payload, updated_by=principal.user_id)
    return {"status": "saved"}


@router.put("/api/datasets/{name}")
def replace_dataset(request: Request, name: str, body: DatasetRows):
    """整表导入：调用方明确要求替换整张底单，覆盖是预期行为。"""
    principal, grant = require_permission(request, PERM_IMPORT_EXPORT)
    _check_dataset(name)
    dataset = DATASETS_BY_NAME[name]
    prepared: list[tuple[str, dict]] = []
    seen: dict[str, int] = {}
    for index, row in enumerate(body.rows):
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
        written = engine.replace_dataset(name, prepared, updated_by=principal.user_id)
    except Exception as exc:
        LOGGER.error("board_dataset_replace_failed dataset=%s error_type=%s", name, type(exc).__name__)
        raise HTTPException(status_code=503, detail="导入失败，请稍后重试。") from exc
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
    return {"dataset": name, "rows": written, "fileId": file_id}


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
