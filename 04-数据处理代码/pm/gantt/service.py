"""Generate and resolve persisted F7 Gantt-chart PNG artifacts."""
from __future__ import annotations

from collections import defaultdict
from typing import Any
from uuid import uuid4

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
    client: Any | None = None,
) -> dict[str, Any]:
    """Fetch F7 once and persist one PNG BLOB per project in MySQL."""
    dataset = fetch_f7_gantt_tasks(client or build_client())
    grouped_tasks: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for task in dataset["tasks"]:
        grouped_tasks[_project_name(task)].append(task)

    charts: list[dict[str, Any]] = []
    for project_name in sorted(grouped_tasks):
        chart_id = str(uuid4())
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
        "chartCount": len(charts),
        "skippedRowCount": len(dataset["skipped_rows"]),
        "charts": charts,
    }
