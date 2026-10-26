# -*- coding: utf-8 -*-
"""到期预警规则（V8 需求 3）。

规则一律在服务端算，不在浏览器里算：可见范围的唯一防线在服务端，前端算
等于把判据交给浏览器；将来做钉钉工作通知定时推送时，同一套口径直接复用。

预警由日期锚点、完成状态和实际完成记录共同驱动。已兑现的计划不再提醒，
有效期与尚未完成的进度仍独立判断；同一台账行合并计数并保留全部原因。
"""
from __future__ import annotations

import datetime as _dt
import logging
import re

from data import km
from data.km import MODULES_BY_KEY, Module


LOGGER = logging.getLogger(__name__)

LEVEL_CRITICAL = "bad"      # 已过期 / 已过月
LEVEL_WARN = "warn"         # 临近到期
LEVEL_INFO = "gray"         # 锚点没填，无法预警

WARN_DAYS = 30              # 参比制剂：到期前 1 个月转黄
STALL_DAYS = 45             # 采购链最近一步完成超过这么久还没往下走，算停滞

_DATE_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
_MONTH_RE = re.compile(r"^(\d{4})-(\d{1,2})$")


def parse_date(value) -> _dt.date | None:
    """只认 YYYY-MM-DD；「—」「待定」这类占位一律当成没填。"""
    match = _DATE_RE.match(str(value or "").strip())
    if not match:
        return None
    try:
        return _dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def parse_month(value) -> tuple[int, int] | None:
    """只认 YYYY-MM，返回 (年, 月)。"""
    match = _MONTH_RE.match(str(value or "").strip())
    if not match:
        return None
    year, month = int(match.group(1)), int(match.group(2))
    return (year, month) if 1 <= month <= 12 else None


def _alert(level, module, code, row_key, title, detail):
    return {
        "level": level,
        "module": module.key,
        "moduleTitle": module.title,
        "icon": module.icon,
        "code": code,
        "rowKey": row_key,
        "title": title,
        "detail": detail,
    }


def _chain_label(module: Module) -> str:
    for f in module.fields:
        if f.kind == "chain":
            return f.label
    return "进度"


def _chain_alerts(module: Module, code: str, row_key: str, row: dict,
                  today: _dt.date, batch: str) -> list[dict]:
    """采购进度链的两条规则，都靠每一步的完成日期。

    2026-09-17 前进度链只存一个"完成到第几步"的计数，算不出停滞多久；
    改成每步各记完成日期之后才有下面这两条。
    """
    out: list[dict] = []
    if not module.chain:
        return out
    what = _chain_label(module)
    chain = km.normalize_chain(row.get(km.chain_field(module)), len(module.chain))
    dates = [parse_date(day) for day in chain]
    done = [i for i, day in enumerate(dates) if day and day <= today]

    # ① 跳步：后面的步骤填了日期，前面的没填 —— 台账与实际对不上。
    if done:
        gaps = [i for i in range(max(done)) if i not in done]
        if gaps:
            names = "、".join(f"第{i + 1}步「{module.chain[i]}」" for i in gaps[:3])
            out.append(_alert(LEVEL_WARN, module, code, row_key,
                              f"{batch} {what}有跳步",
                              f"{names}没填完成日期，但后面的步骤已经在走"))

    # ② 停滞：最近完成的一步离今天太久，链还没走完。
    if done and len(done) < len(module.chain):
        latest = max((dates[i] for i in done), default=None)
        if latest:
            idle = (today - latest).days
            if idle >= STALL_DAYS:
                nxt = min(i for i in range(len(module.chain)) if i not in done)
                level = LEVEL_CRITICAL if nxt == module.chain_gate else LEVEL_WARN
                out.append(_alert(level, module, code, row_key,
                                  f"{batch} {what}停滞 {idle} 天",
                                  f"最近完成 {latest.isoformat()}，"
                                  f"下一步是第{nxt + 1}步「{module.chain[nxt]}」"))
    return out


def _label_of(module: Module, field_key: str) -> str:
    for f in module.fields:
        if f.key == field_key:
            return f.label
    return field_key


def _row_name(module: Module, row: dict) -> str:
    """预警标题里用来点名这一行的值。"""
    key = km.label_field(module)
    text = str(row.get(key) or "").strip() if key else ""
    return text or "该记录"


def _completed_on(value, today: _dt.date) -> bool:
    day = parse_date(value)
    return day is not None and day <= today


def _fulfilled_anchors(module: Module, row: dict, today: _dt.date) -> set[str]:
    """只用实际日期/步骤兑现相应计划，不从备注或百分比猜完成。"""
    chain = km.normalize_chain(row.get(km.chain_field(module)), len(module.chain)) if module.chain else []

    def reached(index):
        # 后续步骤已完成也能证明此前里程碑已兑现；漏填前序日期仍由跳步规则提醒。
        return any(_completed_on(day, today) for day in chain[index:])

    if module.key == "ref" and reached(8):  # 签收
        return {"sug_arrival"}
    if module.key == "eq":
        return {"need_date", "promise_date"} if reached(9) else set()  # 到货即兑现到位/交期
    if module.key == "mat" and (_completed_on(row.get("arrived"), today) or reached(12)):
        return {"need_date", "eta"}
    if module.key == "pv" and row.get("status") in ("生产中", "偏差处理中"):
        return {"start"}
    if module.key == "be" and reached(13):  # 临床报告
        return {"end_plan"}
    return set()


