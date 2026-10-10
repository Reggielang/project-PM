# -*- coding: utf-8 -*-
"""供 cron 每日刷新持久花名册，不发送任何工作通知。"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dingtalk import roster  # noqa: E402


def main() -> None:
    refreshed = roster.build()
    roster.save_snapshot(refreshed)
    print(f"花名册刷新完成：{len(refreshed)} 个姓名")


if __name__ == "__main__":
    main()
