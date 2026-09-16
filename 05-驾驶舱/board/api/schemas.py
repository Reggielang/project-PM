# -*- coding: utf-8 -*-
"""HTTP 请求/响应模型。"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class DingTalkAuthCodeRequest(BaseModel):
    """Short-lived auth code returned by the DingTalk H5 container."""

    model_config = ConfigDict(populate_by_name=True)

    auth_code: str = Field(alias="authCode", min_length=1, max_length=512)
