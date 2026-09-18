# -*- coding: utf-8 -*-
"""一次性初装脚本的清库守卫。

``replace_dataset`` 是先删后写。源里某张表是空的，就等于把库里那张表清空，而脚本末尾
那段回读核对「写 0 行、读到 0 行」照样判 OK，屏幕上打的是「装载完成，回读核对全部一致」
——全库没了，还告诉你一切正常。

两种踩法都是真实存在的输入：
* ``static/board.html`` 自 2026-09-18 起不再内置整套种子数据（库已是唯一真源）；
* 服务端渲染出来的页面只含**当前登录人可见**的那部分，拿它当 ``--template`` 会按可见
  范围把每张表截断。

所以这一层的用例只盯一件事：该拦的拦住、该放的放过。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from db import engine
from scripts import load_board_data


def _template(tmp_path: Path, data: dict) -> Path:
    """造一个和看板同形状的模板：数据独占一行，前后各有一个 script 标签。"""
    path = tmp_path / "board.html"
    path.write_text(
        "<body></body>\n<script>\n"
        f"window.__DATA__={json.dumps(data, ensure_ascii=False)};\n"
        "</script>\n",
        encoding="utf-8",
    )
    return path


FULL = {
    "projects": [{"code": "P1", "name": "甲"}],
    "issues": [{"cat": "项目相关", "code": "P1", "desc": "一条"}],
}


@pytest.fixture
def no_write(monkeypatch):
    """把写库的那几个出口全换掉：这组用例只验证守卫，不该有任何写入。"""
    wrote: list[str] = []
    monkeypatch.setattr(engine, "ensure_schema", lambda: None)
    monkeypatch.setattr(load_board_data.engine, "replace_dataset",
                        lambda name, rows: wrote.append(name) or len(rows))
    return wrote


def _run(monkeypatch, template: Path, live_counts: dict):
    monkeypatch.setattr(load_board_data.engine, "dataset_counts", lambda: live_counts)
    monkeypatch.setattr("sys.argv", ["load_board_data.py", "--template", str(template), "--apply"])
    load_board_data.main()


def test_says_so_plainly_when_the_template_has_no_seed(tmp_path, monkeypatch, no_write):
    """种子被清空后再拿它当模板，要给句人话，不是裸的 JSONDecodeError。"""
    template = _template(tmp_path, {})
    with pytest.raises(SystemExit) as caught:
        _run(monkeypatch, template, {"projects": 76, "issues": 50})
    message = str(caught.value)
    assert "是空的" in message
    assert "restore_snapshot.py" in message, "得告诉人往哪走"
    assert no_write == [], "拦下之后一行都不该写"


def test_refuses_to_wipe_a_table_that_has_rows(tmp_path, monkeypatch, no_write):
    """整份种子在、但某张表空着——必须在写第一张表之前就停下。"""
    template = _template(tmp_path, {"projects": [], "issues": FULL["issues"]})
    with pytest.raises(SystemExit) as caught:
        _run(monkeypatch, template, {"projects": 76, "issues": 50})
    message = str(caught.value)
    assert "会把库里对应的表清空" in message
    assert "projects 库里 76 行 → 源里 0 行" in message
    assert no_write == [], "拦下之后一行都不该写"


def test_refuses_a_server_rendered_page_that_only_holds_one_persons_scope(
    tmp_path, monkeypatch, no_write
):
    """按科室渲染出来的页面里 issues 可能整张是空的，照写就会把 50 行抹掉。"""
    template = _template(tmp_path, {"projects": FULL["projects"], "issues": []})
    with pytest.raises(SystemExit) as caught:
        _run(monkeypatch, template, {"projects": 76, "issues": 50})
    assert "issues 库里 50 行 → 源里 0 行" in str(caught.value)
    assert no_write == []


def test_lets_a_full_template_through(tmp_path, monkeypatch, no_write):
    """两张表都有行，就该照常装载——守卫不能把正经初装也挡了。"""
    template = _template(tmp_path, FULL)
    monkeypatch.setattr(load_board_data.engine, "dataset_counts",
                        lambda: {"projects": 1, "issues": 1, "meta": 1})
    monkeypatch.setattr("sys.argv",
                        ["load_board_data.py", "--template", str(template), "--apply"])
    load_board_data.main()
    assert "projects" in no_write and "issues" in no_write


def test_empty_table_is_fine_when_the_live_table_is_also_empty(tmp_path, monkeypatch, no_write):
    """库里本来就没有的表，源里是空的也不算清库——directives 平时就是 0 行。"""
    template = _template(tmp_path, FULL)
    monkeypatch.setattr(load_board_data.engine, "dataset_counts",
                        lambda: {"projects": 1, "issues": 1, "directives": 0, "meta": 1})
    monkeypatch.setattr("sys.argv",
                        ["load_board_data.py", "--template", str(template), "--apply"])
    load_board_data.main()
    assert "projects" in no_write
