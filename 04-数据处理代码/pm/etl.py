# -*- coding: utf-8 -*-
"""ETL：宜搭表单 → 规范化 DataFrame（供 calc 计算层使用，不落库）"""
import hashlib
import json
from datetime import datetime

import pandas as pd

from config import APP_KEY, APP_SECRET, APP_TYPE, SYSTEM_TOKEN, USER_ID, TOKEN_FILE
from yida.client import YidaClient
from yida.forms import TABLES


def build_client():
    return YidaClient(APP_KEY, APP_SECRET, APP_TYPE, SYSTEM_TOKEN, USER_ID,
                      token_file=TOKEN_FILE)


def _raw_backup_row(key, table, instance, fetched_at):
    """Keep the complete fetch_all instance for audit and future re-calculation."""
    raw_json = json.dumps(
        instance, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return {
        "form_key": key,
        "form_uuid": table.uuid,
        "source_instance_id": instance.get("inst_id"),
        "source_created_at": instance.get("create_time"),
        "source_modified_at": instance.get("modified_time"),
        "source_version": instance.get("version"),
        "fetched_at": fetched_at,
        "raw_hash": hashlib.sha256(raw_json.encode("utf-8")).hexdigest(),
        "raw_json": raw_json,
    }


def fetch_form_with_raw(client, key, fetched_at=None):
    """Fetch one form as a normalized DataFrame plus complete raw instances."""
    table = TABLES[key]
    insts = client.fetch_all(table.uuid)
    captured_at = fetched_at or datetime.now().replace(microsecond=0)
    rows = []
    raw_rows = []
    for instance in insts:
        rows.append(table.normalize(
            instance["data"], instance["inst_id"], instance["create_time"],
            instance["modified_time"]
        ))
        raw_rows.append(_raw_backup_row(key, table, instance, captured_at))
    return pd.DataFrame(rows), raw_rows


def fetch_forms_with_raw(client, keys, fetched_at=None):
    """Fetch a consistent source batch, reusing one capture timestamp."""
    captured_at = fetched_at or datetime.now().replace(microsecond=0)
    frames = {}
    raw_rows = []
    for key in keys:
        frame, rows = fetch_form_with_raw(client, key, captured_at)
        frames[key] = frame
        raw_rows.extend(rows)
    return frames, raw_rows


def fetch_df(client, key):
    """拉取一张表单并规范化为 DataFrame（列=中文 label，含元数据列）"""
    frame, _raw_rows = fetch_form_with_raw(client, key)
    return frame
