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
_PALETTE = ("#2563EB", "#059669", "#7C3AED", "#D97706", "#DC2626", "#0F766E")
_YEAR_HEADER_COLORS = ("#1E3A8A", "#0F766E", "#6D28D9", "#B45309")
_CANVAS_WIDTH = 1600
_LABEL_WIDTH = 540
_ROW_HEIGHT = 68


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


def _shorten_to_width(
    draw: ImageDraw.ImageDraw,
    text: object,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
) -> str:
    """Trim text by pixels so task labels never overlap the owner column."""
    value = str(text or "")
    if max_width <= 0 or not value:
        return ""
    if draw.textlength(value, font=font) <= max_width:
        return value
    suffix = "…"
    while value and draw.textlength(f"{value}{suffix}", font=font) > max_width:
        value = value[:-1]
    return f"{value}{suffix}" if value else suffix


def _format_task_date_range(start: date, end: date) -> str:
    """Format an unambiguous compact date range for a task row."""
    if start.year == end.year:
        return f"{start:%Y.%m.%d} — {end:%m.%d}"
    return f"{start:%Y.%m.%d} — {end:%Y.%m.%d}"


def _prepare_rows(
    tasks: Sequence[Mapping[str, object]],
) -> list[tuple[Mapping[str, object], date, date]]:
    """Validate task dates while preserving the supplied F7 subtable order."""
    rows: list[tuple[Mapping[str, object], date, date]] = []
    for task in tasks:
        start = _parse_date(task.get("planned_start"), "planned_start")
        end = _parse_date(task.get("planned_end"), "planned_end")
        if end < start:
            raise ValueError(f"planned_end must not precede planned_start: {task!r}")
        rows.append((task, start, end))
    return rows


