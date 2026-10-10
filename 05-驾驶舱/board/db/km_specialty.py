# -*- coding: utf-8 -*-
"""处方、稳定性及 FDA 独立章节的按项目存取。"""
from __future__ import annotations

import json

from data import km, km_stability
from db import engine, km_schema


FORMULATION_FIELDS = (
    "拟定处方组成", "参比处方组成", "专利申请与规避", "工艺路线示图", "拟考察项目", "批准批量",
)
STEP_FIELDS = ("equation", "mechanism", "process", "control_method", "risk")
FDA_INFO_FIELDS = (
    "inspection_type", "status", "notify_date", "insp_date", "actual_date",
    "inspector", "contact", "scope", "note",
)


def _json(value, default):
    if value is None:
        return default
    return json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value


def _date(value):
    return value.isoformat() if hasattr(value, "isoformat") else (value or "")


def _number(value):
    return km_schema._num_text(value)


def _history(cur, dataset, row_key, before, after, actor, actor_name):
    cur.execute("INSERT INTO `board_row_history` "
                "(`dataset`, `row_key`, `patch_before`, `patch_after`, `actor`, `actor_name`) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (dataset, row_key,
                 json.dumps(before, ensure_ascii=False, default=str) if before is not None else None,
                 json.dumps(after, ensure_ascii=False, default=str) if after is not None else None,
                 actor, actor_name))


def fetch_fda_info(code: str) -> dict:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_km_fda_info` WHERE `project_code` = %s", (code,))
            row = cur.fetchone()
    finally:
        conn.close()
    return {key: (_date(row[key]) if key.endswith("_date") else (row[key] or "")) if row else ""
            for key in FDA_INFO_FIELDS}


def save_fda_info(code: str, values: dict, *, actor: str, actor_name: str) -> dict:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_km_fda_info` WHERE `project_code` = %s FOR UPDATE", (code,))
            old = cur.fetchone()
            before = {key: (_date(old[key]) if key.endswith("_date") else (old[key] or ""))
                      for key in FDA_INFO_FIELDS} if old else None
            after = dict(before or {key: "" for key in FDA_INFO_FIELDS}, **values)
            columns = ", ".join("`%s`" % key for key in FDA_INFO_FIELDS)
            slots = ", ".join(["%s"] * (len(FDA_INFO_FIELDS) + 2))
            updates = ", ".join("`%s` = VALUES(`%s`)" % (key, key) for key in FDA_INFO_FIELDS)
            cur.execute("INSERT INTO `board_km_fda_info` (`project_code`, %s, `updated_by`) "
                        "VALUES (%s) ON DUPLICATE KEY UPDATE %s, `updated_by` = VALUES(`updated_by`)"
                        % (columns, slots, updates),
                        tuple([code] + [after[key] or None for key in FDA_INFO_FIELDS] + [actor]))
            _history(cur, "km_fda_info", "fda-info:" + code, before, after, actor, actor_name)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return after


