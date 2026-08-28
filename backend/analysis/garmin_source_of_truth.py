"""Inspect FIT lap and workout-step fields to identify Garmin's interval pace source of truth."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

import fitdecode


class GarminSourceOfTruthInspector:
    """Inspect raw FIT data to compare candidate pace sources for each hard interval."""

    def inspect(self, fit_path: Path) -> List[dict]:
        rows: List[dict] = []
        with fitdecode.FitReader(str(fit_path)) as fit_file:
            for frame in fit_file:
                if getattr(frame, 'name', None) != 'lap' or not hasattr(frame, 'get_value'):
                    continue
                total_timer_time = frame.get_value('total_timer_time')
                total_elapsed_time = frame.get_value('total_elapsed_time')
                total_distance = frame.get_value('total_distance')
                enhanced_avg_speed = frame.get_value('enhanced_avg_speed')
                if total_distance != 400.0:
                    continue
                timer_pace = round(total_timer_time / (total_distance / 1000.0), 2) if total_timer_time else None
                elapsed_pace = round(total_elapsed_time / (total_distance / 1000.0), 2) if total_elapsed_time else None
                speed_pace = round(1000.0 / enhanced_avg_speed, 2) if enhanced_avg_speed else None
                rows.append(
                    {
                        'rep': len(rows) + 1,
                        'timer_time': total_timer_time,
                        'elapsed_time': total_elapsed_time,
                        'distance': total_distance,
                        'enhanced_avg_speed': enhanced_avg_speed,
                        'timer_pace': timer_pace,
                        'elapsed_pace': elapsed_pace,
                        'speed_pace': speed_pace,
                    }
                )
        return rows


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print('Error: expected exactly one FIT file path.', file=sys.stderr)
        return 1

    fit_path = Path(argv[0]).expanduser()
    if not fit_path.exists():
        print(f'Error: file not found: {argv[0]}', file=sys.stderr)
        return 1

    inspector = GarminSourceOfTruthInspector()
    rows = inspector.inspect(fit_path)
    print('Rep | Timer Time | Elapsed Time | Enhanced Avg Speed | Timer Pace | Elapsed Pace | Speed Pace')
    for row in rows:
        print(f"{row['rep']} | {row['timer_time']} | {row['elapsed_time']} | {row['enhanced_avg_speed']} | {row['timer_pace']} | {row['elapsed_pace']} | {row['speed_pace']}")
    return 0


if __name__ == '__main__':
    main()
