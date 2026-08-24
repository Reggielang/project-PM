"""Render normalized F7 tasks as a static PNG Gantt chart."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from io import BytesIO
from datetime import date, datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


_FONT_PATHS = (
    Path("C:/Windows/Fonts/msyh.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
)
_PALETTE = ("#3B82F6", "#10B981", "#8B5CF6", "#F59E0B", "#EF4444", "#14B8A6")
_CANVAS_WIDTH = 1600
_LABEL_WIDTH = 500
_ROW_HEIGHT = 58


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a CJK-capable font on Windows or the production Docker image."""
    for font_path in _FONT_PATHS:
        if font_path.exists():
            try:
                return ImageFont.truetype(str(font_path), size=size, index=1 if bold else 0)
            except OSError:
                continue
    return ImageFont.load_default()


def _parse_date(value: object, field_name: str) -> date:
    """Parse the normalized ISO date contract used by F7 Gantt task rows."""
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"{field_name} must be YYYY-MM-DD: {value!r}") from exc


def _shorten(text: object, limit: int = 22) -> str:
    """Keep one task label within its fixed static-image column."""
    value = str(text or "")
    return value if len(value) <= limit else f"{value[:limit - 1]}…"


def _month_starts(first_day: date, last_day: date) -> list[date]:
    """Return the first day of every month intersecting the rendered timeline."""
    current = first_day.replace(day=1)
    if current < first_day:
        current = (current.replace(day=28) + timedelta(days=4)).replace(day=1)
    result: list[date] = []
    while current <= last_day:
        result.append(current)
        current = (current.replace(day=28) + timedelta(days=4)).replace(day=1)
    return result


def _end_of_month(value: date) -> date:
    """Return the last day of the month containing ``value``."""
    next_month = (value.replace(day=28) + timedelta(days=4)).replace(day=1)
    return next_month - timedelta(days=1)


def _fit_month_label_x(
    month_x: int,
    label_width: int,
    timeline_left: int,
    timeline_right: int,
    padding: int = 8,
) -> int:
    """Keep a month label inside the timeline instead of clipping the last one."""
    left_limit = timeline_left + padding
    right_limit = timeline_right - label_width - padding
    return max(left_limit, min(month_x + padding, right_limit))


