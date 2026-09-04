"""Generate and resolve persisted F7 Gantt-chart PNG and interactive HTML artifacts."""
from __future__ import annotations

from collections import defaultdict
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from db import engine
from errors import JobInputError
from etl import build_client
from gantt.f7 import fetch_f7_gantt_tasks
from gantt.render import render_gantt_png_bytes
from gantt.render_html import render_gantt_html_bytes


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
    """Fetch F7 once and persist one PNG + interactive HTML BLOB per project, optionally filtered."""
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
            html_blob=render_gantt_html_bytes(project_name, tasks),
        )
        charts.append({
            "chartId": chart_id,
            "projectName": project_name,
            "taskCount": len(tasks),
        })

    if selected_project is not None and not charts:
        # A targeted request that produces no chart must fail loudly instead of
        # returning an empty success: the delivery step would then have nothing
        # to send, which previously logged an identical job_succeeded line.
        if skipped_rows:
            raise JobInputError(
                f"F7 项目「{selected_project}」有 {len(skipped_rows)} 行任务，但全部未通过"
                "校验（缺少里程碑/工序/计划时间等），未能生成甘特图。"
            )
        raise JobInputError(
            f"F7 中找不到项目「{selected_project}」；请核对项目代码是否与 F7"
            "「关联项目」字段的值完全一致。"
        )

    return {
        "sourceFormUuid": dataset["source_form_uuid"],
        "projectCode": selected_project,
        "chartCount": len(charts),
        "skippedRowCount": len(skipped_rows),
        "charts": charts,
    }