def fetch_formula(code: str) -> dict:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_km_formula_profile` WHERE `project_code` = %s", (code,))
            profile = cur.fetchone()
            cur.execute("SELECT * FROM `board_km_formula_step` WHERE `project_code` = %s "
                        "AND `deleted_at` IS NULL ORDER BY `position`, `id`", (code,))
            steps = cur.fetchall()
    finally:
        conn.close()
    return {
        "form_type": profile["form_type"] or "" if profile else "",
        "synthesis_route": profile["synthesis_route"] or "" if profile else "",
        "formulation": _json(profile["formulation"], {}) if profile else {},
        "issues": _json(profile["issues"], []) if profile else [],
        "steps": [dict(rowKey=s["row_key"], position=s["position"],
                       **{key: s[key] or "" for key in STEP_FIELDS}) for s in steps],
        "updated_by": profile["updated_by"] or "" if profile else "",
        "updated_at": _date(profile["updated_at"]) if profile else "",
    }


def save_formula(code: str, values: dict, *, actor: str, actor_name: str) -> dict:
    """保存整份档案，步骤保留原 rowKey，删去的步骤仅软删。"""
    before = fetch_formula(code)
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `project_code` FROM `board_km_formula_profile` "
                        "WHERE `project_code` = %s FOR UPDATE", (code,))
            cur.fetchone()
            cur.execute("INSERT INTO `board_km_formula_profile` "
                        "(`project_code`, `form_type`, `synthesis_route`, `formulation`, `issues`, `updated_by`) "
                        "VALUES (%s, %s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE "
                        "`form_type` = VALUES(`form_type`), `synthesis_route` = VALUES(`synthesis_route`), "
                        "`formulation` = VALUES(`formulation`), `issues` = VALUES(`issues`), "
                        "`updated_by` = VALUES(`updated_by`)",
                        (code, values["form_type"] or None, values["synthesis_route"] or None,
                         json.dumps(values["formulation"], ensure_ascii=False),
                         json.dumps(values["issues"], ensure_ascii=False), actor))
            cur.execute("SELECT * FROM `board_km_formula_step` WHERE `project_code` = %s "
                        "AND `deleted_at` IS NULL FOR UPDATE", (code,))
            current = {s["row_key"]: s for s in cur.fetchall()}
            kept = set()
            steps = []
            for position, item in enumerate(values["steps"], 1):
                row_key = item.get("rowKey") or km.new_row_key()
                fields = [item.get(key) or "" for key in STEP_FIELDS]
                if row_key in current:
                    kept.add(row_key)
                    cur.execute("UPDATE `board_km_formula_step` SET `position` = %s, "
                                "`equation` = %s, `mechanism` = %s, `process` = %s, "
                                "`control_method` = %s, `risk` = %s, `updated_by` = %s "
                                "WHERE `row_key` = %s", tuple([position] + fields + [actor, row_key]))
                elif item.get("rowKey"):
                    raise ValueError("反应步骤不属于当前项目")
                else:
                    cur.execute("INSERT INTO `board_km_formula_step` "
                                "(`row_key`, `project_code`, `position`, `equation`, `mechanism`, "
                                "`process`, `control_method`, `risk`, `updated_by`) "
                                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                                tuple([row_key, code, position] + fields + [actor]))
                steps.append(dict(rowKey=row_key, position=position, **dict(zip(STEP_FIELDS, fields))))
            for row_key in current.keys() - kept:
                cur.execute("UPDATE `board_km_formula_step` SET `deleted_at` = NOW(), "
                            "`updated_by` = %s WHERE `row_key` = %s", (actor, row_key))
            after = dict(values, steps=steps)
            _history(cur, "km_formula_profile", "formula-profile:" + code, before, after, actor, actor_name)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return fetch_formula(code)


def fetch_stability_limits(code: str) -> list[dict]:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_km_stability_limit` WHERE `project_code` = %s "
                        "ORDER BY `id`", (code,))
            rows = cur.fetchall()
    finally:
        conn.close()
    return [dict(metric=r["metric"], unit=r["unit"] or "", basis=r["basis"] or "",
                 warning_lower=_number(r["warning_lower"]), warning_upper=_number(r["warning_upper"]),
                 shelf_lower=_number(r["shelf_lower"]), shelf_upper=_number(r["shelf_upper"]))
            for r in rows]


def save_stability_limit(code: str, item: dict, *, actor: str, actor_name: str) -> dict:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_km_stability_limit` WHERE `project_code` = %s "
                        "AND `metric` = %s FOR UPDATE", (code, item["metric"]))
            before = cur.fetchone()
            fields = ("unit", "warning_lower", "warning_upper", "shelf_lower", "shelf_upper", "basis")
            cur.execute("INSERT INTO `board_km_stability_limit` (`project_code`, `metric`, %s, `updated_by`) "
                        "VALUES (%s) ON DUPLICATE KEY UPDATE %s, `updated_by` = VALUES(`updated_by`)" % (
                            ", ".join("`%s`" % name for name in fields),
                            ", ".join(["%s"] * (len(fields) + 3)),
                            ", ".join("`%s` = VALUES(`%s`)" % (name, name) for name in fields)),
                        tuple([code, item["metric"]] + [
                            None if item.get(name) in (None, "") else item[name] for name in fields
                        ] + [actor]))
            _history(cur, "km_stability_limit", code + ":" + item["metric"],
                     dict(before) if before else None, item, actor, actor_name)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return item


def fetch_stability_points(code: str) -> list[dict]:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_km_stability_point` WHERE `project_code` = %s "
                        "ORDER BY `condition_key`, `batch`, `metric`, `month`", (code,))
            rows = cur.fetchall()
    finally:
        conn.close()
    return [dict(condition_key=r["condition_key"], batch=r["batch"], metric=r["metric"],
                 month=_number(r["month"]), value=_number(r["value"]), unit=r["unit"] or "",
                 standard_lower=_number(r["standard_lower"]),
                 standard_upper=_number(r["standard_upper"])) for r in rows]


