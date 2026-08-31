"""Synchronize YiDa project people with the reusable DingTalk directory cache."""
from __future__ import annotations

from datetime import datetime

import etl
from db import engine
from dingtalk.directory import resolve_person_directory
from pipeline.service import extract_person_user_ids


def sync_directory_once(client=None):
    """Fetch F1 userids, resolve their departments, and persist one cache batch.

    Only F1 is read because it is the source of project owners and the three
    project-member fields used by the pipeline page. Existing cache rows are
    preserved by ``ON DUPLICATE KEY UPDATE`` when a later lookup fails.
    """
    client = client or etl.build_client()
    f1 = etl.fetch_df(client, "F1")
    person_ids = extract_person_user_ids(f1)
    rows = resolve_person_directory(person_ids)
    written = engine.upsert_person_directory(rows)
    status_counts = {}
    for row in rows:
        status = str(row.get("lookup_status") or "LOOKUP_FAILED")
        status_counts[status] = status_counts.get(status, 0) + 1
    return {
        "sourceRowCount": len(f1),
        "personUserIdCount": len(person_ids),
        "resolvedRowCount": len(rows),
        "writtenRowCount": written,
        "statusCounts": status_counts,
        "syncedAt": datetime.now().replace(microsecond=0).isoformat(sep=" "),
    }
