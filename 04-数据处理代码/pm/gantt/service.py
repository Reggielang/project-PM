"""Generate and resolve persisted F7 Gantt-chart PNG artifacts."""
from __future__ import annotations

from collections import defaultdict
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from db import engine
from etl import build_client
from gantt.f7 import fetch_f7_gantt_tasks
from gantt.render import render_gantt_png_bytes


def _project_name(task: dict[str, Any]) -> str:
    """Keep tasks without a linked project isolated by their source instance."""
    name = str(task.get("project_name") or "").strip()
    if name:
        return name
    return f"未关联项目-{task.get('source_instance_id') or 'unknown'}"


def generate_f7_gantt_charts(
    job_id: str,
    *,
    project_code: str | None = None,
    client: Any | None = None,
) -> dict[str, Any]:
    """Fetch F7 once and persist one PNG BLOB per project, optionally filtered by code."""
    dataset = fetch_f7_gantt_tasks(client or build_client())
    selected_project = str(project_code or "").strip() or None
    skipped_rows = dataset["skipped_rows"]
    if selected_project is not None:
        skipped_rows = [
            row for row in skipped_rows
            if str(row.get("project_name") or "").strip() == selected_project
        ]
    grouped_tasks: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for task in dataset["tasks"]:
        project_name = _project_name(task)
        if selected_project is None or project_name == selected_project:
            grouped_tasks[project_name].append(task)

    charts: list[dict[str, Any]] = []
    for project_name in sorted(grouped_tasks):
        # A recovered worker must address the same chart row, otherwise a
        # restart after message delivery could create a new outbound artifact.
        chart_id = str(uuid5(NAMESPACE_URL, f"pm-gantt:{job_id}:{project_name}"))
        tasks = grouped_tasks[project_name]
        engine.save_gantt_chart_artifact(
            chart_id=chart_id,
            job_id=job_id,
            project_name=project_name,
            task_count=len(tasks),
            source_form_uuid=dataset["source_form_uuid"],
            image_png=render_gantt_png_bytes(project_name, tasks),
        )
        charts.append({
            "chartId": chart_id,
            "projectName": project_name,
            "taskCount": len(tasks),
        })

    return {
        "sourceFormUuid": dataset["source_form_uuid"],
        "projectCode": selected_project,
        "chartCount": len(charts),
        "skippedRowCount": len(skipped_rows),
        "charts": charts,
    }