def _year_segments(timeline_start: date, timeline_end: date) -> list[tuple[int, date, date]]:
    """Return inclusive timeline years as adjacent, end-exclusive segments."""
    segments: list[tuple[int, date, date]] = []
    segment_start = timeline_start
    final_end = timeline_end + timedelta(days=1)
    while segment_start < final_end:
        next_year = date(segment_start.year + 1, 1, 1)
        segment_end = min(next_year, final_end)
        segments.append((segment_start.year, segment_start, segment_end))
        segment_start = segment_end
    return segments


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

    rows = _prepare_rows(tasks)

    plan_start = min(row[1] for row in rows)
    plan_end = max(row[2] for row in rows)
    timeline_start = plan_start - timedelta(days=7)
    timeline_end = _end_of_month(plan_end + timedelta(days=7))
    timeline_days = (timeline_end - timeline_start).days + 1
    timeline_left = _LABEL_WIDTH + 60
    timeline_right = _CANVAS_WIDTH - 52
    timeline_width = timeline_right - timeline_left
    grid_top = 152
    year_header_height = 24
    month_header_height = 42
    rows_top = grid_top + year_header_height + month_header_height
    canvas_height = rows_top + len(rows) * _ROW_HEIGHT + 78

    image = Image.new("RGB", (_CANVAS_WIDTH, canvas_height), "#F3F6FA")
    draw = ImageDraw.Draw(image)
    title_font = _font(32, bold=True)
    subtitle_font = _font(17)
    header_font = _font(16, bold=True)
    text_font = _font(17)
    small_font = _font(14)
    meta_font = _font(13)

    draw.rounded_rectangle((24, 20, _CANVAS_WIDTH - 24, canvas_height - 24), radius=18, fill="#FFFFFF")
    draw.rounded_rectangle((52, 46, 60, 104), radius=4, fill="#2563EB")
    draw.text((78, 42), "项目甘特图", fill="#0F172A", font=title_font)
    title_box = draw.textbbox((0, 0), "项目甘特图", font=title_font)
    project_x = 78 + title_box[2] - title_box[0] + 16
    project_text = _shorten(project_name, 28)
    project_box = draw.textbbox((0, 0), project_text, font=subtitle_font)
    draw.rounded_rectangle(
        (project_x - 8, 49, project_x + project_box[2] - project_box[0] + 8, 80),
        radius=9,
        fill="#EFF6FF",
    )
    draw.text((project_x, 54), project_text, fill="#1D4ED8", font=subtitle_font)
    draw.text(
        (78, 98),
        f"计划周期：{plan_start:%Y.%m.%d} — {plan_end:%Y.%m.%d}    共 {len(rows)} 项任务",
        fill="#64748B",
        font=subtitle_font,
    )

    grid_bottom = rows_top + len(rows) * _ROW_HEIGHT
    draw.rounded_rectangle((52, grid_top, timeline_right, grid_bottom), radius=10, fill="#FFFFFF", outline="#E2E8F0")
    draw.rectangle((52, grid_top, timeline_left, rows_top), fill="#F8FAFC")
    draw.rectangle((timeline_left, grid_top, timeline_right, grid_top + year_header_height), fill="#E2E8F0")
    draw.rectangle((timeline_left, grid_top + year_header_height, timeline_right, rows_top), fill="#EEF3F9")
    draw.text((70, grid_top + 25), "任务分组 / 任务名称", fill="#334155", font=header_font)
    draw.text((440, grid_top + 25), "负责人", fill="#334155", font=header_font)
    draw.line((52, rows_top, timeline_right, rows_top), fill="#CBD5E1", width=1)

    def x_for(day: date) -> int:
        return round(timeline_left + (day - timeline_start).days / timeline_days * timeline_width)

    months = _month_starts(timeline_start, timeline_end)
    month_positions = [(month, x_for(month)) for month in months]
    for index, (month, x) in enumerate(month_positions):
        next_x = month_positions[index + 1][1] if index + 1 < len(month_positions) else timeline_right
        if index % 2 == 1:
            draw.rectangle((x, grid_top + year_header_height, next_x, rows_top), fill="#F8FAFC")
        draw.line((x, grid_top + year_header_height, x, grid_bottom), fill="#DCE5EF", width=1)
        label = f"{month.month:02d}月"
        label_box = draw.textbbox((0, 0), label, font=small_font)
        label_x = _fit_month_label_x(
            x,
            label_box[2] - label_box[0],
            timeline_left,
            timeline_right,
        )
        draw.text((label_x, grid_top + year_header_height + 13), label, fill="#475569", font=small_font)
    draw.line((timeline_right, grid_top, timeline_right, grid_bottom), fill="#DCE5EF", width=1)

    for index, (year, segment_start, segment_end) in enumerate(_year_segments(timeline_start, timeline_end)):
        start_x = x_for(segment_start)
        end_x = x_for(segment_end)
        year_color = _YEAR_HEADER_COLORS[index % len(_YEAR_HEADER_COLORS)]
        draw.rectangle((start_x, grid_top, end_x, grid_top + year_header_height), fill=year_color)
        if start_x > timeline_left:
            draw.line((start_x, grid_top, start_x, grid_top + year_header_height), fill="#FFFFFF", width=1)
        year_text = str(year)
        year_box = draw.textbbox((0, 0), year_text, font=meta_font)
        year_x = max(start_x + 8, (start_x + end_x - (year_box[2] - year_box[0])) // 2)
        draw.text((year_x, grid_top + 4), year_text, fill="#FFFFFF", font=meta_font)

    colors: dict[str, str] = {}
    for index, (task, start, end) in enumerate(rows):
        y_top = rows_top + index * _ROW_HEIGHT
        y_center = y_top + _ROW_HEIGHT // 2
        group = str(task.get("task_group") or "未分组")
        color = colors.setdefault(group, _PALETTE[len(colors) % len(_PALETTE)])
        if index % 2 == 0:
            draw.rectangle((53, y_top, timeline_right - 1, y_top + _ROW_HEIGHT), fill="#FAFCFF")
        draw.rectangle((64, y_top + 14, 69, y_top + _ROW_HEIGHT - 14), fill=color)
        group_text = _shorten(group, 10)
        group_box = draw.textbbox((0, 0), group_text, font=meta_font)
        group_width = group_box[2] - group_box[0] + 16
        draw.rounded_rectangle((80, y_top + 10, 80 + group_width, y_top + 32), radius=7, fill="#F1F5F9")
        draw.text((88, y_top + 13), group_text, fill="#475569", font=meta_font)
        task_x = 80 + group_width + 10
        task_text = _shorten_to_width(
            draw,
            task.get("task_name") or "未命名任务",
            text_font,
            420 - task_x,
        )
        draw.text((task_x, y_top + 10), task_text, fill="#1E293B", font=text_font)
        draw.text((80, y_top + 40), _format_task_date_range(start, end), fill="#94A3B8", font=meta_font)

        owner_text = _shorten(task.get("owner") or "未指定", 8)
        owner_box = draw.textbbox((0, 0), owner_text, font=meta_font)
        owner_width = owner_box[2] - owner_box[0]
        draw.rounded_rectangle((432, y_center - 13, 448 + owner_width, y_center + 13), radius=8, fill="#F1F5F9")
        draw.text((440, y_center - 8), owner_text, fill="#64748B", font=meta_font)
        draw.line((52, y_top + _ROW_HEIGHT, timeline_right, y_top + _ROW_HEIGHT), fill="#EAF0F6", width=1)

        bar_left = x_for(start)
        bar_right = max(bar_left + 8, x_for(end + timedelta(days=1)))
        draw.rounded_rectangle((bar_left + 2, y_center - 10, bar_right + 2, y_center + 14), radius=9, fill="#DCE5EF")
        draw.rounded_rectangle((bar_left, y_center - 12, bar_right, y_center + 12), radius=9, fill=color)
        if bar_right - bar_left >= 150:
            draw.text(
                (bar_left + 10, y_center - 8),
                _format_task_date_range(start, end),
                fill="#FFFFFF",
                font=meta_font,
            )

    footer_y = canvas_height - 52
    draw.line((52, footer_y - 16, timeline_right, footer_y - 16), fill="#EAF0F6", width=1)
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
