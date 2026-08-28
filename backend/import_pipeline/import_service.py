"""Generic import service for parsing and validating FIT files."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Sequence, Union

from backend.models.activity import Activity, Sport
from backend.parser.fit_parser import FitParser


class ImportService:
    """Parse FIT files and return validated Activity objects."""

    def __init__(self, parser: Optional[FitParser] = None) -> None:
        self.parser = parser or FitParser()

    def import_files(self, paths: Sequence[Union[Path, str]]) -> List[Activity]:
        """Parse and validate each provided FIT file path."""
        imported: List[Activity] = []
        for raw_path in paths:
            path = Path(raw_path)
            if not path.exists():
                continue
            try:
                activity = self.parser.parse(path)
            except Exception:
                continue

            if self._is_valid(activity):
                imported.append(activity)

        return imported

    def _is_valid(self, activity: Activity) -> bool:
        """Validate that the parsed activity has the minimum required fields."""
        if not activity.id:
            return False
        if activity.sport is None:
            return False
        return activity.sport != Sport.OTHER or activity.duration is not None or activity.distance is not None
