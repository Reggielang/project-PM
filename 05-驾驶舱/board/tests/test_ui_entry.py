# -*- coding: utf-8 -*-
import json
import re

import pytest
from data import ui_entry


def test_entry_uses_built_assets_and_escapes_script_terminators(tmp_path, monkeypatch):
    (tmp_path / 'index.html').write_text('<html><head><script type="module" src="/static/ui/assets/app-abcdefgh.js"></script></head><body><div id="root"></div></body></html>', encoding='utf-8')
    monkeypatch.setattr(ui_entry, 'UI_DIR', tmp_path)
    html = ui_entry.render_ui_entry('denied', displayName='</script><img src=x>')
    assert '<img src=x>' not in html
    raw = re.search(r'<script id="pm-entry" type="application/json">(.*?)</script>', html).group(1)
    assert json.loads(raw) == {'kind': 'denied', 'displayName': '</script><img src=x>'}
    assert '/static/ui/assets/app-abcdefgh.js' in html


@pytest.mark.parametrize('content', [None, b'\x88\x00\x85\xff', b'<html>bad</html>'])
def test_missing_ciphertext_or_invalid_entry_is_not_served(tmp_path, monkeypatch, content):
    monkeypatch.setattr(ui_entry, 'UI_DIR', tmp_path)
    if content is not None:
        (tmp_path / 'index.html').write_bytes(content)
    with pytest.raises(RuntimeError, match='前端构建产物'):
        ui_entry.render_ui_entry()
