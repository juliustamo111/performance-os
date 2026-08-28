"""Garmin import source for downloading raw Garmin data."""

import json
import logging
from pathlib import Path
from typing import Any, Iterable, Optional, Union

from garth import Client

from backend.import_engine.base import ImportSource


logger = logging.getLogger(__name__)


class ActivityMetadata:
    """Lightweight conceptual model for Garmin activity metadata."""

    def __init__(
        self,
        activity_id: str,
        activity_name: Optional[str] = None,
        sport: Optional[str] = None,
        start_time: Optional[str] = None,
        distance: Optional[float] = None,
        duration: Optional[float] = None,
        has_fit_file: bool = False,
    ) -> None:
        """Create Garmin activity metadata for a single activity."""
        self.activity_id = activity_id
        self.activity_name = activity_name
        self.sport = sport
        self.start_time = start_time
        self.distance = distance
        self.duration = duration
        self.has_fit_file = has_fit_file


class GarminImportSource(ImportSource):
    """Concrete import source for Garmin activities and FIT files."""

    def __init__(
        self,
        output_dir: Optional[Union[Path, str]] = None,
        email: Optional[str] = None,
        password: Optional[str] = None,
    ) -> None:
        """Initialize the Garmin import source."""
        self.output_dir = Path(output_dir or "data/raw/garmin")
        self.activities_dir = self.output_dir / "activities"
        self.activities_dir.mkdir(parents=True, exist_ok=True)
        self.email = email
        self.password = password
        self.client: Optional[Client] = None

    def connect(self) -> None:
        """Authenticate with Garmin using Garth."""
        if not self.email or not self.password:
            raise ValueError("Garmin email and password are required for authentication")

        logger.info("Connecting to Garmin...")
        self.client = Client()
        self.client.login(self.email, self.password)
        logger.info("✓ Connected")

    def list_activities(self) -> Iterable[ActivityMetadata]:
        """List available Garmin activities as lightweight metadata objects."""
        if self.client is None:
            self.connect()

        assert self.client is not None

        # Garth is used only for authentication and authenticated HTTP access.
        # The activity list endpoint is taken from Garmin Connect's authenticated
        # activity search API and returns a list of activity metadata payloads.
        activities = self.client.connectapi(
            "activitylist-service/activities/search/activities?start=0&limit=20"
        )
        if not isinstance(activities, list):
            raise TypeError("Unexpected Garmin activity list response")

        logger.info("Found %d activities", len(activities))

        metadata_items: list[ActivityMetadata] = []
        for activity in activities:
            activity_id = activity.get("activityId") or activity.get("activity_id")
            if not activity_id:
                continue

            sport = activity.get("activityType")
            if isinstance(sport, dict):
                sport = sport.get("typeKey")

            metadata_items.append(
                ActivityMetadata(
                    activity_id=str(activity_id),
                    activity_name=activity.get("activityName") or activity.get("activity_name"),
                    sport=sport or activity.get("sport"),
                    start_time=activity.get("startTimeGMT") or activity.get("start_time_gmt"),
                    distance=activity.get("distance"),
                    duration=activity.get("duration"),
                    has_fit_file=False,
                )
            )

        return metadata_items

    def download_activity(self, activity_id: str) -> Optional[dict[str, Any]]:
        """Download the raw Garmin activity artifact bundle for one activity."""
        if self.client is None:
            self.connect()

        assert self.client is not None

        metadata_path = self.activities_dir / f"{activity_id}.json"
        fit_path = self.activities_dir / f"{activity_id}.fit"

        if metadata_path.exists() and fit_path.exists():
            logger.info("Skipping existing activity %s", activity_id)
            return {
                "activity_id": activity_id,
                "metadata_path": str(metadata_path),
                "fit_path": str(fit_path),
                "skipped": True,
            }

        # Garth is used only for authentication and authenticated HTTP access.
        # The activity detail endpoint below comes from Garmin Connect's authenticated
        # activity API and returns the full activity metadata payload for a single item.
        activity_payload = self.client.connectapi(f"activity-service/activity/{activity_id}")
        metadata_path.write_text(json.dumps(activity_payload, indent=2), encoding="utf-8")

        # Garmin's FIT export is retrieved through Garth's authenticated download flow.
        # This uses the same authenticated client session as the metadata API but
        # requests the binary activity export response rather than the JSON payload.
        fit_bytes = self.client.download(
            f"activity-service/activity/{activity_id}?download=true&format=fit"
        )
        fit_path.write_bytes(fit_bytes)

        logger.info("Downloaded activity %s", activity_id)
        return {
            "activity_id": activity_id,
            "metadata_path": str(metadata_path),
            "fit_path": str(fit_path),
            "skipped": False,
        }

    def close(self) -> None:
        """Close any open Garmin resources."""
        self.client = None
