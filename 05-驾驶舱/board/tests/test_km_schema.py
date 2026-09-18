# -*- coding: utf-8 -*-
"""关键指标台账的列 ↔ 行换算。

V8 交付时这些台账存在 ``board_dataset_rows`` 的 payload JSON 里，所有字段都是字符串；
改成真表之后 num 变成 DECIMAL 列。km.js 是照着那份字符串形状写的，所以换算回去
必须还原成字符串——这条断了，用户填的数字在页面上就会变样甚至消失。
"""
from __future__ import annotations

from decimal import Decimal

from data import km
from db import km_schema


DOS = km.module_or_none("dos")          # 申报资料：pct「目前进度%」是 num
BE = km.module_or_none("be")            # BE/临床：budget 是 num，可能带小数


def test_integer_keeps_the_way_it_was_typed():
    """DECIMAL(18,4) 直接 float() 会把「85」显示成「85.0」。"""
    row = km_schema.columns_to_row(DOS, {"project_code": "P1", "pct": Decimal("85.0000")})
    assert row["pct"] == "85"


def test_zero_survives_and_is_not_mistaken_for_empty():
    """km.js 用 ``if (!v)`` 判空、``row[k] || ''`` 回填输入框。

    回 0.0 的话，填了 0 的那一格在表格里显示成「—」、重开编辑框是空的，
    再点一次保存就被空串顶掉——实测 dos.pct 填 0，重存一次变成 NULL。
    """
    row = km_schema.columns_to_row(DOS, {"project_code": "P1", "pct": Decimal("0.0000")})
    assert row["pct"] == "0"
    assert row["pct"], "必须是 JS 里的真值，否则页面上等同于没填"


def test_decimals_keep_their_significant_digits():
    row = km_schema.columns_to_row(BE, {"project_code": "P1", "budget": Decimal("1250.5000")})
    assert row["budget"] == "1250.5"


def test_empty_number_is_an_empty_string_like_every_other_field():
    row = km_schema.columns_to_row(DOS, {"project_code": "P1", "pct": None})
    assert row["pct"] == ""


def test_number_round_trips_through_the_column_layer():
    """人填什么 → 落库 → 读回来，必须还是那个写法。"""
    for typed in ("0", "85", "100", "1250.5"):
        columns = km_schema.row_to_columns(DOS, {"code": "P1", "pct": typed})
        # 模拟 MySQL 的 DECIMAL(18,4) 存取
        stored = Decimal(str(columns["pct"])).quantize(Decimal("0.0001"))
        row = km_schema.columns_to_row(DOS, {"project_code": "P1", "pct": stored})
        assert row["pct"] == typed, f"{typed} 存回来变成了 {row['pct']}"
