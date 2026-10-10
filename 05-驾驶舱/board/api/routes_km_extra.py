# -*- coding: utf-8 -*-
"""关键指标独立章节：处方、稳定性质量数据与 FDA 检查。"""
from __future__ import annotations

import base64
import binascii
from io import BytesIO

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from api.deps import require_permission
from api.routes_km import _require_code_visible, _scope_for
from auth.permissions import PERM_EDIT_EXPORT
from data import km_stability
from db import engine, km_specialty


router = APIRouter()
FDA_TYPES = ("PAI 批准前检查", "GMP 常规检查", "For-Cause 有因检查",
             "远程文件审查(RRA)", "预约会议/其他")
FDA_STATES = ("未收到通知", "已收到通知", "准备中", "检查进行中",
              "已完成待结论", "已收到 483", "已关闭")
IMPORT_HEADERS = ("试验条件", "批号", "指标", "单位", "时间点(月)", "数值", "标准下限", "标准上限")


class ValuesBody(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    values: dict = Field(default_factory=dict)


class PointsBody(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    items: list[dict] = Field(default_factory=list)


class ImportBody(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    content: str


def _visible(request, code):
    _p, _g, _i, allowed, _projects = _scope_for(request)
    _require_code_visible(code, allowed)


def _editable(request, code):
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    _visible(request, code)
    return principal, grant


def _text(value, label, maximum=4000):
    s = str(value or "").strip()
    if len(s) > maximum:
        raise HTTPException(status_code=422, detail=label + "超长")
    return s


def _numeric(value, label, required=False, *, places=6, integer_digits=12):
    try:
        result = km_stability.number(value)
    except ValueError:
        raise HTTPException(status_code=422, detail=label + "必须是有限数字") from None
    if required and result is None:
        raise HTTPException(status_code=422, detail=label + "不能为空")
    if result is None:
        return None
    normalized = result.normalize()
    if normalized.as_tuple().exponent < -places or abs(normalized) >= 10 ** integer_digits:
        raise HTTPException(status_code=422, detail=label + "超出可保存的数值范围或精度")
    return format(normalized, "f")


def _date(value, label):
    from data.alerts import parse_date
    s = _text(value, label, 10)
    if s and parse_date(s) is None:
        raise HTTPException(status_code=422, detail=label + "必须是 YYYY-MM-DD")
    return s


def _condition(code, row_key):
    row = engine.fetch_km_row("km_stability", row_key)
    if not row or row.get("code") != code:
        raise HTTPException(status_code=422, detail="稳定性条件不存在或不属于当前项目")
    return row


@router.get("/api/km-extra/formula")
def formula_read(request: Request, code: str):
    _visible(request, code)
    return km_specialty.fetch_formula(code)


@router.put("/api/km-extra/formula")
def formula_save(request: Request, body: ValuesBody):
    principal, grant = _editable(request, body.code)
    raw = body.values
    form_type = _text(raw.get("form_type"), "制剂类型", 16)
    if form_type and form_type not in ("简单制剂", "复杂制剂"):
        raise HTTPException(status_code=422, detail="制剂类型只能是简单制剂或复杂制剂")
    formulation = raw.get("formulation") or {}
    if not isinstance(formulation, dict) or set(formulation) - set(km_specialty.FORMULATION_FIELDS):
        raise HTTPException(status_code=422, detail="制剂内容字段不正确")
    formulation = {key: _text(formulation.get(key), key) for key in km_specialty.FORMULATION_FIELDS}
    issues = raw.get("issues") or []
    if not isinstance(issues, list) or len(issues) > 100:
        raise HTTPException(status_code=422, detail="研发问题数量不正确")
    issues = [_text(item, "研发问题") for item in issues]
    steps = raw.get("steps") or []
    if not isinstance(steps, list) or len(steps) > 100:
        raise HTTPException(status_code=422, detail="反应步骤数量不正确")
    clean_steps = []
    for item in steps:
        if not isinstance(item, dict):
            raise HTTPException(status_code=422, detail="反应步骤格式不正确")
        clean_steps.append(dict(rowKey=_text(item.get("rowKey"), "步骤标识", 64),
                                **{key: _text(item.get(key), key) for key in km_specialty.STEP_FIELDS}))
    values = dict(form_type=form_type, synthesis_route=_text(raw.get("synthesis_route"), "合成路线"),
                  formulation=formulation, issues=issues, steps=clean_steps)
    try:
        return km_specialty.save_formula(body.code, values, actor=principal.user_id,
                                         actor_name=grant.display_name)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/api/km-extra/fda")
def fda_read(request: Request, code: str):
    _visible(request, code)
    return km_specialty.fetch_fda_info(code)


@router.put("/api/km-extra/fda")
def fda_save(request: Request, body: ValuesBody):
    principal, grant = _editable(request, body.code)
    unknown = set(body.values) - set(km_specialty.FDA_INFO_FIELDS)
    if unknown:
        raise HTTPException(status_code=422, detail="未知检查信息字段")
    values = {key: _text(body.values.get(key), key) for key in km_specialty.FDA_INFO_FIELDS}
    if values["inspection_type"] and values["inspection_type"] not in FDA_TYPES:
        raise HTTPException(status_code=422, detail="检查类型不在标准选项内")
    if values["status"] and values["status"] not in FDA_STATES:
        raise HTTPException(status_code=422, detail="检查状态不在标准选项内")
    for key in ("notify_date", "insp_date", "actual_date"):
        values[key] = _date(values[key], key)
    return km_specialty.save_fda_info(body.code, values, actor=principal.user_id,
                                      actor_name=grant.display_name)


@router.get("/api/km-extra/stability")
def stability_read(request: Request, code: str):
    _visible(request, code)
    limits = km_specialty.fetch_stability_limits(code)
    points = km_specialty.fetch_stability_points(code)
    analyses = km_specialty.fetch_stability_analyses(code)
    return {"limits": limits, "curves": km_stability.curves(points, limits, analyses),
            "points": points, "analyses": analyses}


@router.put("/api/km-extra/stability/limit")
def stability_limit_save(request: Request, body: ValuesBody):
    principal, grant = _editable(request, body.code)
    item = body.values
    metric = _text(item.get("metric"), "指标", 255)
    if not metric:
        raise HTTPException(status_code=422, detail="指标不能为空")
    clean = dict(metric=metric, unit=_text(item.get("unit"), "单位", 64),
                 basis=_text(item.get("basis"), "限度依据"))
    for key in ("warning_lower", "warning_upper", "shelf_lower", "shelf_upper"):
        clean[key] = _numeric(item.get(key), key)
    for low, high in (("warning_lower", "warning_upper"), ("shelf_lower", "shelf_upper")):
        if clean[low] is not None and clean[high] is not None and \
                km_stability.number(clean[low]) > km_stability.number(clean[high]):
            raise HTTPException(status_code=422, detail="下限不能高于上限")
    return km_specialty.save_stability_limit(body.code, clean, actor=principal.user_id,
                                             actor_name=grant.display_name)


def _clean_points(code, items):
    if not items or len(items) > 1000:
        raise HTTPException(status_code=422, detail="检测点数量必须为 1–1000")
    clean = []
    seen = set()
    for item in items:
        condition_key = _text(item.get("condition_key"), "条件", 64)
        _condition(code, condition_key)
        batch = _text(item.get("batch"), "批号", 128)
        metric = _text(item.get("metric"), "指标", 255)
        if not batch or not metric:
            raise HTTPException(status_code=422, detail="批号和指标不能为空")
        month = _numeric(item.get("month"), "时间点", True, places=2, integer_digits=6)
        if km_stability.number(month) < 0:
            raise HTTPException(status_code=422, detail="时间点不能为负数")
        value = _numeric(item.get("value"), "数值", True)
        key = (condition_key, batch, metric, month)
        if key in seen:
            raise HTTPException(status_code=422, detail="上传文件存在重复检测点")
        seen.add(key)
        lower = _numeric(item.get("standard_lower"), "标准下限")
        upper = _numeric(item.get("standard_upper"), "标准上限")
        if lower is not None and upper is not None and \
                km_stability.number(lower) > km_stability.number(upper):
            raise HTTPException(status_code=422, detail="标准下限不能高于上限")
        clean.append(dict(condition_key=condition_key, batch=batch, metric=metric,
                          month=month, value=value, unit=_text(item.get("unit"), "单位", 64),
                          standard_lower=lower, standard_upper=upper))
    return clean


@router.post("/api/km-extra/stability/points")
def stability_points_save(request: Request, body: PointsBody):
    principal, grant = _editable(request, body.code)
    items = _clean_points(body.code, body.items)
    return km_specialty.save_stability_points(body.code, items, actor=principal.user_id,
                                              actor_name=grant.display_name)


def _xlsx_points(code, encoded):
    from openpyxl import load_workbook
    try:
        content = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(status_code=422, detail="Excel 内容不是有效 base64") from None
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Excel 文件超过 20 MB")
    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        rows = ws.iter_rows(values_only=True)
        headers = [str(x or "").strip().replace("时间点月", "时间点(月)") for x in next(rows)]
        if tuple(headers[:8]) != IMPORT_HEADERS:
            raise HTTPException(status_code=422, detail="Excel 必须使用原系统八列模板")
        conditions = engine.fetch_km_rows(("km_stability",), (code,)).get("km_stability", [])
        items = []
        for values in rows:
            if not any(x is not None and str(x).strip() for x in values):
                continue
            label = str(values[0] or "").strip()
            matches = [key for key, row in conditions if label in (
                row.get("type", ""), row.get("type", "") + " / " + row.get("spec", ""))]
            if len(matches) != 1:
                raise HTTPException(status_code=422, detail="试验条件未匹配或存在歧义：" + label)
            items.append(dict(condition_key=matches[0], batch=values[1], metric=values[2],
                              unit=values[3], month=values[4], value=values[5],
                              standard_lower=values[6], standard_upper=values[7]))
        wb.close()
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=422, detail="Excel 文件无法读取") from None
    return _clean_points(code, items)


@router.post("/api/km-extra/stability/import-preview")
def stability_import_preview(request: Request, body: ImportBody):
    _visible(request, body.code)
    items = _xlsx_points(body.code, body.content)
    existing = {(p["condition_key"], p["batch"], p["metric"], p["month"])
                for p in km_specialty.fetch_stability_points(body.code)}
    updates = sum((p["condition_key"], p["batch"], p["metric"], p["month"]) in existing
                  for p in items)
    return {"created": len(items) - updates, "updated": updates, "items": items}


@router.post("/api/km-extra/stability/import")
def stability_import(request: Request, body: ImportBody):
    principal, grant = _editable(request, body.code)
    items = _xlsx_points(body.code, body.content)
    return km_specialty.save_stability_points(body.code, items, actor=principal.user_id,
                                              actor_name=grant.display_name)


@router.put("/api/km-extra/stability/analysis")
def stability_analysis_save(request: Request, body: ValuesBody):
    principal, grant = _editable(request, body.code)
    item = body.values
    condition_key = _text(item.get("condition_key"), "条件", 64)
    _condition(body.code, condition_key)
    batch = _text(item.get("batch"), "批号", 128)
    metric = _text(item.get("metric"), "指标", 255)
    if not any(p["condition_key"] == condition_key and p["batch"] == batch and p["metric"] == metric
               for p in km_specialty.fetch_stability_points(body.code)):
        raise HTTPException(status_code=422, detail="对应趋势尚无检测数据")
    clean = dict(condition_key=condition_key, batch=batch, metric=metric,
                 anomaly=_text(item.get("anomaly"), "异常"), cause=_text(item.get("cause"), "原因"),
                 action=_text(item.get("action"), "处置"))
    return km_specialty.save_stability_analysis(body.code, clean, actor=principal.user_id,
                                                actor_name=grant.display_name)
