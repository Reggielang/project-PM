# -*- coding: utf-8 -*-
"""Admin 专用的角色策略与成员接口。"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from api.deps import client_ip, require_grant
from auth.page_access import PAGE_ORDER
from auth.permissions import ALL_PERMISSIONS, ROLE_TO_BOARD_ROLE
from data.datasets import ENUM_RULES
from db import access


router = APIRouter()
LOGGER = logging.getLogger(__name__)
PERMISSIONS_PAGE = Path(__file__).resolve().parent.parent / "static" / "permissions.html"


class GrantSave(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    expected_version: int = Field(alias="expectedVersion", ge=0)
    role: str
    board_person_name: str = Field(alias="boardPersonName", min_length=1, max_length=191)


class RoleSave(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    expected_version: int = Field(alias="expectedVersion", ge=1)
    permissions: list[str]
    allowed_pages: list[str] = Field(alias="allowedPages")
    issue_categories: list[str] | None = Field(alias="issueCategories")


def _admin(request: Request):
    principal, grant = require_grant(request)
    if grant.role != "Admin":
        raise HTTPException(status_code=403, detail="仅 Admin 可管理权限。")
    return principal


def _store_error(exc: Exception):
    LOGGER.error("board_grant_store_failed error_type=%s", type(exc).__name__)
    raise HTTPException(status_code=503, detail="权限数据暂时不可用。") from exc


@router.get("/admin/permissions", response_class=HTMLResponse, include_in_schema=False)
def permission_page(request: Request):
    _admin(request)
    return HTMLResponse(PERMISSIONS_PAGE.read_text(encoding="utf-8"),
                        headers={"Cache-Control": "no-store"})


@router.get("/api/admin/permissions/meta")
def permission_meta(request: Request):
    _admin(request)
    return {
        "roles": list(ROLE_TO_BOARD_ROLE),
        "permissions": list(ALL_PERMISSIONS),
        "pages": list(PAGE_ORDER),
        "issueCategories": list(ENUM_RULES["issues.cat"]["values"]),
    }


@router.get("/api/admin/roles")
def permission_roles(request: Request):
    _admin(request)
    try:
        return {"roles": access.list_roles()}
    except Exception as exc:
        _store_error(exc)


@router.get("/api/admin/roles/{role}/members")
def permission_role_members(request: Request, role: str):
    _admin(request)
    try:
        return {"members": access.list_members(role)}
    except access.GrantInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        _store_error(exc)


@router.put("/api/admin/roles/{role}")
def permission_role_save(request: Request, role: str, body: RoleSave):
    actor = _admin(request)
    try:
        result = access.change_role_policy(
            actor.user_id, role, body.expected_version,
            permissions=body.permissions, allowed_pages=body.allowed_pages,
            issue_categories=body.issue_categories,
            actor_name=actor.display_name, ip=client_ip(request),
        )
    except access.GrantInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (access.GrantConflict, access.LastAdminError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        _store_error(exc)
    return {"role": result}


@router.get("/api/admin/permissions")
def permission_people(request: Request, q: str = Query("", max_length=191)):
    _admin(request)
    try:
        return {"people": access.list_people(q)}
    except Exception as exc:
        _store_error(exc)


@router.get("/api/admin/permissions/{user_id}")
def permission_person(request: Request, user_id: str):
    _admin(request)
    try:
        person = access.get_person(user_id)
    except Exception as exc:
        _store_error(exc)
    if person is None:
        raise HTTPException(status_code=404, detail="花名册和授权中都没有该账号。")
    return person


@router.put("/api/admin/permissions/{user_id}")
def permission_save(request: Request, user_id: str, body: GrantSave):
    actor = _admin(request)
    try:
        result = access.change_grant(
            actor.user_id, user_id, body.expected_version,
            role=body.role, board_person_name=body.board_person_name,
            actor_name=actor.display_name, ip=client_ip(request),
        )
    except access.GrantInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (access.GrantConflict, access.LastAdminError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        _store_error(exc)
    return {"grant": result}


@router.delete("/api/admin/permissions/{user_id}")
def permission_delete(request: Request, user_id: str, expectedVersion: int = Query(..., ge=1)):
    actor = _admin(request)
    try:
        access.change_grant(
            actor.user_id, user_id, expectedVersion, delete=True,
            actor_name=actor.display_name, ip=client_ip(request),
        )
    except access.GrantInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (access.GrantConflict, access.LastAdminError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        _store_error(exc)
    return {"status": "revoked"}
