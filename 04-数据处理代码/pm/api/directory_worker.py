"""Standalone daily worker for DingTalk userid-to-department synchronization."""
from __future__ import annotations

import logging
import time

from config import (
    DIRECTORY_SYNC_INTERVAL_SECONDS,
    DIRECTORY_SYNC_ON_START,
)
from db import engine
from dingtalk.directory_sync import sync_directory_once


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOGGER = logging.getLogger(__name__)


def run_once():
    """Run one directory synchronization and return its summary."""
    result = sync_directory_once()
    LOGGER.info(
        "directory_sync_succeeded source_rows=%s user_ids=%s written_rows=%s statuses=%s",
        result["sourceRowCount"],
        result["personUserIdCount"],
        result["writtenRowCount"],
        result["statusCounts"],
    )
    return result


def main():
    """Initialize the schema and synchronize once per configured interval."""
    engine.init_db(verbose=False)
    LOGGER.info(
        "directory_worker_started interval_seconds=%s on_start=%s",
        DIRECTORY_SYNC_INTERVAL_SECONDS,
        DIRECTORY_SYNC_ON_START,
    )
    next_run = time.monotonic() if DIRECTORY_SYNC_ON_START else (
        time.monotonic() + DIRECTORY_SYNC_INTERVAL_SECONDS
    )
    while True:
        now = time.monotonic()
        if now >= next_run:
            try:
                run_once()
            except Exception:
                # Keep the worker alive after a transient YiDa/DingTalk outage;
                # the next daily run will retry without affecting dashboard use.
                LOGGER.exception("directory_sync_failed")
            next_run = time.monotonic() + DIRECTORY_SYNC_INTERVAL_SECONDS
        time.sleep(min(60, max(1, next_run - time.monotonic())))


if __name__ == "__main__":
    main()
