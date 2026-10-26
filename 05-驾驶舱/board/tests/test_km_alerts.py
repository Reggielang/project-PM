# -*- coding: utf-8 -*-
"""到期预警规则（V8 需求 3）。

字段名一律用 8765 真实 schema 的 key（``exp_date`` / ``deadline`` / ``steps``…），
不是我方拟稿。每条用例都把"今天"钉死，不依赖运行日期。
"""
from __future__ import annotations

import datetime as dt

import pytest

from data import alerts, km


TODAY = dt.date(2026, 9, 17)


def steps(total, *pairs):
    """steps(10, 1, "2026-03-01", 2, "2026-03-20") → 定长完成日期数组。"""
    out = [""] * total
    for step, day in zip(pairs[::2], pairs[1::2]):
        out[step - 1] = day
    return out


def _ref(**kw):
    row = {"code": "AB300", "batch_no": "第1批", "exp_date": "", "sug_arrival": "",
           "permit_eta": "", "steps": [""] * 10}
    row.update(kw)
    return {"km_ref": [("km-1", row)]}


def _bn(**kw):
    row = {"code": "SE322", "title": "参比制剂到货时间", "owner": "牛坡",
           "deadline": "", "status": "未解决"}
    row.update(kw)
    return {"km_bottleneck": [("km-2", row)]}


def _row(dataset, **kw):
    return {dataset: [("km-9", kw)]}


# ---------- 日期解析 ----------

def test_only_iso_dates_parse():
    assert alerts.parse_date("2027-06-30") == dt.date(2027, 6, 30)
    assert alerts.parse_date("2027-6-3") == dt.date(2027, 6, 3)
    # 台账里的占位符一律当成没填，不能当成日期
    for junk in ("—", "", None, "待定", "2027/06/30", "2027-13-01", "2027-02-30"):
        assert alerts.parse_date(junk) is None


# ---------- 主锚点：过期 / 临近 / 未填 ----------

def test_expired_anchor_is_critical():
    items = alerts.build_alerts(_ref(exp_date="2026-08-01"), today=TODAY)
    assert [i["level"] for i in items] == ["bad"]
    assert items[0]["title"] == "第1批 已过有效期至"
    assert "已过 47 天" in items[0]["detail"]


def test_anchor_within_a_month_is_a_warning():
    items = alerts.build_alerts(_ref(exp_date="2026-10-10"), today=TODAY)
    assert [i["level"] for i in items] == ["warn"]
    assert "23 天后到有效期至" in items[0]["title"]


def test_anchor_beyond_a_month_is_quiet():
    assert alerts.build_alerts(_ref(exp_date="2027-06-30"), today=TODAY) == []


def test_missing_anchor_is_reported_as_info_not_silence():
    """锚点没填必须单独列出来，否则填报人会以为「填了就会提醒」。"""
    items = alerts.build_alerts(_ref(exp_date=""), today=TODAY)
    assert [i["level"] for i in items] == ["gray"]
    assert "不会自动提醒" in items[0]["detail"]


def test_the_alert_thresholds_match_the_original_system():
    """8765 的 schema 在 exp_date 上写明「到期前 1 个月自动预警，过期报 P1」。"""
    assert alerts.WARN_DAYS == 30
    note = [f.hint for f in km.MODULES_BY_KEY["ref"].fields if f.key == "exp_date"][0]
    assert "到期前 1 个月" in note and "P1" in note


# ---------- 次锚点 ----------

def test_a_secondary_anchor_also_alerts():
    """参比制剂除有效期至外，建议到货日同样会报。"""
    items = alerts.build_alerts(
        _ref(exp_date="2027-06-30", sug_arrival="2026-08-20"), today=TODAY)
    assert [i["level"] for i in items] == ["bad"]
    assert "已过建议到货日" in items[0]["title"]


def test_a_missing_secondary_anchor_is_not_nagged():
    """不是每行都填建议到货日，次锚点空着不该刷屏。"""
    assert alerts.build_alerts(_ref(exp_date="2027-06-30", sug_arrival=""), today=TODAY) == []


