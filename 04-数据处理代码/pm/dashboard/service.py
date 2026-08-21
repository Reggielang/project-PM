"""Fetch YiDa source forms, calculate dashboard tables, and save them to MySQL."""
from __future__ import annotations

import etl
from calc import build
from db import engine


def build_dashboard_tables():
    """Return source row counts and derived data frames without writing to MySQL."""
    client = etl.build_client()
    f1 = etl.fetch_df(client, "F1")
    f3 = etl.fetch_df(client, "F3")
    return {"F1": len(f1), "F3": len(f3)}, build.build_all(f1, f3)


def refresh_dashboard():
    """Refresh all dashboard tables and return only operational row-count metadata."""
    source_rows, tables = build_dashboard_tables()
    engine.init_db(verbose=False)
    table_rows = {}
    upsert_rows = {}
    for name, df in tables.items():
        table_rows[name] = len(df)
        upsert_rows[name] = engine.upsert_many(name, df.to_dict("records"))
    return {
        "sourceRows": source_rows,
        "tableRows": table_rows,
        "upsertRows": upsert_rows,
    }
