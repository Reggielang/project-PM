# -*- coding: utf-8 -*-
"""原预警系统 2026-10-09 快照的完整条目与顺序指纹。"""
import hashlib
import json

from data import km_templates as t
from data import km
from api.routes_km import _clean_values, _check_required
from fastapi import HTTPException
import pytest


def _digest(value):
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def test_source_template_snapshots():
    assert len(t.STUDY_SIMPLE) == 10
    assert len(t.STUDY_COMPLEX_EXTRA) == 9
    assert {k: len(v) for k, v in t.DOSSIER_SEED.items()} == {"中国": 12, "美国": 11, "欧洲": 11}
    assert len(t.DHF_SEED) == 41
    assert len({stage for stage, _task, _note in t.DHF_SEED}) == 8
    assert len(t.FDA_SEED) == 15
    assert _digest(t.STUDY_SIMPLE) == "97a06337bac44030c6c150324fea9b64e2f7a05c52fd7f1cb1e7538cf93108a2"
    assert _digest(t.STUDY_COMPLEX_EXTRA) == "e4aacd9f7b06dcdb2d0cd951379aecb94f41448b43c0d7cd35cd972cf771a823"
    assert _digest(t.DOSSIER_SEED) == "df8888eab4b1ac3b7520d20010e9cf81c74279bf96285fb2183d4dc8ea703172"
    assert _digest(t.DHF_SEED) == "be6025b3b600d0f3d12eff9d871696d9fd1e583f5207131adea2fc43cbfacccc"
    assert _digest(t.FDA_SEED) == "840236e732f848ec52545efbf61b270cea925eaabe3175273b0ec5daaf8b21a9"


def test_seed_rows_are_independent_and_scope_preserving():
    assert len(t.seed_rows("frm", form="简单制剂")) == 10
    assert len(t.seed_rows("frm", form="复杂制剂")) == 19
    assert all(row["status"] == "未开始" for row in t.seed_rows("fda"))
    assert all(row["market"] == "中国" for row in t.seed_rows("dos", market="中国"))
    us = t.seed_rows("dev", markets=("美国",))
    assert all(row["status"] == "不适用" for row in us if row["stage"] == "Design Validation（欧洲）")
    assert all(row["status"] == "未开始" for row in us if row["stage"] == "Design Validation（美国）")
    first = t.seed_rows("fda")
    first[0]["title"] = "edited"
    assert t.seed_rows("fda")[0]["title"] != "edited"


@pytest.mark.parametrize("key,values", [
    ("dos", {"market": "中国", "section": "模块一"}),
    ("dev", {"task": "DHF 文件"}),
    ("fda", {"title": "风险点"}),
])
def test_draft_dates_can_be_empty_but_invalid_dates_fail(key, values):
    module = km.module_or_none(key)
    _check_required(module, _clean_values(module, values))
    with pytest.raises(HTTPException) as error:
        _clean_values(module, dict(values, **{module.anchor_field: "2026-99-99"}))
    assert error.value.status_code == 422


def test_nonclinical_note_hint_does_not_change_saved_value():
    module = km.module_or_none("nc")
    note = next(f for f in module.fields if f.key == "note")
    assert note.hint == "剂量组/异常发现/风险"
    entered = "剂量组：高剂量；异常发现：体重下降；风险：待复核"
    assert _clean_values(module, {"note": entered})["note"] == entered