def fetch_stability_alerts(codes: list[str]) -> list[dict]:
    if not codes:
        return []
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT p.`project_code`, p.`condition_key`, p.`batch`, p.`metric`, "
                        "p.`month`, p.`value`, p.`unit`, l.`warning_lower`, l.`warning_upper`, "
                        "l.`shelf_lower`, l.`shelf_upper` FROM `board_km_stability_point` p "
                        "LEFT JOIN `board_km_stability_limit` l ON l.`project_code` = p.`project_code` "
                        "AND l.`metric` = p.`metric` WHERE p.`project_code` IN (%s) "
                        "ORDER BY p.`project_code`, p.`condition_key`, p.`batch`, p.`metric`, p.`month`"
                        % ",".join(["%s"] * len(codes)), tuple(codes))
            rows = cur.fetchall()
    finally:
        conn.close()
    worst = {}
    rank = {"": 0, "warn": 1, "shelf": 2}
    for row in rows:
        level = km_stability.judge(row["value"], row)
        if not level:
            continue
        key = (row["project_code"], row["condition_key"], row["batch"], row["metric"])
        old = worst.get(key)
        if old is None or rank[level] > rank[old[0]] or \
                (rank[level] == rank[old[0]] and row["month"] > old[1]["month"]):
            worst[key] = (level, row)
    result = []
    module = km.MODULES_BY_KEY["stb"]
    for (code, condition, batch, metric), (level, row) in sorted(worst.items()):
        result.append(dict(level="bad" if level == "shelf" else "warn",
                           module="stb", moduleTitle=module.title, icon=module.icon,
                           code=code, rowKey=condition,
                           title="%s · %s · %s %s" % (metric, condition, batch,
                                                    "超货架期限度" if level == "shelf" else "触及警戒线"),
                           detail="%s 月实测 %s%s" % (_number(row["month"]),
                                                     _number(row["value"]), row["unit"] or "")))
    return result


def save_stability_points(code: str, items: list[dict], *, actor: str, actor_name: str) -> dict:
    created = updated = 0
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            for item in items:
                identity = (code, item["condition_key"], item["batch"], item["metric"], item["month"])
                cur.execute("SELECT * FROM `board_km_stability_point` WHERE `project_code` = %s "
                            "AND `condition_key` = %s AND `batch` = %s AND `metric` = %s "
                            "AND `month` = %s FOR UPDATE", identity)
                before = cur.fetchone()
                cur.execute("INSERT INTO `board_km_stability_point` "
                            "(`project_code`, `condition_key`, `batch`, `metric`, `month`, `value`, "
                            "`unit`, `standard_lower`, `standard_upper`, `updated_by`) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                            "ON DUPLICATE KEY UPDATE `value` = VALUES(`value`), `unit` = VALUES(`unit`), "
                            "`standard_lower` = VALUES(`standard_lower`), "
                            "`standard_upper` = VALUES(`standard_upper`), `updated_by` = VALUES(`updated_by`)",
                            tuple(list(identity) + [item["value"], item.get("unit") or None,
                                                    item.get("standard_lower"), item.get("standard_upper"), actor]))
                updated += bool(before)
                created += not bool(before)
                _history(cur, "km_stability_point", ":".join(map(str, identity)),
                         dict(before) if before else None, item, actor, actor_name)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"created": created, "updated": updated}


def fetch_stability_analyses(code: str) -> list[dict]:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_km_stability_analysis` WHERE `project_code` = %s "
                        "ORDER BY `condition_key`, `batch`, `metric`", (code,))
            rows = cur.fetchall()
    finally:
        conn.close()
    return [dict(condition_key=r["condition_key"], batch=r["batch"], metric=r["metric"],
                 anomaly=r["anomaly"] or "", cause=r["cause"] or "", action=r["action"] or "",
                 updated_by=r["updated_by"] or "", updated_at=_date(r["updated_at"])) for r in rows]


def save_stability_analysis(code: str, item: dict, *, actor: str, actor_name: str) -> dict:
    identity = (code, item["condition_key"], item["batch"], item["metric"])
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_km_stability_analysis` WHERE `project_code` = %s "
                        "AND `condition_key` = %s AND `batch` = %s AND `metric` = %s FOR UPDATE", identity)
            before = cur.fetchone()
            cur.execute("INSERT INTO `board_km_stability_analysis` "
                        "(`project_code`, `condition_key`, `batch`, `metric`, `anomaly`, `cause`, `action`, `updated_by`) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE "
                        "`anomaly` = VALUES(`anomaly`), `cause` = VALUES(`cause`), "
                        "`action` = VALUES(`action`), `updated_by` = VALUES(`updated_by`)",
                        tuple(list(identity) + [item["anomaly"], item["cause"], item["action"], actor]))
            _history(cur, "km_stability_analysis", ":".join(identity),
                     dict(before) if before else None, item, actor, actor_name)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return item
