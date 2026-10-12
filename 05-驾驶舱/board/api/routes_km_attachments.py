# -*- coding: utf-8 -*-
"""14 个关键指标专项共用的受控附件接口。"""
from __future__ import annotations

import base64
import binascii
import re
from io import BytesIO
from urllib.parse import quote
from zipfile import ZipFile, BadZipFile

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from api.deps import require_permission
from api.routes_km import _module_or_422, _require_code_visible, _scope_for
from auth.permissions import PERM_EDIT_EXPORT
from data import km
from db import engine, km_attachments


router = APIRouter()
MAX_BYTES = 20 * 1024 * 1024
MIMES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".webp": "image/webp", ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".doc": "application/msword", ".xls": "application/vnd.ms-excel",
    ".txt": "text/plain", ".csv": "text/csv",
}


class UploadBody(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    module: str
    rowKey: str = ""
    sectionKey: str = ""
    filename: str
    mime: str = ""
    content: str


def _project(request, code):
    _p, _g, _i, allowed, projects = _scope_for(request)
    _require_code_visible(code, allowed)
    active = set(km.expand_codes(row.get("code") for row in projects if row.get("code")))
    if code not in active:
        raise HTTPException(status_code=404, detail="项目不存在或不在可见范围内。")


def _location(code, module, row_key, section_key):
    _module_or_422(module)
    if row_key and section_key:
        raise HTTPException(status_code=422, detail="附件只能关联一条记录或一个章节")
    if row_key:
        row = engine.fetch_km_row(km.MODULES_BY_KEY[module].dataset, row_key)
        if not row or row.get("code") != code:
            raise HTTPException(status_code=404, detail="记录不存在")
    if section_key:
        if module == "frm" and section_key.startswith("step:"):
            step_key = section_key[5:]
            conn = engine.get_conn()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT `row_key` FROM `board_km_formula_step` WHERE "
                                "`row_key` = %s AND `project_code` = %s AND `deleted_at` IS NULL",
                                (step_key, code))
                    if not cur.fetchone():
                        raise HTTPException(status_code=404, detail="反应步骤不存在")
            finally:
                conn.close()
        elif not re.fullmatch(r"[A-Za-z0-9:_-]{1,128}", section_key):
            raise HTTPException(status_code=422, detail="章节标识不正确")


def _sniff(filename, declared, content):
    filename = filename.replace("\\", "/").split("/")[-1].strip()
    if not filename or len(filename) > 255 or any(ord(c) < 32 for c in filename):
        raise HTTPException(status_code=422, detail="文件名不正确")
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    mime = MIMES.get(ext)
    if not mime:
        raise HTTPException(status_code=422, detail="不支持此文件类型")
    if declared and declared not in (mime, "application/octet-stream"):
        raise HTTPException(status_code=422, detail="文件类型与声明不一致")
    magic = {
        ".png": content.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": content.startswith(b"\xff\xd8\xff"),
        ".jpeg": content.startswith(b"\xff\xd8\xff"),
        ".gif": content[:6] in (b"GIF87a", b"GIF89a"),
        ".webp": content.startswith(b"RIFF") and content[8:12] == b"WEBP",
        ".pdf": content.startswith(b"%PDF-"),
        ".doc": content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"),
        ".xls": content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"),
    }
    if ext in (".docx", ".xlsx", ".pptx"):
        try:
            with ZipFile(BytesIO(content)) as archive:
                names = set(archive.namelist())
                key = {".docx": "word/document.xml", ".xlsx": "xl/workbook.xml",
                       ".pptx": "ppt/presentation.xml"}[ext]
                valid = key in names and archive.testzip() is None
        except (BadZipFile, OSError):
            valid = False
        magic[ext] = valid
    if ext in (".txt", ".csv"):
        try:
            content.decode("utf-8-sig")
            magic[ext] = b"\x00" not in content
        except UnicodeDecodeError:
            magic[ext] = False
    if not magic.get(ext):
        raise HTTPException(status_code=422, detail="文件内容与扩展名不一致")
    return filename, mime


@router.get("/api/km-attachments")
def attachment_list(request: Request, code: str, module: str, rowKey: str = "", sectionKey: str = ""):
    _project(request, code)
    _location(code, module, rowKey, sectionKey)
    return {"files": km_attachments.list_files(code, module, rowKey, sectionKey)}


@router.post("/api/km-attachments")
def attachment_upload(request: Request, body: UploadBody):
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    _project(request, body.code)
    _location(body.code, body.module, body.rowKey, body.sectionKey)
    if len(body.content) > (MAX_BYTES * 4 // 3 + 16):
        raise HTTPException(status_code=413, detail="单个文件不能超过 20 MB")
    try:
        content = base64.b64decode(body.content, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(status_code=422, detail="文件内容不是有效 base64") from None
    if not content or len(content) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="单个文件不能超过 20 MB")
    filename, mime = _sniff(body.filename, body.mime, content)
    return km_attachments.save_file(body.code, body.module, body.rowKey, body.sectionKey,
                                    filename, mime, content, actor=principal.user_id,
                                    actor_name=grant.display_name)


def _authorized_file(request, file_id):
    _scope_for(request)
    item = km_attachments.fetch_file(file_id)
    if not item:
        raise HTTPException(status_code=404, detail="附件不存在")
    _project(request, item["code"])
    _location(item["code"], item["module"], item["rowKey"], item["sectionKey"])
    return item


@router.get("/api/km-attachments/{file_id}/download")
def attachment_download(request: Request, file_id: int, preview: bool = False):
    item = _authorized_file(request, file_id)
    if item["deleted"]:
        raise HTTPException(status_code=404, detail="附件不存在")
    if preview and not item["mime"].startswith("image/"):
        raise HTTPException(status_code=422, detail="只有图片可以预览")
    data = km_attachments.fetch_file(file_id, include_content=True)
    if not data or data["deleted"]:
        raise HTTPException(status_code=404, detail="附件不存在")
    disposition = "inline" if preview else "attachment"
    return Response(content=data["content"], media_type=item["mime"], headers={
        "Content-Disposition": disposition + "; filename*=UTF-8''" + quote(item["filename"]),
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox",
        "Cache-Control": "no-store",
    })


@router.delete("/api/km-attachments/{file_id}")
def attachment_delete(request: Request, file_id: int):
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    item = _authorized_file(request, file_id)
    if item["deleted"]:
        raise HTTPException(status_code=404, detail="附件不存在")
    km_attachments.set_deleted(file_id, True, actor=principal.user_id,
                               actor_name=grant.display_name)
    return {"deleted": True}


@router.post("/api/km-attachments/{file_id}/restore")
def attachment_restore(request: Request, file_id: int):
    principal, grant = require_permission(request, PERM_EDIT_EXPORT)
    item = _authorized_file(request, file_id)
    if not item["deleted"]:
        raise HTTPException(status_code=409, detail="附件尚未删除")
    km_attachments.set_deleted(file_id, False, actor=principal.user_id,
                               actor_name=grant.display_name)
    return {"restored": True}
