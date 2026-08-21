"""Generate a reproducible F7 Gantt PNG preview from representative mock tasks."""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gantt.render import render_gantt_png


MOCK_TASKS = [
    {
        "task_group": "项目启动准备",
        "task_name": "项目调研与立项资料准备",
        "planned_start": "2026-08-03",
        "planned_end": "2026-08-14",
        "owner": "王敏",
    },
    {
        "task_group": "工艺开发",
        "task_name": "处方工艺确认",
        "planned_start": "2026-08-10",
        "planned_end": "2026-09-04",
        "owner": "张三",
    },
    {
        "task_group": "工艺开发",
        "task_name": "中试放大",
        "planned_start": "2026-09-07",
        "planned_end": "2026-09-25",
        "owner": "张三",
    },
    {
        "task_group": "稳定性研究",
        "task_name": "加速稳定性考察",
        "planned_start": "2026-09-01",
        "planned_end": "2026-10-30",
        "owner": "李四",
    },
    {
        "task_group": "申报资料撰写",
        "task_name": "申报资料撰写与内部审核",
        "planned_start": "2026-10-12",
        "planned_end": "2026-11-13",
        "owner": "赵琳",
    },
    {
        "task_group": "技术转移",
        "task_name": "生产现场技术转移",
        "planned_start": "2026-11-02",
        "planned_end": "2026-11-20",
        "owner": "陈凯",
    },
]


if __name__ == "__main__":
    output = Path(__file__).resolve().parents[3] / "_work" / "gantt-charts" / "F7-项目甘特图-模拟预览.png"
    render_gantt_png(
        "PM-001 盐酸二甲双胍片",
        MOCK_TASKS,
        output,
        source_label="F7-项目任务进度表（模拟数据预览）",
    )
    print(output)
