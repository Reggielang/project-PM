# -*- coding: utf-8 -*-
"""测试基础配置：固定会话密钥，禁止测试触达真实钉钉/宜搭。"""
from __future__ import annotations

import pytest
from pathlib import Path

import config


TEST_SECRET = "test-secret"


@pytest.fixture(autouse=True)
def base_config(monkeypatch):
    from data import ui_entry
    monkeypatch.setattr(ui_entry, "UI_DIR", Path(__file__).parent / "fixtures" / "ui")
    monkeypatch.setattr(config, "BOARD_AUTH_ENABLED", True)
    monkeypatch.setattr(config, "BOARD_SESSION_SECRET", TEST_SECRET)
    monkeypatch.setattr(config, "PM_API_KEY", "test-pm-api-key")
    monkeypatch.setattr(config, "BOARD_SESSION_SECURE", False)
    monkeypatch.setattr(config, "BOARD_SESSION_MAX_AGE_SECONDS", 3600)
    monkeypatch.setattr(config, "DINGTALK_SSO_APP_KEY", "test-client")
    monkeypatch.setattr(config, "DINGTALK_CORP_ID", "test-corp")
