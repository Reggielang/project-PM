# -*- coding: utf-8 -*-
"""关键节点底单：主键、字段白名单、值域，以及主键迁移脚本。

nodes 原来是只读的死数据（装载时灌进去，页面上只显示不编辑），这一批改动把它变成
第 10 张底单。开放编辑之前必须先换主键：原来的 row_key 是 ``#0``…``#264``，也就是
导入行序，在中间插一行会把它后面每一行的身份都挪一位。

这里守三件事：
1. 主键是 ``项目代码|节点序号``，不再是行序号；
2. 节点序号只收 ≥1 的整数——``X|1`` 和 ``X|1.0`` 是两个主键，同一个节点会建出两行；
3. 状态值域和看板画时间轴的配色表（NODE_COL）一致，落进表外的值那一条就是无色的。
"""
from __future__ import annotations

import json

import pytest

from data.datasets import (
    DATASETS_BY_NAME,
    EDITABLE_FIELDS,
    field_error,
    patch_errors,
    row_key_for,
)
from data.payload import EDITABLE_DATASETS
from scripts.migrate_node_keys import canon, normalized, plan


NODE = DATASETS_BY_NAME["nodes"]


def a_row(**over):
    row = {"code": "IF145", "seq": 3, "node": "PV", "st": "2026-01-31", "stp": "月",
           "en": "2026-06-30", "enp": "月", "status": "进行中", "statusRaw": "",
           "bud": 120.5, "spend": 30.0, "owner": "张瑜", "mentor": "刘云龙",
           "raw": "2026.01~2026.06"}
    row.update(over)
    return row


# ---------- 1. 主键 ----------

def test_row_key_is_code_and_seq_not_row_order():
    assert NODE.key_fields == ("code", "seq")
    assert row_key_for(NODE, a_row(), 7) == "IF145|3"


def test_same_project_different_seq_are_different_rows():
    first = row_key_for(NODE, a_row(seq=1), 0)
    second = row_key_for(NODE, a_row(seq=2), 1)
    assert first != second


def test_inserting_a_node_does_not_move_the_others():
    """原来按行序号生成主键时，在前面插一行，后面每一行的身份都挪一位。

    这是开放新增之前必须换主键的全部理由：改的是 A 行、写进去的是 B 行，
    而页面上完全看不出来。
    """
    before = [a_row(seq=1), a_row(seq=2)]
    after = [a_row(seq=1), a_row(seq=3, node="新插入的节点"), a_row(seq=2)]
    keys_before = [row_key_for(NODE, row, i) for i, row in enumerate(before)]
    keys_after = [row_key_for(NODE, row, i) for i, row in enumerate(after)]
    for key in keys_before:
        assert key in keys_after


def test_nodes_is_editable_end_to_end():
    """三处登记缺一处，编辑就在不同的地方失败，而且都不报「没登记」。"""
    assert "nodes" in EDITABLE_DATASETS          # 下发 rowKeys / rowVersions
    assert EDITABLE_FIELDS.get("nodes")          # 写侧字段白名单


def test_primary_key_fields_are_not_writable():
    """改 code 或 seq 等于把这一行换成另一行，覆盖层和底单行就此对不上。"""
    assert "code" not in EDITABLE_FIELDS["nodes"]
    assert "seq" not in EDITABLE_FIELDS["nodes"]


# ---------- 2. 节点序号 ----------

@pytest.mark.parametrize("seq, ok", [
    (1, True), (30, True), (999, True),
    (1.0, True),     # 整数值的浮点放行，但主键要按整数拼，见下一条
    (0, False),      # row_key_for 用 `值 or ""`，0 会被当空值退回行序号
    (-1, False), (1000, False), ("3", False), (True, False), (None, True),
    (1.5, False),    # 真小数：取整会和 1 号节点撞成同一行
])
def test_seq_only_takes_positive_integers(seq, ok):
    assert (field_error("nodes", "seq", seq) == "") is ok


def test_integer_and_integral_float_build_the_same_row_key():
    """装载时从 Excel 读出来的序号是 1.0，浏览器发上来的是 1。

    ``field_error`` 两者都放行（int 规则判的是 ``float(v) != int(v)``，1.0 过得去），
    所以挡不住的这一步必须由主键收口：拼不成同一个主键的话，同一条节点会建出两行，
    页面上一模一样，谁也覆盖不了谁。
    """
    assert field_error("nodes", "seq", 1.0) == ""          # 验证挡不住这一层
    assert row_key_for(NODE, a_row(seq=1.0), 0) == row_key_for(NODE, a_row(seq=1), 0)
    assert row_key_for(NODE, a_row(seq=1.0), 0) == "IF145|1"


