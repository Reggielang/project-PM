# -*- coding: utf-8 -*-
"""到期预警规则（V8 需求 3）。

字段名一律用 8765 真实 schema 的 key（``exp_date`` / ``deadline`` / ``steps``…），
不是我方拟稿。每条用例都把"今天"钉死，不依赖运行日期。
"""
from __future__ import annotations

import datetime as dt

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
