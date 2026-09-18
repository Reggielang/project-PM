# -*- coding: utf-8 -*-
"""关键指标 14 个专项台账的真实表结构。

V8 交付时这 14 个台账挤在 ``board_dataset_rows`` 的 ``payload`` JSON 里，靠
``dataset='km_*'`` 区分。那是键值堆，不是表：列没有类型、查不了、加不了索引，
按项目代码取数只能 ``JSON_EXTRACT`` 全表扫。这里给每个台账建一张真表，
列由 ``data/km.py`` 的字段定义生成——定义仍然只有一处，改字段会自动反映成 DDL。

两个命名上的决定：

* 项目代码的列叫 ``project_code``，不叫 ``code``。``km_material`` 自己有一个
  ``code`` 字段（物料代号 SM1 / SM2），两者同名在 JSON 里已经撞了——写入时
  项目代码会把物料代号顶掉（实测：填 SM1 存进去是 SU083）。分成两列，
  存储层先不再有这个歧义。
* 进度链（``kind='chain'``）是「每步一个完成日期」的定长数组，展开成
  ``steps_01 … steps_NN`` 若干个 DATE 列。步数由模块定义写死，是代码不是数据，
  以后加一步 ``ensure_km_schema()`` 会自动补列。
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from data import km


TABLE_PREFIX = "board_km_"

# 软删除标记列。读路径一律带 `deleted_at IS NULL`，写路径只置时间戳不真删。
DELETED_COLUMN = "deleted_at"

# 字段 kind → 列类型。enum 用 VARCHAR 不用 MySQL ENUM：选项来自 km.py，
# 改一个选项不该变成一次 ALTER，取值合法性由 routes_km 校验。
COLUMN_TYPES = {
    "text": "VARCHAR(255)",
    "longtext": "TEXT",
    "num": "DECIMAL(18,4)",
    "date": "DATE",
    "enum": "VARCHAR(64)",
}

# 台账自己的字段一律可空，必填由 routes_km 的 _check_required 判定并回 422。
# 放到 SQL 里做 NOT NULL，校验口径就有两处，且用户会收到 500 而不是「必填项未填」。
STRUCT_COLUMNS = (
    ("id", "BIGINT NOT NULL AUTO_INCREMENT"),
    ("row_key", "VARCHAR(64) NOT NULL"),
    ("project_code", "VARCHAR(64) NOT NULL"),
)
AUDIT_COLUMNS = (
    ("updated_by", "VARCHAR(64) NULL"),
    ("updated_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    ("created_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP"),
    # 与 board_dataset_rows 同一口径的软删除。删一个项目会连带清掉它的台账，
    # 真删之后 board_row_history 里那些留痕就成了断线的引用，捞也捞不回来。
    (DELETED_COLUMN, "DATETIME NULL"),
)


def table_name(module) -> str:
    return TABLE_PREFIX + module.key


def chain_columns(module, field) -> list[str]:
    """进度链展开成的列名，从 01 起编号，与 module.chain 的步序一一对应。"""
    return ["%s_%02d" % (field.key, i + 1) for i in range(len(module.chain))]


def field_columns(module) -> list[tuple[str, str, Any]]:
    """(列名, 列类型, 来源字段)。chain 字段展开成多列，来源字段是同一个。"""
    out: list[tuple[str, str, Any]] = []
    for field in module.fields:
        if field.kind == "chain":
            out.extend((name, "DATE", field) for name in chain_columns(module, field))
        else:
            out.append((field.key, COLUMN_TYPES.get(field.kind, "VARCHAR(255)"), field))
    return out


def create_statement(module) -> str:
    table = table_name(module)
    lines = ["  `%s` %s" % (name, kind) for name, kind in STRUCT_COLUMNS]
    lines += ["  `%s` %s NULL" % (name, kind) for name, kind, _f in field_columns(module)]
    lines += ["  `%s` %s" % (name, kind) for name, kind in AUDIT_COLUMNS]
    lines.append("  PRIMARY KEY (`id`)")
    lines.append("  UNIQUE KEY `uk_%s_row` (`row_key`)" % module.key)
    # 关键指标页一次只看一个项目，按项目代码取数是唯一的热路径。
    lines.append("  KEY `idx_%s_code` (`project_code`)" % module.key)
    return (
        "CREATE TABLE IF NOT EXISTS `%s` (\n%s\n) "
        "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='关键指标·%s'"
        % (table, ("," + chr(10)).join(lines), module.title.replace("'", ""))
    )


def all_statements() -> list[str]:
    return [create_statement(module) for module in km.MODULES]


def expected_columns(module) -> dict[str, str]:
    """列名 → 类型。``ensure_km_schema()` 拿它补齐已存在的表。

    deleted_at 是后加的列，14 张表都已经建好了，所以它也必须走这条补列路径，
    不能只写在 CREATE TABLE 里——那条语句带 IF NOT EXISTS，对已存在的表不生效。
    """
    columns = {name: kind for name, kind, _f in field_columns(module)}
    columns[DELETED_COLUMN] = "DATETIME"
    return columns


def row_to_columns(module, row: dict[str, Any]) -> dict[str, Any]:
    """应用层的一行（字段字典）→ 列值。``code`` 是项目代码，落到 project_code。"""
    values: dict[str, Any] = {"project_code": str(row.get("code") or "").strip()}
    for field in module.fields:
        if field.kind == "chain":
            steps = km.normalize_chain(row.get(field.key), len(module.chain))
            for name, step in zip(chain_columns(module, field), steps):
                values[name] = _date_or_none(step)
        elif field.kind == "date":
            values[field.key] = _date_or_none(row.get(field.key))
        elif field.kind == "num":
            values[field.key] = _num_or_none(row.get(field.key))
        else:
            text = row.get(field.key)
            values[field.key] = None if text is None else str(text)
    return values


def columns_to_row(module, record: dict[str, Any]) -> dict[str, Any]:
    """列值 → 应用层的一行，形状与 V8 存在 JSON 里时完全一致。"""
    row: dict[str, Any] = {"code": record.get("project_code") or ""}
    for field in module.fields:
        if field.kind == "chain":
            row[field.key] = [_date_text(record.get(name))
                              for name in chain_columns(module, field)]
        elif field.kind == "date":
            row[field.key] = _date_text(record.get(field.key))
        elif field.kind == "num":
            row[field.key] = _num_text(record.get(field.key))
        else:
            row[field.key] = record.get(field.key) or ""
    return row


# 日期列是真的 DATE 了，喂给它的必须是 MySQL 认的格式。旧系统用 JSON 存，
# 什么都塞得进去：实测有 4 个「2026.12.31」和 1 个「2026.11」。
_DATE_FULL = re.compile(r"^(\d{4})[-./](\d{1,2})[-./](\d{1,2})")
_DATE_MONTH = re.compile(r"^(\d{4})[-./](\d{1,2})$")


def parse_date(value) -> tuple[str | None, str]:
    """把松散日期归一成 ISO。返回 (ISO 或 None, 说明)。

    说明非空时表示这个值不是标准写法，调用方（迁移脚本）应当报出来——
    静默改写日期是最难查的那种错。
    """
    text = str(value or "").strip()
    if not text:
        return None, ""
    full = _DATE_FULL.match(text)
    if full:
        iso = "%04d-%02d-%02d" % tuple(int(g) for g in full.groups())
        return iso, "" if text[:10] == iso else "%s → %s" % (text, iso)
    month = _DATE_MONTH.match(text)
    if month:
        # 只有年月，日不详。取当月 1 日：锚点会早一点报警，不会漏报。
        iso = "%04d-%02d-01" % tuple(int(g) for g in month.groups())
        return iso, "%s 只精确到月，按 %s 处理" % (text, iso)
    return None, "%s 不是日期，已置空" % text


def _date_or_none(value):
    return parse_date(value)[0]


def _date_text(value) -> str:
    if value is None:
        return ""
    return value.isoformat() if hasattr(value, "isoformat") else str(value)[:10]


def _num_or_none(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _num_text(value) -> str:
    """DECIMAL 列 → 人当初填进去的那个写法。

    列类型是 DECIMAL(18,4)，直接 ``float()`` 回去，页面上「85」会变成「85.0」，
    而「0」变成假值 0.0。km.js 是照着 V8 把台账存成 JSON 时的**字符串**形状写的：
    表格 ``if (!v) return '—'``、表单 ``esc(row[k] || '')``——于是填 0 的那一格
    在表格里显示成「—」，重开编辑框是空的，再点一次保存就被空串顶掉（实测
    dos.pct 填 0 → 回读 0.0 → 重存变 NULL）。还原成字符串，两处都对。
    """
    if value is None:
        return ""
    try:
        return format(Decimal(str(value)).normalize(), "f")
    except (ArithmeticError, TypeError, ValueError):
        return str(value)