def _generic_alerts(module: Module, code: str, row_key: str, row: dict,
                    today: _dt.date) -> list[dict]:
    """已完成事项消警；持续有效期、未完成计划和进度分别判断。"""
    if module.status_field and str(row.get(module.status_field) or "").strip() in module.done_states:
        return []
    actual = {"dev": "actual", "pv": "finish"}.get(module.key)
    if actual and _completed_on(row.get(actual), today):
        return []

    out: list[dict] = []
    name = _row_name(module, row)
    # 方法开发、非临床、稳定性在旧系统里就只有实际完成日、没有计划/截止日，
    # 锚点为空是如实登记，不是漏填——这类专项只按进度链预警。
    anchors = tuple(k for k in (module.anchor_field,) + module.extra_anchors if k)
    fulfilled = _fulfilled_anchors(module, row, today)
    for index, field_key in enumerate(anchors):
        if field_key in fulfilled:
            continue
        label = _label_of(module, field_key)
        when = parse_date(row.get(field_key))
        if when is None:
            # 次锚点没填不算问题（不是每行都有复验期）；主锚点没填必须点出来。
            if index == 0:
                out.append(_alert(LEVEL_INFO, module, code, row_key,
                                  f"{name} 未填{label}",
                                  "没有日期锚点，这一行不会自动提醒"))
            continue
        left = (when - today).days
        if left < 0:
            out.append(_alert(LEVEL_CRITICAL, module, code, row_key,
                              f"{name} 已过{label}",
                              f"{label} {when.isoformat()}，已过 {-left} 天"))
        elif left <= WARN_DAYS:
            out.append(_alert(LEVEL_WARN, module, code, row_key,
                              f"{name} {left} 天后到{label}",
                              f"{label} {when.isoformat()}"))

    if module.chain:
        out.extend(_chain_alerts(module, code, row_key, row, today, name))
    return out


# 各专项共用日期与进度规则，实际完成证据按对应业务里程碑消警。
RULES = {m.key: _generic_alerts for m in MODULES_BY_KEY.values() if m.enabled}

# 排序：红在前、黄次之、灰最后；同级按专项定义顺序、再按项目代码
_LEVEL_ORDER = {LEVEL_CRITICAL: 0, LEVEL_WARN: 1, LEVEL_INFO: 2}


def build_alerts(rows_by_dataset: dict[str, list[tuple[str, dict]]],
                 today: _dt.date | None = None) -> list[dict]:
    """把各台账的可见行算成预警清单。

    ``rows_by_dataset`` 的每一项都必须是**已按可见范围过滤过**的行，
    这里不再做权限判断——过滤发生在调用方，和其它接口保持同一条防线。
    """
    today = today or _dt.date.today()
    out: list[dict] = []
    for key, rule in RULES.items():
        module = MODULES_BY_KEY[key]
        for row_key, row in rows_by_dataset.get(module.dataset, []):
            code = str(row.get("code") or "").strip()
            try:
                reasons = rule(module, code, row_key, row, today)
                if reasons:
                    reasons.sort(key=lambda a: _LEVEL_ORDER.get(a["level"], 9))
                    item = dict(reasons[0])
                    item["reasons"] = [{k: reason[k] for k in ("level", "title", "detail")}
                                       for reason in reasons]
                    out.append(item)
            except Exception as exc:
                # 单行数据脏不该让整个铃铛挂掉，跳过这一行继续算其余的。
                # 但要留日志——这个 except 曾经把一个 AttributeError 吞成
                # 「一条预警都没有」，排查时完全看不出哪里错了。
                LOGGER.warning("km_alert_rule_failed module=%s row=%s error=%s: %s",
                               module.key, row_key, type(exc).__name__, exc)
                continue
    order = {m.key: i for i, m in enumerate(MODULES_BY_KEY.values())}
    out.sort(key=lambda a: (_LEVEL_ORDER.get(a["level"], 9),
                            order.get(a["module"], 99), a["code"]))
    return out


def counts(alerts: list[dict]) -> dict[str, int]:
    """角标用的分级计数。灰色（缺日期）不计入角标，只在面板里列出。"""
    result = {LEVEL_CRITICAL: 0, LEVEL_WARN: 0, LEVEL_INFO: 0}
    for item in alerts:
        result[item["level"]] = result.get(item["level"], 0) + 1
    result["badge"] = result[LEVEL_CRITICAL] + result[LEVEL_WARN]
    return result