# ---------- 状态机 ----------

def test_a_finished_row_stops_alerting():
    """已解决的瓶颈即使过了目标解决日也不该再响。"""
    assert alerts.build_alerts(_bn(deadline="2025-01-01", status="已解决"), today=TODAY) == []
    assert alerts.build_alerts(_bn(deadline="2025-01-01", status="解决中"), today=TODAY) != []


def test_bottleneck_uses_the_real_date_anchor():
    """真实 schema 的目标解决日是 date，不是月份。"""
    items = alerts.build_alerts(_bn(deadline="2026-06-30"), today=TODAY)
    assert [i["level"] for i in items] == ["bad"]
    assert "参比制剂到货时间 已过目标解决日" == items[0]["title"]


# ---------- 进度链 ----------

def test_a_gap_in_the_chain_is_flagged():
    """后面的步骤填了日期、前面的没填——台账和实际对不上。"""
    items = alerts.build_alerts(
        _ref(exp_date="2027-06-30", steps=steps(10, 1, "2026-08-01", 3, "2026-09-10")),
        today=TODAY)
    assert [i["level"] for i in items] == ["warn"]
    assert "采购进度有跳步" in items[0]["title"]
    assert "第2步「供应商比价」" in items[0]["detail"]


def test_a_stalled_chain_names_the_next_step():
    """有了每步完成日期才算得出停滞多久。"""
    items = alerts.build_alerts(
        _ref(exp_date="2027-06-30", steps=steps(10, 1, "2026-01-05", 2, "2026-02-10")),
        today=TODAY)
    assert [i["level"] for i in items] == ["warn"]
    assert "停滞 219 天" in items[0]["title"]
    assert "第3步「签订合同」" in items[0]["detail"]


def test_stalling_right_before_the_import_permit_is_critical():
    """卡在「进口批件下发」前面最要命：批件不下来后面六步都动不了。"""
    items = alerts.build_alerts(
        _ref(exp_date="2027-06-30",
             steps=steps(10, 1, "2026-01-05", 2, "2026-01-20", 3, "2026-02-01", 4, "2026-02-10")),
        today=TODAY)
    assert [i["level"] for i in items] == ["bad"]
    assert "第5步「进口批件下发」" in items[0]["detail"]


def test_a_finished_chain_never_stalls():
    full = ["2026-0%d-01" % i if i < 10 else "2026-09-15" for i in range(1, 11)]
    assert alerts.build_alerts(_ref(exp_date="2027-06-30", steps=full), today=TODAY) == []


def test_the_equipment_chain_reuses_the_stall_rule():
    """设备链卡在「付款」时升红——和参比制剂卡在批件是一个道理。"""
    items = alerts.build_alerts(
        _row("km_equipment", code="AB300", name="注射笔自动组装线",
             need_date="2027-01-01",
             steps=steps(12, 1, "2025-11-20", 2, "2026-01-15", 3, "2026-02-28",
                         4, "2026-04-10", 5, "2026-05-20", 6, "2026-06-30")),
        today=TODAY)
    assert [i["level"] for i in items] == ["bad"]
    assert "建设进度停滞" in items[0]["title"]
    assert "第7步「付款」" in items[0]["detail"]


def test_the_chain_field_key_comes_from_the_schema():
    """真实 schema 里链字段叫 steps，不能再硬编码 chain。"""
    assert km.chain_field(km.MODULES_BY_KEY["ref"]) == "steps"
    assert km.chain_field(km.MODULES_BY_KEY["bn"]) == ""


# ---------- 没有日期锚点的专项 ----------

def test_modules_without_a_deadline_column_produce_no_date_alerts():
    """方法开发 / 非临床 / 稳定性在旧系统里就只有实际完成日，没有计划日。

    锚点为空是如实登记，不是漏填；这类专项不该冒出「未填锚点」的灰条。
    """
    for key in ("mth", "nc", "stb"):
        module = km.MODULES_BY_KEY[key]
        assert module.anchor_field == "", key
        assert alerts.build_alerts(
            _row(module.dataset, code="AB300", name="x", type="x"), today=TODAY) == []


