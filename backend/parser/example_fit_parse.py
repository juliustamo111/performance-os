"""Small example script for parsing one downloaded FIT file."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.parser.fit_parser import FitParser


def main() -> None:
    """Parse the first FIT file found under the Garmin raw activity directory."""
    activities_dir = Path("data/raw/garmin/activities")
    fit_files = sorted(activities_dir.glob("*.fit"))
    if not fit_files:
        raise FileNotFoundError(f"No FIT files found in {activities_dir}")

    parser = FitParser()
    for fit_path in fit_files:
        try:
            activity = parser.parse(fit_path)
        except ValueError:
            continue

        print(f"sport: {activity.sport.value}")
        print(f"distance: {activity.distance}")
        print(f"duration: {activity.duration}")
        print(f"laps: {len(activity.laps)}")
        print(f"samples: {len(activity.samples)}")
        return

    raise FileNotFoundError(
        f"No parseable FIT files found in {activities_dir}; the current raw artifacts are not valid FIT binaries"
    )


if __name__ == "__main__":
    main()
