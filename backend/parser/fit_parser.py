"""FIT parser for converting Garmin-style FIT files into the canonical Activity model.

This parser uses the official fitdecode library to read workout data and map the
relevant fields into the internal source-agnostic Activity dataclasses.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

import fitdecode

from backend.models.activity import Activity, ActivityMetadata, Lap, Sample, Sport


logger = logging.getLogger(__name__)


class FitParser:
    """Parse a FIT file into the canonical Performance OS Activity model.

    The first version focuses on core workout metadata, summary metrics, laps,
and recorded samples. Segment, weather, and investigation data are ignored.
    """

    def parse(self, path: Path) -> Activity:
        """Parse a single FIT file and return a canonical Activity instance.

        Args:
            path: Path to the FIT file on disk.

        Raises:
            FileNotFoundError: If the FIT file does not exist.
            ValueError: If the file cannot be parsed as FIT content.
        """
        if not path.exists():
            raise FileNotFoundError(f"FIT file does not exist: {path}")

        try:
            with fitdecode.FitReader(str(path)) as fit_file:
                return self._parse_fit_file(path, fit_file)
        except fitdecode.FitError as exc:
            raise ValueError(f"Unable to parse FIT file: {path}") from exc

    def _parse_fit_file(self, path: Path, fit_file: Any) -> Activity:
        """Convert a FIT reader into an Activity model."""
        activity = Activity(
            id=path.stem,
            source="fit",
            sport=Sport.OTHER,
        )

        activity.metadata = ActivityMetadata(
            external_id=None,
            source="fit",
            fit_filename=path.name,
            imported_at=None,
            parser_version="0.1.0",
        )

        for frame in fit_file:
            if type(frame).__name__ == "FitDefinitionMessage":
                continue

            frame_name = getattr(frame, "name", None)
            if not frame_name:
                continue

            if frame_name == "file_id":
                self._apply_file_id(activity, frame)
            elif frame_name == "device_info":
                self._apply_device_info(activity, frame)
            elif frame_name == "session":
                self._apply_session(activity, frame)
            elif frame_name == "lap":
                self._apply_lap(activity, frame)
            elif frame_name == "record":
                self._apply_record(activity, frame)
            elif frame_name == "activity":
                self._apply_activity(activity, frame)
            elif frame_name == "workout_step":
                self._apply_workout_step(activity, frame)

        if activity.sport == Sport.OTHER and activity.metadata:
            activity.metadata.parser_version = "0.1.0"

        return activity

    def _apply_file_id(self, activity: Activity, frame: Any) -> None:
        """Capture FIT file identifier information when present."""
        value = self._get_frame_value(frame, "type")
        if value is not None:
            activity.metadata.external_id = str(value)

    def _apply_device_info(self, activity: Activity, frame: Any) -> None:
        """Capture device details when present."""
        value = self._get_frame_value(frame, "manufacturer")
        if value is not None:
            activity.device = str(value)

    def _apply_session(self, activity: Activity, frame: Any) -> None:
        """Capture session-level workout metadata from the FIT session frame."""
        value = self._get_frame_value(frame, "sport")
        if value is not None:
            activity.sport = self._map_sport(value)

        field_mappings = [
            ("start_time", "start_time", False),
            ("total_timer_time", "duration", True),
            ("moving_time", "moving_time", True),
            ("total_distance", "distance", True),
            ("total_ascent", "elevation_gain", True),
            ("total_calories", "calories", True),
            ("avg_heart_rate", "avg_hr", True),
            ("max_heart_rate", "max_hr", True),
            ("avg_power", "avg_power", True),
            ("max_power", "max_power", True),
            ("avg_cadence", "avg_cadence", True),
            ("avg_speed", "avg_speed", True),
            ("max_speed", "max_speed", True),
            ("enhanced_avg_speed", "avg_speed", True),
            ("enhanced_max_speed", "max_speed", True),
        ]

        for field_name, target_attr, as_float in field_mappings:
            value = self._get_frame_value(frame, field_name)
            if value is None:
                continue
            if target_attr in {"avg_hr", "max_hr", "avg_power", "max_power", "avg_cadence", "avg_speed", "max_speed", "duration", "moving_time", "distance", "elevation_gain", "calories"} and as_float:
                setattr(activity, target_attr, float(value))
            else:
                setattr(activity, target_attr, value)

    def _apply_lap(self, activity: Activity, frame: Any) -> None:
        """Capture lap summaries into the canonical Lap model."""
        lap = Lap(lap_number=len(activity.laps) + 1)
        lap.raw_fields = self._extract_raw_fields(frame)
        value = self._get_frame_value(frame, "start_time")
        if value is not None:
            lap.start_time = value
        value = self._get_frame_value(frame, "total_timer_time")
        if value is not None:
            lap.duration = float(value)
        value = self._get_frame_value(frame, "total_distance")
        if value is not None:
            lap.distance = float(value)
        activity.laps.append(lap)

    def _apply_record(self, activity: Activity, frame: Any) -> None:
        """Capture recorded point samples into the canonical Sample model."""
        sample = Sample()
        for field_name in ["timestamp", "position_lat", "position_long", "altitude", "distance", "heart_rate", "power", "cadence", "speed", "enhanced_speed"]:
            value = self._get_frame_value(frame, field_name)
            if value is None:
                continue
            if field_name == "timestamp":
                sample.timestamp = value
            elif field_name == "position_lat" and value is not None:
                sample.latitude = self._convert_latitude(value)
            elif field_name == "position_long" and value is not None:
                sample.longitude = self._convert_longitude(value)
            elif field_name == "altitude" and value is not None:
                sample.elevation = float(value)
            elif field_name == "distance" and value is not None:
                sample.distance = float(value)
            elif field_name == "heart_rate" and value is not None:
                sample.heart_rate = float(value)
            elif field_name == "power" and value is not None:
                sample.power = float(value)
            elif field_name == "cadence" and value is not None:
                sample.cadence = float(value)
            elif field_name == "speed" and value is not None:
                sample.speed = float(value)
            elif field_name == "enhanced_speed" and value is not None and sample.speed is None:
                spd = float(value)
                if spd > 0:
                    sample.speed = spd
        activity.samples.append(sample)

    def _apply_activity(self, activity: Activity, frame: Any) -> None:
        """Capture activity-level metadata when available."""
        value = self._get_frame_value(frame, "sport")
        if value is not None:
            activity.sport = self._map_sport(value)

    def _apply_workout_step(self, activity: Activity, frame: Any) -> None:
        """Capture structured workout steps for later segmentation."""
        step = {
            "message_index": self._get_frame_value(frame, "message_index"),
            "duration_type": self._get_frame_value(frame, "duration_type"),
            "duration_value": self._get_frame_value(frame, "duration_value"),
            "target_type": self._get_frame_value(frame, "target_type"),
            "target_value": self._get_frame_value(frame, "target_value"),
            "target_hr_zone": self._get_frame_value(frame, "target_hr_zone"),
            "intensity": self._get_frame_value(frame, "intensity"),
            "raw_fields": self._extract_raw_fields(frame),
        }
        activity.workout_steps.append(step)

    def _extract_raw_fields(self, frame: Any) -> dict:
        """Extract the raw FIT field name/value pairs from a frame."""
        raw_fields: dict = {}
        if hasattr(frame, "get_values"):
            try:
                values = frame.get_values()
            except TypeError:
                values = None
            except Exception:
                values = None

            if values is not None:
                if isinstance(values, dict):
                    for key, value in values.items():
                        raw_fields[key] = value
                else:
                    try:
                        for key, value in values:
                            if isinstance(key, str):
                                raw_fields[key] = value
                    except Exception:
                        pass

        if hasattr(frame, "fields"):
            for field in frame.fields:
                field_name = None
                field_def = getattr(field, "field_def", None)
                if field_def is not None:
                    field_name = getattr(field_def, "name", None)
                if not field_name:
                    field_name = getattr(field, "name", None)
                if field_name is not None:
                    value = getattr(field, "value", None)
                    if value is None:
                        value = getattr(field, "raw_value", None)
                    raw_fields[field_name] = value
        return raw_fields

    def _get_frame_value(self, frame: Any, field_name: str) -> Any:
        """Read a FIT field value from either a legacy frame or a modern data message."""
        if hasattr(frame, "get_value"):
            try:
                return frame.get_value(field_name)
            except Exception:
                pass

        if hasattr(frame, "get_values"):
            try:
                values = frame.get_values()
                if isinstance(values, dict):
                    return values.get(field_name)
            except Exception:
                pass

        if hasattr(frame, "fields"):
            for field in frame.fields:
                if getattr(field, "name", None) == field_name:
                    return getattr(field, "value", None)

        return None

    def _map_sport(self, value: Any) -> Sport:
        """Map FIT sport values to the canonical Sport enum."""
        if isinstance(value, str):
            normalized = value.lower()
        else:
            normalized = str(value).lower()

        if "run" in normalized:
            return Sport.RUN
        if "ride" in normalized or "bike" in normalized or "cycle" in normalized or "cycling" in normalized:
            return Sport.RIDE
        if "swim" in normalized:
            return Sport.SWIM
        return Sport.OTHER

    def _convert_latitude(self, value: Any) -> float:
        """Convert a FIT latitude semicircle value into decimal degrees."""
        return float(value) * 180 / (2**31)

    def _convert_longitude(self, value: Any) -> float:
        """Convert a FIT longitude semicircle value into decimal degrees."""
        return float(value) * 180 / (2**31)


def main() -> None:
    """Run a simple parser smoke test against the first local FIT file."""
    activities_dir = Path("data/raw/garmin/activities")
    fit_files = sorted(activities_dir.glob("*.fit"))
    if not fit_files:
        print("No FIT files found in data/raw/garmin/activities")
        raise SystemExit(0)

    parser = FitParser()
    activity = None
    last_error = None

    for fit_path in fit_files:
        try:
            activity = parser.parse(fit_path)
            break
        except Exception as exc:  # pragma: no cover - smoke test entry point
            last_error = exc

    if activity is None:
        print(f"Parser test failed: {last_error}")
        raise SystemExit(1) from last_error

    print("----------------------------------")
    print("FIT Parser Test")
    print("----------------------------------")
    print(f"File: {fit_path}")
    print(f"Sport: {activity.sport.value}")
    print(f"Start time: {activity.start_time}")
    print(f"Distance: {activity.distance}")
    print(f"Duration: {activity.duration}")
    print(f"Elevation gain: {activity.elevation_gain}")
    print(f"Calories: {activity.calories}")
    print()
    print(f"Average HR: {activity.avg_hr}")
    print(f"Max HR: {activity.max_hr}")
    print(f"Average Power: {activity.avg_power}")
    print(f"Max Power: {activity.max_power}")
    print(f"Average Cadence: {activity.avg_cadence}")
    print(f"Average Speed: {activity.avg_speed}")
    print(f"Max Speed: {activity.max_speed}")
    print()
    print(f"Laps: {len(activity.laps)}")
    print(f"Samples: {len(activity.samples)}")
    print()
    print("✓ Parser test passed")


if __name__ == "__main__":
    main()