def _render_gantt_image(
    project_name: str,
    tasks: Sequence[Mapping[str, object]],
    source_label: str,
)-> Image.Image:
    """Render one project's normalized F7 tasks to an in-memory image.

    The renderer reads only ``task_group``, ``task_name``, ``planned_start``,
    ``planned_end`` and ``owner``. It intentionally performs no data storage or
    YiDa access, so it can be reused by an asynchronous report worker later.
    """
    if not tasks:
        raise ValueError("cannot render a Gantt chart without tasks")

    rows = []
    for task in tasks:
        start = _parse_date(task.get("planned_start"), "planned_start")
        end = _parse_date(task.get("planned_end"), "planned_end")
        if end < start:
            raise ValueError(f"planned_end must not precede planned_start: {task!r}")
        rows.append((task, start, end))
    rows.sort(key=lambda row: (row[1], str(row[0].get("task_group") or ""), str(row[0].get("task_name") or "")))

    timeline_start = min(row[1] for row in rows) - timedelta(days=7)
    timeline_end = _end_of_month(max(row[2] for row in rows) + timedelta(days=7))
    timeline_days = (timeline_end - timeline_start).days + 1
    timeline_left = _LABEL_WIDTH + 28
    timeline_right = _CANVAS_WIDTH - 56
    timeline_width = timeline_right - timeline_left
    header_height = 180
    canvas_height = header_height + len(rows) * _ROW_HEIGHT + 64

    image = Image.new("RGB", (_CANVAS_WIDTH, canvas_height), "#F8FAFC")
    draw = ImageDraw.Draw(image)
    title_font = _font(32, bold=True)
    subtitle_font = _font(17)
    header_font = _font(16, bold=True)
    text_font = _font(17)
    small_font = _font(14)

    draw.rounded_rectangle((24, 20, _CANVAS_WIDTH - 24, canvas_height - 24), radius=18, fill="#FFFFFF")
    draw.text((52, 46), f"项目甘特图｜{project_name}", fill="#0F172A", font=title_font)
    draw.text(
        (54, 93),
        f"计划周期：{timeline_start.isoformat()} 至 {timeline_end.isoformat()}  ·  共 {len(rows)} 项任务",
        fill="#64748B",
        font=subtitle_font,
    )

    grid_top = 144
    grid_bottom = header_height + len(rows) * _ROW_HEIGHT
    draw.text((52, grid_top + 13), "任务分组 / 任务名称", fill="#334155", font=header_font)
    draw.text((420, grid_top + 13), "负责人", fill="#334155", font=header_font)
    draw.rectangle((timeline_left, grid_top, timeline_right, grid_top + 46), fill="#F1F5F9")
    draw.line((52, grid_top + 46, timeline_right, grid_top + 46), fill="#CBD5E1", width=1)

    def x_for(day: date) -> int:
        return round(timeline_left + (day - timeline_start).days / timeline_days * timeline_width)

    for month in _month_starts(timeline_start, timeline_end):
        x = x_for(month)
        draw.line((x, grid_top, x, grid_bottom), fill="#E2E8F0", width=1)
        label = f"{month.year}.{month.month:02d}"
        label_box = draw.textbbox((0, 0), label, font=small_font)
        label_x = _fit_month_label_x(
            x,
            label_box[2] - label_box[0],
            timeline_left,
            timeline_right,
        )
        draw.text((label_x, grid_top + 13), label, fill="#475569", font=small_font)
    draw.line((timeline_right, grid_top, timeline_right, grid_bottom), fill="#E2E8F0", width=1)

    colors: dict[str, str] = {}
    previous_group: str | None = None
    for index, (task, start, end) in enumerate(rows):
        y_top = header_height + index * _ROW_HEIGHT
        y_center = y_top + _ROW_HEIGHT // 2
        group = str(task.get("task_group") or "未分组")
        color = colors.setdefault(group, _PALETTE[len(colors) % len(_PALETTE)])
        if index % 2 == 1:
            draw.rectangle((52, y_top, timeline_right, y_top + _ROW_HEIGHT), fill="#FAFCFF")
        if group != previous_group:
            draw.rectangle((52, y_top + 12, 57, y_top + _ROW_HEIGHT - 12), fill=color)
        previous_group = group
        draw.text((70, y_top + 10), _shorten(f"{group}｜{task.get('task_name') or ''}"), fill="#1E293B", font=text_font)
        draw.text((420, y_top + 13), _shorten(task.get("owner") or "未指定", 8), fill="#64748B", font=small_font)
        draw.line((52, y_top + _ROW_HEIGHT, timeline_right, y_top + _ROW_HEIGHT), fill="#F1F5F9", width=1)

        bar_left = x_for(start)
        bar_right = max(bar_left + 8, x_for(end + timedelta(days=1)))
        draw.rounded_rectangle((bar_left, y_center - 11, bar_right, y_center + 11), radius=8, fill=color)
        if bar_right - bar_left >= 92:
            draw.text(
                (bar_left + 8, y_center - 8),
                f"{start.month}/{start.day}–{end.month}/{end.day}",
                fill="#FFFFFF",
                font=small_font,
            )

    footer_y = canvas_height - 54
    draw.text((52, footer_y), f"数据来源：{source_label}", fill="#94A3B8", font=small_font)
    draw.text((timeline_right - 214, footer_y), "生成方式：项目 PM 数据处理服务", fill="#94A3B8", font=small_font)

    return image


def render_gantt_png_bytes(
    project_name: str,
    tasks: Sequence[Mapping[str, object]],
    source_label: str = "F7-项目任务进度表",
) -> bytes:
    """Return a portable PNG without creating a server-side image file."""
    buffer = BytesIO()
    _render_gantt_image(project_name, tasks, source_label).save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def render_gantt_png(
    project_name: str,
    tasks: Sequence[Mapping[str, object]],
    output_path: str | Path,
    source_label: str = "F7-项目任务进度表",
) -> Path:
    """Write a PNG preview to an explicit path for local development only."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(render_gantt_png_bytes(project_name, tasks, source_label))
    return path
