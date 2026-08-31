"""Fetch YiDa source forms, calculate dashboard tables, and save them to MySQL."""
from __future__ import annotations

import etl
from calc import build
from db import engine
from dingtalk.directory import resolve_person_directory
from pipeline.service import build_pipeline_snapshot, extract_person_user_ids
from uuid import uuid4


def build_dashboard_tables():
    """Return source row counts and derived data frames without writing to MySQL."""
    client = etl.build_client()
    f1 = etl.fetch_df(client, "F1")
    f2 = etl.fetch_df(client, "F2")
    f3 = etl.fetch_df(client, "F3")
    f5 = etl.fetch_df(client, "F5")
    sync_id = str(uuid4())
    person_ids = extract_person_user_ids(f1)
    person_rows = resolve_person_directory(person_ids)
    directory = {row["user_id"]: row for row in person_rows if row.get("user_id")}
    quality = {
        "person_user_id_count": len(person_ids),
        "person_directory_row_count": len(person_rows),
        "person_directory_unresolved_count": sum(
            row.get("lookup_status") != "OK" for row in person_rows
        ),
        "person_directory_missing_department_count": sum(
            not row.get("department_name") for row in person_rows
        ),
    }
    projects, milestones, pipeline_quality = build_pipeline_snapshot(
        f1, f2, f3, f5, sync_id, directory=directory
    )
    quality.update(pipeline_quality)
    return (
        {"F1": len(f1), "F2": len(f2), "F3": len(f3), "F5": len(f5)},
        build.build_all(f1, f3, f5),
        {
            "syncId": sync_id,
            "projects": projects,
            "milestones": milestones,
            "persons": person_rows,
            "quality": quality,
        },
    )


def refresh_dashboard():
    """Refresh all dashboard tables and return only operational row-count metadata."""
    source_rows, tables, pipeline = build_dashboard_tables()
    engine.init_db(verbose=False)
    table_rows = {}
    upsert_rows = {}
    for name, df in tables.items():
        table_rows[name] = len(df)
        upsert_rows[name] = engine.upsert_many(name, df.to_dict("records"))
    engine.save_pipeline_snapshot(
        sync_id=pipeline["syncId"],
        source_rows=source_rows,
        projects=pipeline["projects"],
        milestones=pipeline["milestones"],
        quality=pipeline["quality"],
        persons=pipeline["persons"],
    )
    return {
        "sourceRows": source_rows,
        "tableRows": table_rows,
        "upsertRows": upsert_rows,
        "pipeline": {
            "syncId": pipeline["syncId"],
            "projectCount": len(pipeline["projects"]),
            "milestoneCount": len(pipeline["milestones"]),
            "quality": pipeline["quality"],
        },
    }