# ---------- 排序与计数 ----------

def test_critical_sorts_before_warning_before_info():
    grouped = {}
    grouped.update(_ref(exp_date="2026-10-10"))          # warn
    grouped.update(_bn(deadline="2026-06-30"))           # bad
    grouped["km_ref"].append(("km-3", {"code": "GO086-1", "batch_no": "第2批", "exp_date": ""}))
    levels = [i["level"] for i in alerts.build_alerts(grouped, today=TODAY)]
    assert levels == ["bad", "warn", "gray"]


def test_badge_excludes_missing_anchor_rows():
    """角标只数真正到期的，缺日期的只在面板里列出，不该把角标撑大。"""
    assert alerts.counts(alerts.build_alerts(_ref(exp_date=""), today=TODAY))["badge"] == 0
    assert alerts.counts(alerts.build_alerts(_ref(exp_date="2026-08-01"), today=TODAY))["badge"] == 1


def test_a_dirty_row_does_not_break_the_whole_bell():
    grouped = {"km_ref": [("km-1", {"code": "X", "exp_date": "2027-06-30",
                                    "steps": {"unexpected": "shape"}}),
                          ("km-2", {"code": "AB300", "batch_no": "第1批",
                                    "exp_date": "2026-08-01"})]}
    items = alerts.build_alerts(grouped, today=TODAY)
    assert [i["code"] for i in items] == ["AB300"]


def test_every_open_module_has_a_rule():
    for module in km.MODULES:
        if module.enabled:
            assert module.key in alerts.RULES, module.key


# ---------- 完成证据与同一事项合并 ----------

@pytest.mark.parametrize("key,status", [
    ("frm", "已完成"), ("frm", "不适用"), ("pv", "已完成"),
    ("dos", "已定稿"), ("dos", "不适用"),
    ("dev", "已定稿"), ("dev", "不适用"),
    ("fda", "已完成"), ("fda", "不适用"),
])
def test_terminal_status_clears_even_missing_or_overdue_deadlines(key, status):
    m = km.MODULES_BY_KEY[key]
    for deadline in ("", "2020-01-01"):
        assert alerts.build_alerts(_row(m.dataset, code="AB300", status=status,
                                       **{m.anchor_field: deadline}), today=TODAY) == []


@pytest.mark.parametrize("key,actual", [("dev", "actual"), ("pv", "finish")])
def test_actual_completion_clears_execution_alerts(key, actual):
    m = km.MODULES_BY_KEY[key]
    row = {m.anchor_field: "2020-01-01", actual: "2026-09-10", "status": "进行中"}
    assert alerts.build_alerts(_row(m.dataset, code="AB300", **row), today=TODAY) == []
    for invalid in ("待定", "2026-02-30", "2027-01-01"):
        row[actual] = invalid
        items = alerts.build_alerts(_row(m.dataset, code="AB300", **row), today=TODAY)
        assert len(items) == 1
        assert items[0]["level"] == "bad"
        assert "实际完成日" not in items[0]["title"]


@pytest.mark.parametrize("key", ["dos", "dev", "fda", "frm", "rp"])
def test_progress_or_notes_do_not_replace_completion_evidence(key):
    m = km.MODULES_BY_KEY[key]
    items = alerts.build_alerts(_row(m.dataset, code="AB300", status="进行中",
                                    pct=100, note="已完成", progress="已完成",
                                    **{m.anchor_field: "2020-01-01"}), today=TODAY)
    assert items[0]["level"] == "bad"


def test_material_arrival_clears_delivery_dates_but_keeps_remaining_chain_stall():
    row = dict(code="AB300", name="物料", need_date="2020-01-01", eta="2020-01-01",
               arrived="2026-01-01", steps=["2026-01-01"] * 13 + [""])
    items = alerts.build_alerts(_row("km_material", **row), today=TODAY)
    assert len(items) == 1
    assert "停滞" in items[0]["title"]
    assert "登记关联/备案" in items[0]["detail"]
    row["steps"][-1] = "2026-09-10"
    assert alerts.build_alerts(_row("km_material", **row), today=TODAY) == []


