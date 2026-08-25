"""Generate and persist one requested F7 project Excel export."""
from __future__ import annotations

from typing import Any
from uuid import NAMESPACE_URL, uuid5

from db import engine
from etl import build_client
from gantt.f7_export import export_f7_project_xlsx


def generate_f7_export(job_id: str, *, project_code: str | None, client: Any | None = None) -> dict[str, Any]:
    """Fetch and persist exactly one F7 project export; no all-project mode exists."""
    if not str(project_code or "").strip():
        raise ValueError("A single valid F7 project code is required; exporting all or multiple projects is not supported.")
    export = export_f7_project_xlsx(client or build_client(), project_code)
    export_id = str(uuid5(NAMESPACE_URL, f"pm-f7-export:{job_id}:{export['projectCode']}"))
    engine.save_f7_export_artifact(
        export_id=export_id,
        job_id=job_id,
        project_code=export["projectCode"],
        source_instance_id=export["sourceInstanceId"],
        file_name=export["fileName"],
        task_count=export["taskCount"],
        skipped_row_count=export["skippedRowCount"],
        xlsx_blob=export["xlsx"],
    )
    return {
        "artifactId": export_id,
        "projectCode": export["projectCode"],
        "sourceInstanceId": export["sourceInstanceId"],
        "fileName": export["fileName"],
        "taskCount": export["taskCount"],
        "skippedRowCount": export["skippedRowCount"],
    }
