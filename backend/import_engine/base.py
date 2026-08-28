"""Base abstractions for import sources in Performance OS."""

from abc import ABC, abstractmethod
from typing import Any, Iterable, Optional


class ImportSource(ABC):
    """Abstract base class for all external data import sources."""

    @abstractmethod
    def connect(self) -> None:
        """Establish a connection to the source."""

    @abstractmethod
    def list_activities(self) -> Iterable[Any]:
        """Return metadata for available activities from the source."""

    @abstractmethod
    def download_activity(self, activity_id: str) -> Optional[Any]:
        """Download raw data for a single activity and return a result object."""

    @abstractmethod
    def close(self) -> None:
        """Close any open connections or resources."""
