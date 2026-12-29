# -*- coding: utf-8 -*-
"""CSV → xlsx 留档转换。"""
from __future__ import annotations

import io

import pytest

from data.spreadsheet import (
    ContentTooLarge,
    check_size,
    csv_to_xlsx,
    looks_like_csv,
    parse_csv,
    sheet_title,
)


def _read_back(payload: bytes) -> list[list]:
    from openpyxl import load_workbook

    sheet = load_workbook(io.BytesIO(payload)).active
    return [list(row) for row in sheet.iter_rows(values_only=True)]


def test_bom_and_quoted_fields_are_parsed():
    text = '﻿项目代码,备注\nP1,"含,逗号"\nP2,"含""引号"""\n'
    assert parse_csv(text) == [["项目代码", "备注"], ["P1", "含,逗号"], ["P2", '含"引号"']]


def test_values_keep_leading_zeros():
    """工号、项目代码带前导零，做数字推断就丢了——留档必须保持原文。"""
    rows = _read_back(csv_to_xlsx("工号,姓名\n07464754571019864,管静\n0031,张三\n"))
    assert rows[1][0] == "07464754571019864"
    assert rows[2][0] == "0031"


def test_chinese_content_survives_the_round_trip():
    rows = _read_back(csv_to_xlsx("项目名称,牵头科室\n硫代硫酸钠注射液,化学研究一室\n"))
    assert rows == [["项目名称", "牵头科室"], ["硫代硫酸钠注射液", "化学研究一室"]]


def test_empty_cells_stay_empty():
    rows = _read_back(csv_to_xlsx("a,b,c\n1,,3\n"))
    assert rows[1] == ["1", None, "3"]


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("项目主数据底单", "项目主数据底单"),
        ("a/b:c*d?e[f]g", "a_b_c_d_e_f_g"),
        ("", "Sheet1"),
        ("x" * 40, "x" * 31),
    ],
)
def test_sheet_titles_are_sanitized(raw, expected):
    assert sheet_title(raw) == expected


def test_oversized_content_is_refused():
    with pytest.raises(ContentTooLarge):
        check_size("x" * (13 * 1024 * 1024))


def test_only_csv_is_converted():
    assert looks_like_csv("底单全量_项目主数据底单_2026-08.csv")
    assert not looks_like_csv("月度工作报告_2026-08.doc")

def test_export_keeps_formulas_and_error_codes_as_text():
    from openpyxl import load_workbook
    sheet = load_workbook(io.BytesIO(csv_to_xlsx("备注,代码\n=1+2,#N/A"))).active
    assert [(cell.value, cell.data_type) for cell in sheet[2]] == [("=1+2", "s"), ("#N/A", "s")]
