# -*- coding: utf-8 -*-
"""把留档的 CSV 文本转成 .xlsx。

刻意不做数字类型推断：工号、项目代码这类值带前导零，转成数字就丢了。
留档的用途是还原当时导入/导出的原文，忠实优先于 Excel 里的排版便利。
"""
from __future__ import annotations

import csv
import io
import re


# MEDIUMBLOB / MEDIUMTEXT 上限 16MB，留出余量。
MAX_CONTENT_BYTES = 12 * 1024 * 1024
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")


class ContentTooLarge(ValueError):
    """文件超过留档上限。"""


def sheet_title(name: str) -> str:
    """Excel 工作表名：31 字符上限，且不允许 []:*?/\\ 。"""
    cleaned = INVALID_SHEET_CHARS.sub("_", str(name or "").strip()) or "Sheet1"
    return cleaned[:31]


def parse_csv(text: str) -> list[list[str]]:
    """解析看板导出的 CSV（带 BOM、双引号转义的标准格式）。"""
    return list(csv.reader(io.StringIO(text.lstrip("﻿"))))


def csv_to_xlsx(text: str, title: str = "Sheet1") -> bytes:
    """CSV 文本 → xlsx 字节流；所有单元格按文本写入。"""
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.styles import Font

    rows = parse_csv(text)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_title(title)
    for row in rows:
        sheet.append([ILLEGAL_CHARACTERS_RE.sub("", value) if isinstance(value, str) else value for value in row])
    header_font = Font(bold=True)
    for cell in sheet[1] if sheet.max_row else []:
        cell.font = header_font
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def check_size(text: str) -> None:
    if len(text.encode("utf-8")) > MAX_CONTENT_BYTES:
        raise ContentTooLarge("文件超过留档上限（12MB）。")


def looks_like_csv(filename: str) -> bool:
    return str(filename or "").lower().endswith(".csv")
