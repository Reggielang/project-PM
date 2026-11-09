# -*- coding: utf-8 -*-
"""构建资源限定在静态目录内，不暴露源码或工作区。"""
import pytest
from fastapi.testclient import TestClient

from api.main import app
from data import ui_assets


@pytest.fixture
def resources(tmp_path, monkeypatch):
    root = tmp_path / "ui"
    (root / "assets").mkdir(parents=True)
    (root / "assets/app-abcdefgh.js").write_text("export const app = true;", encoding="utf-8")
    (root / "assets/app.css").write_text("body { margin: 0; }", encoding="utf-8")
    (root / "manifest.json").write_text('{"source":"private"}', encoding="utf-8")
    (tmp_path / "secret.js").write_text("secret", encoding="utf-8")
    monkeypatch.setattr(ui_assets, "UI_DIR", root)
    return root


def test_ui_asset_is_served_as_javascript_without_login(resources):
    response = TestClient(app).get("/static/ui/assets/app-abcdefgh.js")
    assert response.status_code == 200
    assert response.text == "export const app = true;"
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_unhashed_ui_resource_is_not_cached_forever(resources):
    response = TestClient(app).get("/static/ui/assets/app.css")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("path", ["../secret.js", "assets/../../secret.js", "..\\secret.js", "/secret.js", "\x00.js"])
def test_ui_asset_path_cannot_escape_directory(resources, path):
    assert ui_assets.read_ui_asset(path) is None


@pytest.mark.parametrize("path", ["manifest.json", "assets/source.ts", "assets/missing.js"])
def test_ui_resource_route_does_not_expose_source_or_manifest(resources, path):
    assert TestClient(app).get("/static/ui/" + path).status_code == 404
