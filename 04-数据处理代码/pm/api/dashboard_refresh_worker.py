"""Standalone scheduled worker for hourly dashboard recalculation."""
from __future__ import annotations

import logging
import time

from config import DASHBOARD_REFRESH_INTERVAL_SECONDS, DASHBOARD_REFRESH_ON_START
from dashboard.service import refresh_dashboard
from db import engine


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOGGER = logging.getLogger(__name__)


def run_once():
    """Recalculate dashboard tables once and return the refresh summary."""
    result = refresh_dashboard()
    source_rows = result.get("sourceRows", {})
    table_rows = result.get("tableRows", {})
    pipeline = result.get("pipeline", {})
    LOGGER.info(
        "dashboard_refresh_succeeded source_rows=%s table_rows=%s "
        "pipeline_projects=%s pipeline_milestones=%s",
        source_rows,
        table_rows,
        pipeline.get("projectCount", 0),
        pipeline.get("milestoneCount", 0),
    )
    return result


def main():
    """Initialize the schema and run the dashboard refresh every hour."""
    engine.init_db(verbose=False)
    LOGGER.info(
        "dashboard_refresh_worker_started interval_seconds=%s on_start=%s",
        DASHBOARD_REFRESH_INTERVAL_SECONDS,
        DASHBOARD_REFRESH_ON_START,
    )
    next_run = time.monotonic() if DASHBOARD_REFRESH_ON_START else (
        time.monotonic() + DASHBOARD_REFRESH_INTERVAL_SECONDS
    )
    while True:
        now = time.monotonic()
        if now >= next_run:
            try:
                run_once()
            except Exception:
                # Keep the scheduler alive after a transient source or database
                # failure; the next hourly run retries the refresh.
                LOGGER.exception("dashboard_refresh_failed")
            next_run = time.monotonic() + DASHBOARD_REFRESH_INTERVAL_SECONDS
        time.sleep(min(60, max(1, next_run - time.monotonic())))


if __name__ == "__main__":
    main()