def test_reference_receipt_clears_arrival_but_preserves_expiry():
    items = alerts.build_alerts(
        _ref(exp_date="2020-01-01", sug_arrival="2020-01-01",
             steps=["2026-09-10"] * 10), today=TODAY)
    assert len(items) == 1
    assert items[0]["title"] == "第1批 已过有效期至"
    assert len(items[0]["reasons"]) == 1


def test_clinical_report_step_clears_end_plan_but_preserves_approval_expiry():
    items = alerts.build_alerts(_row("km_clinical", code="AB300", name="BE",
        ec_expiry="2020-01-01", end_plan="2020-01-01",
        steps=["2026-09-10"] * 14), today=TODAY)
    assert len(items) == 1
    assert items[0]["title"].endswith("已过批件到期日")
    assert len(items[0]["reasons"]) == 1


@pytest.mark.parametrize("status", ["生产中", "偏差处理中"])
def test_started_production_clears_start_date(status):
    assert alerts.build_alerts(_row("km_pv", code="AB300", status=status,
        start="2020-01-01", steps=["2026-09-10"] * 4), today=TODAY) == []


def test_preproduction_approvals_alone_do_not_mean_production_has_started():
    items = alerts.build_alerts(_row("km_pv", code="AB300", status="未开始",
        start="2020-01-01", steps=["2026-09-10"] * 4), today=TODAY)
    assert items[0]["level"] == "bad"


def test_completed_equipment_clears_old_delivery_dates():
    assert alerts.build_alerts(_row("km_equipment", code="AB300",
        need_date="2020-01-01", promise_date="2020-01-01",
        steps=["2026-09-10"] * 12), today=TODAY) == []


def test_each_ledger_row_counts_once_with_all_reasons_and_worst_severity():
    row = dict(code="AB300", name="注射笔", need_date="2026-09-20",
               promise_date="2026-01-01", steps=["2026-01-01"] * 6 + [""] * 6)
    items = alerts.build_alerts(_row("km_equipment", **row), today=TODAY)
    assert len(items) == 1
    assert items[0]["rowKey"] == "km-9"
    assert items[0]["level"] == "bad"
    reasons = items[0]["reasons"]
    assert len(reasons) == 3
    assert {r["level"] for r in reasons} == {"bad", "warn"}
    assert any("停滞" in r["title"] for r in reasons)
    assert any("供应商承诺交期" in r["title"] for r in reasons)
    assert any("需求到位日期" in r["title"] for r in reasons)
    assert alerts.counts(items) == {"bad": 1, "warn": 0, "gray": 0, "badge": 1}
    items = alerts.build_alerts({"km_equipment": [("one", row), ("two", row)]}, today=TODAY)
    assert len(items) == 2


def test_equipment_receipt_clears_both_dates_but_not_installation_stall():
    row = dict(code="AB300", name="产线", need_date="2020-01-01", promise_date="2020-01-01",
               steps=["2026-01-01"] * 10 + [""] * 2)
    items = alerts.build_alerts(_row("km_equipment", **row), today=TODAY)
    assert len(items) == 1
    assert "停滞" in items[0]["title"]
    assert "安装调试" in items[0]["detail"]
    assert len(items[0]["reasons"]) == 1
    row["steps"][9] = ""  # FAT发货不等于到货，仍须保留两个日期原因。
    items = alerts.build_alerts(_row("km_equipment", **row), today=TODAY)
    assert len(items[0]["reasons"]) == 3


@pytest.mark.parametrize("day", ["待定", "2026-02-30", "2027-01-01"])
def test_invalid_or_future_step_is_not_completion_evidence(day):
    items = alerts.build_alerts(_row("km_equipment", code="AB300",
        need_date="2020-01-01", promise_date="2020-01-01",
        steps=[day] * 12), today=TODAY)
    assert len(items) == 1
    assert len(items[0]["reasons"]) == 2
    assert items[0]["level"] == "bad"
