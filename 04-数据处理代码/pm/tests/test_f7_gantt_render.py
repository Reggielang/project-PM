"""Tests for the static PNG renderer used by F7 Gantt chart delivery."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from gantt.render import _end_of_month, _fit_month_label_x, _month_starts, render_gantt_png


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
]


class F7GanttRenderTests(unittest.TestCase):
    def test_month_starts_skip_partial_first_month(self):
        self.assertEqual(
            _month_starts(date(2026, 7, 29), date(2026, 9, 30)),
            [date(2026, 8, 1), date(2026, 9, 1)],
        )

    def test_timeline_end_uses_the_end_of_the_last_month(self):
        self.assertEqual(_end_of_month(date(2027, 9, 4)), date(2027, 9, 30))

    def test_month_label_is_kept_inside_timeline_right_edge(self):
        label_x = _fit_month_label_x(
            month_x=1544,
            label_width=52,
            timeline_left=528,
            timeline_right=1544,
        )

        self.assertGreaterEqual(label_x, 528)
        self.assertLessEqual(label_x + 52, 1544)

    def test_renders_a_readable_png(self):
        with TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "f7-gantt.png"

            result = render_gantt_png("PM-001 盐酸二甲双胍片", MOCK_TASKS, output_path)

            self.assertEqual(result, output_path)
            self.assertEqual(output_path.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            with Image.open(output_path) as image:
                self.assertEqual(image.format, "PNG")
                self.assertGreaterEqual(image.width, 1200)
                self.assertGreaterEqual(image.height, 400)


if __name__ == "__main__":
    unittest.main()