def test_key_canonicalisation_does_not_break_text_keys():
    """别的底单的主键是文本，不能被数字那条规则碰到。"""
    projects = DATASETS_BY_NAME["projects"]
    assert row_key_for(projects, {"code": "HY-2003-X1"}, 0) == "HY-2003-X1"
    monthly = DATASETS_BY_NAME["monthly"]
    assert row_key_for(monthly, {"code": "LA114", "ym": "2026-08"}, 0) == "LA114|2026-08"


# ---------- 3. 值域与格式 ----------

@pytest.mark.parametrize("status", ["待启动", "未启动", "计划中", "进行中", "已完成", "未完成", "暂停"])
def test_status_accepts_every_colour_the_timeline_can_draw(status):
    assert field_error("nodes", "status", status) == ""


def test_status_rejects_values_the_timeline_cannot_colour():
    assert field_error("nodes", "status", "滞后") != ""


@pytest.mark.parametrize("field", ["st", "en"])
def test_planned_dates_must_be_real_dates(field):
    assert field_error("nodes", field, "2026-06-30") == ""
    assert field_error("nodes", field, "2026-02-30") != ""   # 正则过得去，日子不存在
    assert field_error("nodes", field, "2026.06") != ""
    assert field_error("nodes", field, "") == ""             # 清空是正常操作


@pytest.mark.parametrize("prec", ["月", "日"])
def test_date_precision_is_limited_to_month_or_day(prec):
    assert field_error("nodes", "stp", prec) == ""
    assert field_error("nodes", "enp", prec) == ""


def test_date_precision_rejects_anything_else():
    assert field_error("nodes", "stp", "季度") != ""


def test_budget_and_spend_take_numbers_only():
    assert patch_errors("nodes", {"bud": 1275.0, "spend": 0.0}) == {}
    assert "bud" in patch_errors("nodes", {"bud": "一千二百七十五"})
    assert "bud" in patch_errors("nodes", {"bud": -1})        # 预算没有负数
    assert patch_errors("nodes", {"spend": -45.84}) == {}     # 支出有冲销


def test_st_and_en_rules_do_not_leak_to_other_datasets():
    """st / en 是两个字母的通名，规则用带前缀的键登记，别的底单不该被日期规则误伤。"""
    assert field_error("issues", "st", "随便写的一句话") == ""


# ---------- 4. 迁移脚本 ----------

def test_canon_tells_one_apart_from_one_point_zero():
    """dict 比不出来：`{"seq": 1} == {"seq": 1.0}` 在 Python 里是 True。

    比不出来的后果是两处同时说谎——预检报「0 行需要改写」，迁完的回读核对全绿。
    """
    assert {"seq": 1} == {"seq": 1.0}
    assert canon({"seq": 1}) != canon({"seq": 1.0})


def test_normalized_turns_integral_floats_into_ints():
    assert normalized({"seq": 1.0})["seq"] == 1
    assert type(normalized({"seq": 1.0})["seq"]) is int


def test_normalized_leaves_non_integral_floats_for_the_checker():
    """1.5 不该被悄悄取整成 1——那会和真正的 1 号节点撞成同一个主键。"""
    assert normalized({"seq": 1.5})["seq"] == 1.5


def _db_row(old_key, payload, index=0):
    return {"id": index + 1, "old_key": old_key, "row_index": index,
            "payload": json.loads(json.dumps(payload))}


def test_plan_maps_row_order_keys_to_composite_keys():
    rows = [_db_row("#0", a_row(seq=1.0), 0), _db_row("#1", a_row(seq=2.0), 1)]
    planned, problems = plan(rows)
    assert problems == []
    assert [item["new_key"] for item in planned] == ["IF145|1", "IF145|2"]
    assert all(item["payload_changed"] for item in planned)   # seq 1.0 → 1


def test_plan_refuses_to_run_on_colliding_keys():
    rows = [_db_row("#0", a_row(seq=1.0), 0), _db_row("#1", a_row(seq=1.0), 1)]
    _planned, problems = plan(rows)
    assert any("主键冲突" in line for line in problems)


def test_plan_refuses_rows_without_a_project_code():
    """代码为空、序号还在时，主键拼出来是 '|3' —— 没有 # 前缀，看着还挺正常，

    但所有空代码的 3 号节点会撞成同一行。所以不能只靠「退回行序号」那条检查兜底。
    """
    rows = [_db_row("#0", a_row(code=""), 0)]
    planned, problems = plan(rows)
    assert planned[0]["new_key"] == "|3"
    assert any("项目代码是空的" in line for line in problems)


def test_plan_refuses_rows_that_fall_back_to_row_order():
    """主键字段全空时 row_key_for 退回行序号。带着 # 开头的主键落库，这次迁移就白做了。"""
    rows = [_db_row("#0", a_row(code="", seq=None), 0)]
    _planned, problems = plan(rows)
    assert any("退回了行序号" in line for line in problems)


def test_plan_refuses_non_integral_sequence_numbers():
    rows = [_db_row("#0", a_row(seq=1.5), 0)]
    _planned, problems = plan(rows)
    assert any("节点序号" in line for line in problems)
