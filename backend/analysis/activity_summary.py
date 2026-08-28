"""Local smoke-test CLI for parsing, validating, and summarizing a FIT file."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List

from backend.analysis.segmenter import Segmenter
from backend.models.activity import Activity, Segment
from backend.parser.fit_parser import FitParser


class ActivityValidationError(Exception):
    """Raised when a parsed activity fails MVP validation."""


def validate_activity(activity: Activity) -> None:
    """Validate the parsed activity for the MVP smoke test."""
    errors: List[str] = []
    if not activity.id:
        errors.append("activity id is missing")
    if activity.sport is None:
        errors.append("sport is missing")
    if activity.duration is None and activity.distance is None:
        errors.append("duration and distance are both missing")

    if errors:
        raise ActivityValidationError("; ".join(errors))


def format_value(value: object) -> str:
    return "n/a" if value in (None, "") else str(value)


def print_summary(activity: Activity) -> None:
    print("--------------------------------------------------")
    print("Activity Summary")
    print("--------------------------------------------------")
    print(f"File: {activity.metadata.fit_filename if activity.metadata else 'n/a'}")
    print(f"Sport: {activity.sport.value if activity.sport else 'n/a'}")
    print(f"Date: {activity.start_time if activity.start_time else 'n/a'}")
    print(f"Distance: {format_value(activity.distance)}")
    print(f"Duration: {format_value(activity.duration)}")
    print(f"Elevation Gain: {format_value(activity.elevation_gain)}")
    print()
    print(f"Average HR: {format_value(activity.avg_hr)}")
    print(f"Max HR: {format_value(activity.max_hr)}")
    print()
    print(f"Average Power: {format_value(activity.avg_power)}")
    print(f"Max Power: {format_value(activity.max_power)}")
    print()
    print(f"Average Cadence: {format_value(activity.avg_cadence)}")
    print()
    print(f"Average Speed: {format_value(activity.avg_speed)}")
    print(f"Max Speed: {format_value(activity.max_speed)}")
    print()
    print(f"Number of Laps: {len(activity.laps)}")
    print(f"Number of Samples: {len(activity.samples)}")
    print(f"Number of Segments: {len(activity.segments)}")
    print()
    print("--------------------------------------------------")
    print("Segments")
    print("--------------------------------------------------")
    for index, segment in enumerate(activity.segments, start=1):
        print(f"Segment {index}")
        print(f"Type: {segment.type.value if segment.type else 'n/a'}")
        print(f"Distance: {format_value(segment.distance)}")
        print(f"Duration: {format_value(segment.duration)}")
        print(f"Average HR: {format_value(segment.avg_hr)}")
        print(f"Average Speed: {format_value(segment.avg_speed)}")
        print()


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python3 -m backend.analysis.activity_summary <fit_file>")
        raise SystemExit(1)

    fit_path = Path(sys.argv[1]).expanduser().resolve()
    if not fit_path.exists():
        print(f"✗ File not found: {fit_path}")
        raise SystemExit(1)
    if not fit_path.is_file():
        print(f"✗ Not a file: {fit_path}")
        raise SystemExit(1)

    parser = FitParser()
    try:
        activity = parser.parse(fit_path)
    except Exception as exc:
        print(f"✗ Unable to parse FIT file: {exc}")
        raise SystemExit(1) from exc

    try:
        validate_activity(activity)
    except ActivityValidationError as exc:
        print(f"✗ Validation failed: {exc}")
        raise SystemExit(1) from exc

    segmenter = Segmenter()
    activity = segmenter.segment(activity)
    print_summary(activity)
    print(f"Segmentation strategy: {segmenter.last_strategy}")
    print(f"Records: {len(activity.samples)}")
    print(f"Laps: {len(activity.laps)}")
    print(f"Segments: {len(activity.segments)}")
    print("✓ Activity parsed successfully")


if __name__ == "__main__":
    main()
