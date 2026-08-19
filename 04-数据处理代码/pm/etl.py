# -*- coding: utf-8 -*-
"""ETL：宜搭表单 → 规范化 DataFrame（供 calc 计算层使用，不落库）"""
import pandas as pd

from config import APP_KEY, APP_SECRET, APP_TYPE, SYSTEM_TOKEN, USER_ID, TOKEN_FILE
from yida.client import YidaClient
from yida.forms import TABLES


def build_client():
    return YidaClient(APP_KEY, APP_SECRET, APP_TYPE, SYSTEM_TOKEN, USER_ID,
                      token_file=TOKEN_FILE)


def fetch_df(client, key):
    """拉取一张表单并规范化为 DataFrame（列=中文 label，含元数据列）"""
    table = TABLES[key]
    insts = client.fetch_all(table.uuid)
    rows = [table.normalize(it["data"], it["inst_id"], it["create_time"], it["modified_time"])
            for it in insts]
    return pd.DataFrame(rows)
