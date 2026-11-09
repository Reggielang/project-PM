# -*- coding: utf-8 -*-
"""精确服务端入口，共用React应用；只注入本页面需要的信息。"""
from fastapi import HTTPException
from data.ui_entry import render_ui_entry


def render_app_page(kind: str = "board", **values) -> str:
    try:
        return render_ui_entry(kind, **values)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def render_auth_page(client_id: str, corp_id: str) -> str:
    return render_app_page("login", clientId=str(client_id or ""), corpId=str(corp_id or ""))


def render_denied_page(display_name: str = "") -> str:
    return render_app_page("denied", displayName=str(display_name or "").strip())


def render_whoami_page(bootstrap: dict) -> str:
    return render_app_page("whoami", bootstrap=bootstrap)
