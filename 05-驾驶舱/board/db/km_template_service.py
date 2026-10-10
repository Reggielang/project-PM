# -*- coding: utf-8 -*-
"""标准清单的预览、原子替换与批次恢复。"""
from __future__ import annotations

import hashlib
import json

from pymysql.err import OperationalError

from data import km, km_templates
from db import engine, km_schema


TEMPLATE_VERSION = "8765-2026-10-09"
TEMPLATE_MODULES = frozenset(("frm", "dos", "dev", "fda"))


class TemplateConflict(Exception):
    pass


def _scope(module_key: str, market: str) -> str:
    if module_key not in TEMPLATE_MODULES:
        raise ValueError("该专项没有标准清单")
    if module_key == "dos":
        if market not in km_templates.DOSSIER_SEED:
            raise ValueError("申报市场必须是中国、美国或欧洲")
        return market
    return ""


def _digest(rows: list[dict]) -> str:
    raw = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _current(cur, module, code: str, scope: str, *, lock: bool) -> list[dict]:
    where = "`project_code` = %s AND `deleted_at` IS NULL"
    params = [code]
    if module.key == "dos":
        where += " AND `market` = %s"
        params.append(scope)
    sql = "SELECT * FROM `%s` WHERE %s ORDER BY `id`%s" % (
        km_schema.table_name(module), where, " FOR UPDATE" if lock else "")
    cur.execute(sql, tuple(params))
    return [dict(rowKey=r["row_key"], values=km_schema.columns_to_row(module, r))
            for r in cur.fetchall()]


def _drafts(module_key: str, *, market: str, form: str, due: str, markets) -> list[dict]:
    return km_templates.seed_rows(module_key, market=market, form=form, due=due, markets=markets)


def preview(module_key: str, code: str, *, market: str = "", form: str = "",
            due: str = "", markets=()) -> dict:
    scope = _scope(module_key, market)
    drafts = _drafts(module_key, market=market, form=form, due=due, markets=markets)
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            old = _current(cur, km.MODULES_BY_KEY[module_key], code, scope, lock=False)
    finally:
        conn.close()
    return {"existing": len(old), "new": len(drafts), "etag": _digest({"old": old, "drafts": drafts}),
            "templateVersion": TEMPLATE_VERSION, "rows": drafts}


def list_batches(module_key: str, code: str, *, market: str = "") -> list[dict]:
    scope = _scope(module_key, market)
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `id`, `actor_name`, `created_at`, `restored_at`, "
                        "JSON_LENGTH(`before_rows`) AS `existing_count`, "
                        "JSON_LENGTH(`new_row_keys`) AS `new_count` "
                        "FROM `board_km_template_batch` WHERE `project_code` = %s "
                        "AND `module_key` = %s AND `scope_key` = %s "
                        "ORDER BY `id` DESC LIMIT 20", (code, module_key, scope))
            rows = cur.fetchall()
    finally:
        conn.close()
    return [dict(batchId=r["id"], actor=r["actor_name"] or "",
                 createdAt=r["created_at"].isoformat(),
                 restored=bool(r["restored_at"]), existing=r["existing_count"],
                 new=r["new_count"]) for r in rows]


def replace(module_key: str, code: str, *, market: str = "", form: str = "",
            due: str = "", markets=(), etag: str, actor: str, actor_name: str = "") -> dict:
    scope = _scope(module_key, market)
    module = km.MODULES_BY_KEY[module_key]
    drafts = _drafts(module_key, market=market, form=form, due=due, markets=markets)
    table = km_schema.table_name(module)
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT IGNORE INTO `board_km_template_scope` "
                        "(`project_code`, `module_key`, `scope_key`) VALUES (%s, %s, %s)",
                        (code, module_key, scope))
            cur.execute("SELECT `revision` FROM `board_km_template_scope` WHERE "
                        "`project_code` = %s AND `module_key` = %s AND `scope_key` = %s FOR UPDATE",
                        (code, module_key, scope))
            cur.fetchone()
            old = _current(cur, module, code, scope, lock=True)
            before_digest = _digest(old)
            if _digest({"old": old, "drafts": drafts}) != etag:
                raise TemplateConflict("清单在预览后已变化，请重新预览。")
            # 批次记录和每行留痕都在同一事务中；任一步失败统一回滚。
            for item in old:
                cur.execute("UPDATE `%s` SET `deleted_at` = NOW(), `updated_by` = %%s "
                            "WHERE `row_key` = %%s" % table, (actor, item["rowKey"]))
                _history(cur, module.dataset, item["rowKey"], item["values"], None, actor, actor_name)
            created = []
            for draft in drafts:
                row_key = km.new_row_key()
                row = dict(draft, code=code)
                values = km_schema.row_to_columns(module, row)
                names = list(values)
                cur.execute("INSERT INTO `%s` (`row_key`, %s, `updated_by`) VALUES (%s)" % (
                    table, ", ".join("`%s`" % name for name in names),
                    ", ".join(["%s"] * (len(names) + 2))),
                    tuple([row_key] + [values[name] for name in names] + [actor]))
                _history(cur, module.dataset, row_key, None, row, actor, actor_name)
                created.append(dict(rowKey=row_key, values=row))
            after_digest = _digest(created)
            cur.execute("INSERT INTO `board_km_template_batch` "
                        "(`project_code`, `module_key`, `scope_key`, `template_version`, "
                        "`before_rows`, `new_row_keys`, `before_digest`, `after_digest`, `actor`, `actor_name`) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        (code, module_key, scope, TEMPLATE_VERSION,
                         json.dumps(old, ensure_ascii=False),
                         json.dumps([item["rowKey"] for item in created]),
                         before_digest, after_digest, actor, actor_name))
            batch_id = int(cur.lastrowid)
            cur.execute("UPDATE `board_km_template_scope` SET `revision` = `revision` + 1 "
                        "WHERE `project_code` = %s AND `module_key` = %s AND `scope_key` = %s",
                        (code, module_key, scope))
        conn.commit()
    except Exception as exc:
        conn.rollback()
        if isinstance(exc, OperationalError) and exc.args and exc.args[0] in (1205, 1213):
            raise TemplateConflict("清单正在被其他会话修改，请重新预览。") from exc
        raise
    finally:
        conn.close()
    return {"batchId": batch_id, "existing": len(old), "new": len(created),
            "templateVersion": TEMPLATE_VERSION}


