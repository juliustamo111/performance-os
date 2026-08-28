"""Sync service for orchestrating raw import flows."""

import logging
import os
import sys
from pathlib import Path
from typing import Any, Iterable, Optional

from dotenv import load_dotenv

try:
    from .base import ImportSource
    from .parser import Parser
except ImportError:  # pragma: no cover - supports direct script execution
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from backend.import_engine.base import ImportSource
    from backend.import_engine.parser import Parser


logger = logging.getLogger(__name__)


def find_project_root(start: Path) -> Path:
    """Locate the project root by walking upward from the given path."""
    current = start.resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists() or (candidate / ".gitignore").exists():
            return candidate
    return current


class SyncService:
    """Coordinates import source retrieval and raw artifact preservation."""

    def __init__(self, source: ImportSource, parser: Optional[Parser] = None) -> None:
        """Create a sync service with a source and an optional parser."""
        self.source = source
        self.parser = parser

    def sync(self) -> Iterable[Any]:
        """Run the raw import pipeline for the configured source."""
        self.source.connect()
        try:
            activities = list(self.source.list_activities())
            logger.info("Found %d activities", len(activities))

            results: list[Any] = []
            for index, activity in enumerate(activities, start=1):
                logger.info("Downloading activity %d/%d: %s", index, len(activities), activity.activity_id)
                result = self.source.download_activity(activity.activity_id)
                if result is not None:
                    results.append(result)
            return results
        finally:
            self.source.close()


def main() -> None:
    """Run the Garmin raw-data import sync from the command line."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    project_root = find_project_root(Path(__file__).resolve())
    env_path = project_root / ".env"
    load_dotenv(dotenv_path=env_path)

    email = os.getenv("GARMIN_EMAIL")
    password = os.getenv("GARMIN_PASSWORD")

    if not email or not password:
        raise RuntimeError(
            "Missing Garmin credentials. Create a local .env file at the project root with GARMIN_EMAIL and GARMIN_PASSWORD set."
        )

    try:
        from .garmin import GarminImportSource
    except ImportError:  # pragma: no cover - supports direct script execution
        from backend.import_engine.garmin import GarminImportSource

    logger.info("Loaded Garmin credentials from %s", env_path)
    source = GarminImportSource(email=email, password=password)
    service = SyncService(source)
    service.sync()


if __name__ == "__main__":
    main()
