# -*- coding: utf-8 -*-
"""关键指标模块（V8）的按需拉取与写回接口。

与 V6 底单的两点不同，都是 2026-09-16 定的：

* **按需拉取**（决策 1）：这些台账不进 ``window.__DATA__``，进哪个项目的哪个
  专项才取哪一块。所以每个读接口都必须带 ``code``。
* **直接写基线**（决策 2）：不走 ``board_row_edits`` 覆盖层，直接写
  ``board_dataset_rows.payload``，但逐次写 ``board_row_history`` 留痕。

权限沿用现有权限位（决策 3）：读要任一查看权限，写要「填报任务 / 问题」。
可见范围一律由服务端从会话认定，前端送什么都不参与判定。
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from api.deps import board_identity, require_grant, require_permission
from auth.permissions import PERM_EDIT_EXPORT
from data import alerts as alert_rules
from data import km
from data.visibility import filter_km_pairs, km_code_allowed, visible_km_codes
from db import engine


router = APIRouter()
LOGGER = logging.getLogger(__name__)

MAX_TEXT = 4000
MAX_ROWS_PER_MODULE = 500


class KmRowBody(BaseModel):
    """新增 / 修改一行台账。``values`` 只接受该模块定义过的字段。"""

    model_config = ConfigDict(populate_by_name=True)

    code: str = Field(min_length=1, max_length=64)
    values: dict = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# 共用：算出当前登录人在关键指标里的可见代码集合
# ---------------------------------------------------------------------------
def _scope_for(request: Request):
    """返回 (principal, grant, identity, allowed_codes, 可见项目行)。"""
    principal, grant = require_grant(request)
    identity = board_identity(principal, grant)
    projects = [
        row for _key, row in
        engine.fetch_dataset_rows_with_keys(("projects",)).get("projects", [])
    ]
    allowed = visible_km_codes(projects, identity.scope, identity.department, identity.person)
    return principal, grant, identity, allowed, projects


def _module_or_422(key: str) -> km.Module:
    module = km.module_or_none(key)
    if module is None:
        raise HTTPException(status_code=404, detail=f"未知专项：{key}")
    return module


def _require_enabled(module: km.Module) -> None:
    if not module.enabled:
        raise HTTPException(
            status_code=409,
            detail=f"「{module.title}」的字段口径尚未确认，本期不开放填报。",
        )


def _require_code_visible(code: str, allowed) -> None:
    if not km_code_allowed(code, allowed):
        # 不区分「项目不存在」与「你看不到」，否则可以用它探测项目清单。
        raise HTTPException(status_code=404, detail="项目不存在或不在可见范围内。")


def _clean_values(module: km.Module, values: dict) -> dict:
    """只保留该模块定义过的字段，并做长度与取值校验。"""
    known = km.field_keys(module)
    unknown = set(values) - known
    if unknown:
        raise HTTPException(status_code=422, detail="未知字段：" + "、".join(sorted(unknown)))
    cleaned: dict = {}
    for f in module.fields:
        if f.key not in values:
            continue
        raw = values[f.key]
        if f.kind == "chain":
            # 每一步各存自己的完成日期（空串=未完成）。只有步数算不出"这一步停了多久"，
            # 预警要的是日期，所以链上是定长的日期数组而不是一个计数。
            chain = km.normalize_chain(raw, len(module.chain))
            for index, day in enumerate(chain):
                if day and alert_rules.parse_date(day) is None:
                    raise HTTPException(
                        status_code=422,
                        detail=f"采购进度第 {index + 1} 步「{module.chain[index]}」的完成日期必须是 YYYY-MM-DD",
                    )
            cleaned[f.key] = chain
            continue
        if f.kind == "attach":
            # 附件上传能力 P2 交付，这里只接受空列表占位，避免前端先写进脏数据。
            if raw:
                raise HTTPException(status_code=501, detail="附件上传将在 P2 提供。")
            cleaned[f.key] = []
            continue
        text = "" if raw is None else str(raw).strip()
        if len(text) > MAX_TEXT:
            raise HTTPException(status_code=422, detail=f"{f.label} 超长")
        if f.kind == "num" and text:
            try:
                float(text)
            except ValueError:
                raise HTTPException(status_code=422, detail=f"{f.label} 必须是数字")
        if f.kind == "enum" and text and text not in f.options:
            raise HTTPException(
                status_code=422,
                detail=f"{f.label} 只能是：" + " / ".join(f.options),
            )
        if f.kind == "date" and text and alert_rules.parse_date(text) is None:
            raise HTTPException(status_code=422, detail=f"{f.label} 必须是 YYYY-MM-DD")
        if f.kind == "month" and text and alert_rules.parse_month(text) is None:
            raise HTTPException(status_code=422, detail=f"{f.label} 必须是 YYYY-MM")
        cleaned[f.key] = text
    return cleaned


def _check_required(module: km.Module, row: dict) -> None:
    missing = [f.label for f in module.fields if f.required and not row.get(f.key)]
    if missing:
        raise HTTPException(status_code=422, detail="必填项未填：" + "、".join(missing))


# ---------------------------------------------------------------------------
# 读
# ---------------------------------------------------------------------------
@router.get("/api/km/meta")
def km_meta(request: Request):
    """模块定义与可见项目清单。前端据此画专项矩阵与详情表单。"""
    _principal, grant, identity, allowed, projects = _scope_for(request)
    by_code = {str(row.get("code")): row for row in projects if row.get("code")}

    visible_parents = [
        code for code in by_code
        if allowed is None or code in allowed
    ]
    entries = []
    for parent in visible_parents:
        for code in km.PROJECT_SPLITS.get(parent, (parent,)):
            row = by_code[parent]
            entries.append({
                "code": code,
                # AB300 等名称口径未确认的项目只显示代码，不显示主数据里的名称。
                "name": "" if code in km.NAME_SUPPRESSED else str(row.get("name") or ""),
                "dept": str(row.get("dept") or ""),
                "owner": str(row.get("owner") or ""),
                "parent": parent if parent != code else "",
            })
    entries.sort(key=lambda item: item["code"])

    counts = engine.km_row_counts(
        [m.dataset for m in km.MODULES],
        None if allowed is None else sorted(allowed),
    )
    return {
        "modules": [km.module_meta(m) for m in km.MODULES],
        "projects": entries,
        "counts": {m.key: counts.get(m.dataset, 0) for m in km.MODULES},
        "scope": identity.scope,
        "canEdit": grant.has(PERM_EDIT_EXPORT),
    }


@router.get("/api/km/{module_key}")
def km_rows(request: Request, module_key: str, code: str = ""):
    """一个项目、一个专项的台账行。``code`` 必填——这是按需拉取的关键。"""
    module = _module_or_422(module_key)
    _principal, _grant, _identity, allowed, _projects = _scope_for(request)
    code = str(code or "").strip()
    if not code:
        raise HTTPException(status_code=422, detail="需要指定项目代码。")
    _require_code_visible(code, allowed)

    pairs = engine.fetch_km_rows((module.dataset,), (code,)).get(module.dataset, [])
    pairs = filter_km_pairs({module.dataset: pairs}, allowed)[module.dataset]
    return {
        "module": km.module_meta(module),
        "code": code,
        "rows": [dict(row, rowKey=key) for key, row in pairs[:MAX_ROWS_PER_MODULE]],
    }


@router.get("/api/alerts")
def api_alerts(request: Request):
    """到期预警清单，按当前登录人的可见范围计算。"""
    _principal, _grant, _identity, allowed, _projects = _scope_for(request)
    datasets = [m.dataset for m in km.MODULES if m.key in alert_rules.RULES]
    grouped = engine.fetch_km_rows(datasets, None if allowed is None else sorted(allowed))
    grouped = filter_km_pairs(grouped, allowed)
    items = alert_rules.build_alerts(grouped)
    return {"alerts": items, "counts": alert_rules.counts(items)}


# ---------------------------------------------------------------------------
# 写
# ---------------------------------------------------------------------------
@router.post("/api/km/{module_key}")
def km_create(request: Request, module_key: str, body: KmRowBody):
    module = _module_or_422(module_key)
    _require_enabled(module)
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    _p, _g, _identity, allowed, _projects = _scope_for(request)
    code = body.code.strip()
    _require_code_visible(code, allowed)

    row = _clean_values(module, body.values)
    row["code"] = code
    km.sync_gate_field(module, row)
    _check_required(module, row)
    row_key = km.new_row_key()
    try:
        engine.save_km_row(module.dataset, row_key, row,
                           actor=principal.user_id, actor_name=grant.display_name)
    except Exception as exc:
        LOGGER.error("km_create_failed dataset=%s error_type=%s",
                     module.dataset, type(exc).__name__)
        raise HTTPException(status_code=503, detail="新增失败，请稍后重试。") from exc
    return {"rowKey": row_key, "row": dict(row, rowKey=row_key)}


@router.patch("/api/km/{module_key}/{row_key}")
def km_update(request: Request, module_key: str, row_key: str, body: KmRowBody):
    """整行覆盖式更新：前端把改过的整行送回来，服务端按字段定义清洗后落库。"""
    module = _module_or_422(module_key)
    _require_enabled(module)
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    _p, _g, _identity, allowed, _projects = _scope_for(request)

    existing = engine.fetch_km_row(module.dataset, row_key)
    if existing is None:
        raise HTTPException(status_code=404, detail="该行不存在。")
    # 既要看得到原来那行所属的项目，也不能把行搬到看不见的项目名下。
    _require_code_visible(str(existing.get("code") or ""), allowed)
    code = body.code.strip()
    _require_code_visible(code, allowed)

    row = dict(existing)
    row.update(_clean_values(module, body.values))
    row["code"] = code
    km.sync_gate_field(module, row)
    _check_required(module, row)
    try:
        engine.save_km_row(module.dataset, row_key, row,
                           actor=principal.user_id, actor_name=grant.display_name)
    except Exception as exc:
        LOGGER.error("km_update_failed dataset=%s error_type=%s",
                     module.dataset, type(exc).__name__)
        raise HTTPException(status_code=503, detail="保存失败，请稍后重试。") from exc
    return {"rowKey": row_key, "row": dict(row, rowKey=row_key)}


@router.delete("/api/km/{module_key}/{row_key}")
def km_delete(request: Request, module_key: str, row_key: str):
    module = _module_or_422(module_key)
    _require_enabled(module)
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    _p, _g, _identity, allowed, _projects = _scope_for(request)

    existing = engine.fetch_km_row(module.dataset, row_key)
    if existing is None:
        raise HTTPException(status_code=404, detail="该行不存在。")
    _require_code_visible(str(existing.get("code") or ""), allowed)
    try:
        removed = engine.delete_km_row(module.dataset, row_key,
                                       actor=principal.user_id, actor_name=grant.display_name)
    except Exception as exc:
        LOGGER.error("km_delete_failed dataset=%s error_type=%s",
                     module.dataset, type(exc).__name__)
        raise HTTPException(status_code=503, detail="删除失败，请稍后重试。") from exc
    return {"deleted": bool(removed)}
