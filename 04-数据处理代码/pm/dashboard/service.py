"""Fetch YiDa source forms, calculate dashboard tables, and save them to MySQL."""
from __future__ import annotations

import etl
from calc import build
from db import engine
from pipeline.service import (
    build_followup_snapshots,
    build_pipeline_snapshot,
    extract_person_user_ids,
)
from uuid import uuid4


def build_dashboard_tables():
    """Build source/derived payloads using the persisted DingTalk directory cache.

    The refresh path intentionally never calls DingTalk. A separate daily
    directory worker populates the cache, so a temporary DingTalk outage cannot
    delay or fail dashboard refreshes.
    """
    client = etl.build_client()
    f1 = etl.fetch_df(client, "F1")
    f2 = etl.fetch_df(client, "F2")
    f3 = etl.fetch_df(client, "F3")
    f5 = etl.fetch_df(client, "F5")
    f8 = etl.fetch_df(client, "F8")
    f9 = etl.fetch_df(client, "F9")
    sync_id = str(uuid4())
    person_ids = extract_person_user_ids(f1)
    cached_rows = engine.fetch_person_directory(person_ids)
    cached_by_id = {
        row["user_id"]: row for row in cached_rows if row.get("user_id")
    }
    # Keep every userid found in F1 visible even before the first daily sync.
    # Missing rows are explicit rather than silently treated as successful.
    person_rows = []
    for user_id, user_name in person_ids.items():
        person_rows.append(cached_by_id.get(user_id, {
            "user_id": user_id,
            "user_name": user_name or None,
            "department_name": None,
            "department_path": None,
            "lookup_status": "NOT_SYNCED",
            "last_synced_at": None,
        }))
    # Directory rows are keyed by user ID, but the persistence table also
    # needs the refresh batch ID so old and new people snapshots never mix.
    person_rows = [{**row, "sync_id": sync_id} for row in person_rows]
    directory = {row["user_id"]: row for row in person_rows if row.get("user_id")}
    directory_timestamps = [
        row.get("last_synced_at") for row in person_rows if row.get("last_synced_at")
    ]
    latest_directory_sync = max(directory_timestamps) if directory_timestamps else None
    if latest_directory_sync is not None and hasattr(latest_directory_sync, "isoformat"):
        latest_directory_sync = latest_directory_sync.isoformat(sep=" ")
    quality = {
        "person_user_id_count": len(person_ids),
        "person_directory_row_count": len(person_rows),
        "person_directory_unresolved_count": sum(
            row.get("lookup_status") != "OK" for row in person_rows
        ),
        "person_directory_missing_department_count": sum(
            not row.get("department_name") for row in person_rows
        ),
        "person_directory_last_synced_at": latest_directory_sync,
    }
    projects, milestones, pipeline_quality = build_pipeline_snapshot(
        f1, f2, f3, f5, sync_id, directory=directory
    )
    issues, risks, followup_quality = build_followup_snapshots(f1, f8, f9, sync_id)
    quality.update(pipeline_quality)
    quality.update(followup_quality)
    return (
        {"F1": len(f1), "F2": len(f2), "F3": len(f3), "F5": len(f5), "F8": len(f8), "F9": len(f9)},
        build.build_all(f1, f3, f5),
        {
            "syncId": sync_id,
            "projects": projects,
            "milestones": milestones,
            "persons": person_rows,
            "issues": issues,
            "risks": risks,
            "quality": quality,
        },
    )


def refresh_dashboard():
    """Refresh all dashboard tables and return only operational row-count metadata."""
    # The builder reads the cache, so initialize the schema before building.
    engine.init_db(verbose=False)
    source_rows, tables, pipeline = build_dashboard_tables()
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
        issues=pipeline["issues"],
        risks=pipeline["risks"],
    )
    return {
        "sourceRows": source_rows,
        "tableRows": table_rows,
        "upsertRows": upsert_rows,
        "pipeline": {
            "syncId": pipeline["syncId"],
            "projectCount": len(pipeline["projects"]),
            "milestoneCount": len(pipeline["milestones"]),
            "issueCount": len(pipeline["issues"]),
            "riskCount": len(pipeline["risks"]),
            "quality": pipeline["quality"],
        },
    }
