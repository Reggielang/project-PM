"""Standalone scheduled worker for backend F7-to-F8 reconciliation."""
from __future__ import annotations

import logging
import time

from config import F7_SYNC_INTERVAL_SECONDS, F7_SYNC_ON_START
from db import engine
from gantt.f7_task_sync import sync_all_current_f7_tasks


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOGGER = logging.getLogger(__name__)


def run_once():
    """Run one complete F7-to-F8 reconciliation and return its summary."""
    result = sync_all_current_f7_tasks()
    LOGGER.info(
        "f7_sync_succeeded source_instances=%s tasks=%s created=%s updated=%s "
        "unchanged=%s invalidated=%s",
        result["sourceInstanceCount"],
        result["taskCount"],
        result["created"],
        result["updated"],
        result["unchanged"],
        result["invalidated"],
    )
    return result


def main():
    """Initialize the schema and reconcile F7 once per configured interval."""
    engine.init_db(verbose=False)
    LOGGER.info(
        "f7_sync_worker_started interval_seconds=%s on_start=%s",
        F7_SYNC_INTERVAL_SECONDS,
        F7_SYNC_ON_START,
    )
    next_run = time.monotonic() if F7_SYNC_ON_START else (
        time.monotonic() + F7_SYNC_INTERVAL_SECONDS
    )
    while True:
        now = time.monotonic()
        if now >= next_run:
            try:
                run_once()
            except Exception:
                # Keep the worker alive after a transient YiDa outage; the
                # next interval retries without blocking dashboard refreshes.
                LOGGER.exception("f7_sync_failed")
            next_run = time.monotonic() + F7_SYNC_INTERVAL_SECONDS
        time.sleep(min(60, max(1, next_run - time.monotonic())))


if __name__ == "__main__":
    main()
