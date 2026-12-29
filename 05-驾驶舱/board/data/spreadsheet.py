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
    # 保留以等号开头的事项和错误码原文，避免 Excel 将它们解释为公式或错误值。
    for cells in sheet.iter_rows():
        for cell in cells:
            if cell.data_type in {"f", "e"}:
                cell.data_type = "s"
    header_font = Font(bold=True)
    for cell in sheet[1] if sheet.max_row else []:
        cell.font = header_font
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


# xlsx 是个 zip，头两个字节必然是 PK。不是的话，多半是本机的加密软件（深信服 DLP）
# 把它加密了——2026-09-18 踩过一次 CSV 版：界面报「表头不匹配」，把人往「选错底单类型」
# 上引，真正的原因一个字都不提。
XLSX_MAGIC = b"PK"


class NotASpreadsheet(ValueError):
    """这份内容不是能读的 xlsx。"""


def _cell_text(value) -> str:
    """单元格 → 文本。日期按 YYYY-MM-DD，整数值的浮点去掉小数点。

    不去的话，Excel 里填的 80 读出来是 80.0，完成进度那一列在底单里就成了 '80.0'；
    日期不格式化则是 'datetime.datetime(2026, 8, 1, 0, 0)'，整列作废。
    """
    from datetime import date, datetime

    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    return str(value)


def xlsx_to_csv(blob: bytes, sheet: str | None = None) -> tuple[str, str]:
    """xlsx 字节流 → (CSV 文本, 工作表名)。只读一张表。

    读第一张可见工作表：源文件常带隐藏的辅助表（2026-09 那版优先顺序表就有 7 张），
    按下标取第 0 张可能取到一张空的，界面上表现为「表头一列都对不上」。
    """
    import openpyxl

    if not blob[:2] == XLSX_MAGIC:
        raise NotASpreadsheet("这不是一个能读的 .xlsx 文件。")
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(blob), data_only=True, read_only=True)
    except Exception as exc:  # noqa: BLE001 - openpyxl 的异常类型很杂，一律当「读不了」
        raise NotASpreadsheet("这个 .xlsx 打不开，可能已损坏或被加密。") from exc
    try:
        if sheet:
            if sheet not in workbook.sheetnames:
                raise NotASpreadsheet(f"文件里没有名为「{sheet}」的工作表。")
            worksheet = workbook[sheet]
        else:
            visible = [ws for ws in workbook.worksheets if ws.sheet_state == "visible"]
            worksheet = (visible or workbook.worksheets or [None])[0]
        if worksheet is None:
            raise NotASpreadsheet("这个 .xlsx 里一张工作表都没有。")
        kept: list[list[str]] = []
        width = 0
        blank = 0
        for row in worksheet.iter_rows(values_only=True):
            cells = [_cell_text(value) for value in row]
            filled = len(cells)
            while filled and not cells[filled - 1].strip():
                filled -= 1
            if not filled:
                # 表尾常拖着几百个空行。连着 50 行空就停，别把它们当数据写进 CSV。
                blank += 1
                if blank >= 50:
                    break
                continue
            blank = 0
            width = max(width, filled)
            kept.append(cells[:filled])

        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        for cells in kept:
            # 所有行补齐到全表最宽的那一行。按行各自裁到最后一个非空格子的话，
            # 末列是空的那些行会比表头少一列，导入端按下标取值就整列取不到——
            # 「进度详情」最后一格空着的那一行，导进去别的列也跟着错位。
            writer.writerow(cells + [""] * (width - len(cells)))
        return buffer.getvalue(), worksheet.title
    finally:
        workbook.close()


def check_size(text: str) -> None:
    if len(text.encode("utf-8")) > MAX_CONTENT_BYTES:
        raise ContentTooLarge("文件超过留档上限（12MB）。")


def looks_like_csv(filename: str) -> bool:
    return str(filename or "").lower().endswith(".csv")