def restore(batch_id: int, code: str, *, actor: str, actor_name: str = "") -> dict:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM `board_km_template_batch` WHERE `id` = %s AND "
                        "`project_code` = %s", (batch_id, code))
            batch = cur.fetchone()
            if not batch:
                raise ValueError("替换批次不存在")
            if batch["restored_at"]:
                raise TemplateConflict("该批次已恢复")
            module_key, scope = batch["module_key"], batch["scope_key"]
            module = km.MODULES_BY_KEY[module_key]
            table = km_schema.table_name(module)
            cur.execute("SELECT `revision` FROM `board_km_template_scope` WHERE "
                        "`project_code` = %s AND `module_key` = %s AND `scope_key` = %s FOR UPDATE",
                        (code, module_key, scope))
            cur.fetchone()
            current = _current(cur, module, code, scope, lock=True)
            if _digest(current) != batch["after_digest"]:
                raise TemplateConflict("清单在生成后已编辑，不能直接恢复该批次。")
            old = _json(batch["before_rows"])
            new_keys = _json(batch["new_row_keys"])
            if [item["rowKey"] for item in current] != new_keys:
                raise TemplateConflict("清单在生成后已变化，不能直接恢复该批次。")
            for item in current:
                cur.execute("UPDATE `%s` SET `deleted_at` = NOW(), `updated_by` = %%s "
                            "WHERE `row_key` = %%s" % table, (actor, item["rowKey"]))
                _history(cur, module.dataset, item["rowKey"], item["values"], None, actor, actor_name)
            for item in old:
                cur.execute("UPDATE `%s` SET `deleted_at` = NULL, `updated_by` = %%s "
                            "WHERE `row_key` = %%s AND `project_code` = %%s" % table,
                            (actor, item["rowKey"], code))
                if cur.rowcount != 1:
                    raise TemplateConflict("旧行已不存在，无法恢复。")
                _history(cur, module.dataset, item["rowKey"], None, item["values"], actor, actor_name)
            cur.execute("UPDATE `board_km_template_batch` SET `restored_at` = NOW() WHERE `id` = %s", (batch_id,))
            cur.execute("UPDATE `board_km_template_scope` SET `revision` = `revision` + 1 "
                        "WHERE `project_code` = %s AND `module_key` = %s AND `scope_key` = %s",
                        (code, module_key, scope))
        conn.commit()
    except Exception as exc:
        conn.rollback()
        if isinstance(exc, OperationalError) and exc.args and exc.args[0] in (1205, 1213):
            raise TemplateConflict("清单正在被其他会话修改，请稍后重试。") from exc
        raise
    finally:
        conn.close()
    return {"restored": len(old), "removed": len(new_keys), "batchId": batch_id}


def _history(cur, dataset, row_key, before, after, actor, actor_name):
    cur.execute("INSERT INTO `board_row_history` "
                "(`dataset`, `row_key`, `patch_before`, `patch_after`, `actor`, `actor_name`) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (dataset, row_key,
                 json.dumps(before, ensure_ascii=False) if before is not None else None,
                 json.dumps(after, ensure_ascii=False) if after is not None else None,
                 actor, actor_name))


def _json(value):
    return json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value
