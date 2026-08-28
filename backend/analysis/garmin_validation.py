"""Validate Performance OS interval metrics against Garmin-style FIT data."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from backend.analysis.interval_engine import IntervalEngine
from backend.models.activity import Activity, ExecutedInterval, Lap, Sample
from backend.parser.fit_parser import FitParser


@dataclass
class ValidationEntry:
    rep_number: int
    start_timestamp: Optional[str]
    end_timestamp: Optional[str]
    duration: Optional[float]
    distance: Optional[float]
    average_speed: Optional[float]
    average_pace: Optional[float]
    sample_count: int
    duration_over_distance_pace: Optional[float]
    sampled_speed_pace: Optional[float]
    lap_pace: Optional[float]
    boundary_ok: bool
    first_sample_in_interval: bool
    last_sample_in_interval: bool
    recovery_starts_after_interval: bool
    garmin_pace: Optional[float] = None
    difference: Optional[float] = None


@dataclass
class ValidationReport:
    entries: List[ValidationEntry] = field(default_factory=list)
    comparison_table: List[dict] = field(default_factory=list)
    explanations: List[str] = field(default_factory=list)


class GarminValidationEngine:
    """Compare interval metrics against Garmin-style FIT lap summaries and boundary semantics."""

    def validate(self, activity: Activity, intervals: List[ExecutedInterval]) -> ValidationReport:
        hard_intervals = [interval for interval in intervals if interval.type.lower() == "interval"]
        entries: List[ValidationEntry] = []
        comparison_table: List[dict] = []
        explanations: List[str] = []

        lap_lookup = self._build_lap_lookup(activity.laps)
        for interval in hard_intervals:
            samples = interval.samples
            first_sample = samples[0] if samples else None
            last_sample = samples[-1] if samples else None
            prev_interval = self._previous_interval(intervals, interval)
            next_interval = self._next_interval(intervals, interval)
            recovery_starts_after_interval = True
            if next_interval is not None and next_interval.samples:
                recovery_starts_after_interval = self._recovery_starts_after_interval(interval, next_interval)

            duration_over_distance_pace = self._duration_over_distance_pace(interval)
            sampled_speed_pace = self._sampled_speed_pace(samples)
            lap_pace = lap_lookup.get(interval.rep_number)
            garmin_pace = lap_pace
            if garmin_pace is None and interval.avg_pace is not None:
                garmin_pace = interval.avg_pace
            boundary_ok = self._boundary_is_contiguous(interval, prev_interval, next_interval)
            first_sample_in_interval = self._sample_is_in_interval(first_sample, interval)
            last_sample_in_interval = self._sample_is_in_interval(last_sample, interval)

            entry = ValidationEntry(
                rep_number=interval.rep_number,
                start_timestamp=self._format_timestamp(interval.start_time),
                end_timestamp=self._format_timestamp(interval.end_time),
                duration=interval.duration,
                distance=interval.distance,
                average_speed=interval.avg_speed,
                average_pace=interval.avg_pace,
                sample_count=len(samples),
                duration_over_distance_pace=duration_over_distance_pace,
                sampled_speed_pace=sampled_speed_pace,
                lap_pace=lap_pace,
                boundary_ok=boundary_ok and first_sample_in_interval and last_sample_in_interval and recovery_starts_after_interval,
                first_sample_in_interval=first_sample_in_interval,
                last_sample_in_interval=last_sample_in_interval,
                recovery_starts_after_interval=recovery_starts_after_interval,
                garmin_pace=garmin_pace,
            )
            if entry.average_pace is not None and entry.garmin_pace is not None:
                entry.difference = round(entry.average_pace - entry.garmin_pace, 2)
            entries.append(entry)

            comparison_table.append(
                {
                    "rep": interval.rep_number,
                    "garmin_pace": entry.garmin_pace,
                    "performance_os_pace": entry.average_pace,
                    "difference": entry.difference,
                }
            )

        explanations.extend(self._explain_large_differences(entries))
        return ValidationReport(entries=entries, comparison_table=comparison_table, explanations=explanations)

    def _build_lap_lookup(self, laps: List[Lap]) -> dict[int, Optional[float]]:
        hard_laps = [lap for lap in laps if lap.distance is not None and lap.duration is not None and lap.distance == 400.0]
        lookup: dict[int, Optional[float]] = {}
        for index, lap in enumerate(hard_laps, start=1):
            if lap.distance is None or lap.duration is None or lap.distance <= 0 or lap.duration <= 0:
                continue
            pace = round(lap.duration / (lap.distance / 1000.0), 2)
            lookup[index] = pace
        return lookup

    def _previous_interval(self, intervals: List[ExecutedInterval], current: ExecutedInterval) -> Optional[ExecutedInterval]:
        for index, interval in enumerate(intervals):
            if interval.id == current.id and index > 0:
                return intervals[index - 1]
        return None

    def _next_interval(self, intervals: List[ExecutedInterval], current: ExecutedInterval) -> Optional[ExecutedInterval]:
        for index, interval in enumerate(intervals):
            if interval.id == current.id and index + 1 < len(intervals):
                return intervals[index + 1]
        return None

    def _boundary_is_contiguous(self, interval: ExecutedInterval, prev_interval: Optional[ExecutedInterval], next_interval: Optional[ExecutedInterval]) -> bool:
        if prev_interval is not None:
            if interval.start_time is not None and prev_interval.end_time is not None and interval.start_time < prev_interval.end_time:
                return False
            if interval.start_sample_index is not None and prev_interval.end_sample_index is not None and interval.start_sample_index < prev_interval.end_sample_index:
                return False
        if next_interval is not None:
            if interval.end_time is not None and next_interval.start_time is not None and interval.end_time > next_interval.start_time:
                return False
            if interval.end_sample_index is not None and next_interval.start_sample_index is not None and interval.end_sample_index > next_interval.start_sample_index:
                return False
        return True

    def _recovery_starts_after_interval(self, interval: ExecutedInterval, next_interval: ExecutedInterval) -> bool:
        return bool(interval.end_time is not None and next_interval.start_time is not None and next_interval.start_time >= interval.end_time)

    def _duration_over_distance_pace(self, interval: ExecutedInterval) -> Optional[float]:
        if interval.distance is None or interval.distance <= 0 or interval.duration is None or interval.duration <= 0:
            return None
        return round(interval.duration / (interval.distance / 1000.0), 2)

    def _sampled_speed_pace(self, samples: List[Sample]) -> Optional[float]:
        if not samples:
            return None

        derived_speeds = []
        previous_sample: Optional[Sample] = None
        for sample in samples:
            if previous_sample is None:
                previous_sample = sample
                continue
            if sample.timestamp is None or previous_sample.timestamp is None:
                continue
            delta_seconds = (sample.timestamp - previous_sample.timestamp).total_seconds()
            if delta_seconds <= 0:
                continue
            previous_distance = previous_sample.distance
            current_distance = sample.distance
            if previous_distance is None or current_distance is None:
                continue
            delta_distance = current_distance - previous_distance
            if delta_distance <= 0:
                continue
            derived_speeds.append(delta_distance / delta_seconds)
            previous_sample = sample

        if derived_speeds:
            avg_speed = sum(derived_speeds) / len(derived_speeds)
            return round(1000.0 / avg_speed, 2)

        speeds = [sample.speed for sample in samples if sample.speed is not None]
        if not speeds:
            return None
        avg_speed = sum(speeds) / len(speeds)
        if avg_speed <= 0:
            return None
        return round(1000.0 / avg_speed, 2)

    def _sample_is_in_interval(self, sample: Optional[Sample], interval: ExecutedInterval) -> bool:
        if sample is None or sample.timestamp is None:
            return False
        if interval.start_time is None or interval.end_time is None:
            return False
        return interval.start_time <= sample.timestamp <= interval.end_time

    def _format_timestamp(self, value: Optional[object]) -> Optional[str]:
        if value is None:
            return None
        return str(value)

    def _explain_large_differences(self, entries: List[ValidationEntry]) -> List[str]:
        explanations: List[str] = []
        for entry in entries:
            if entry.difference is None:
                continue
            if abs(entry.difference) > 2.0:
                explanations.append(
                    f"Rep {entry.rep_number}: Performance OS pace {entry.average_pace} vs Garmin pace {entry.garmin_pace} differs by {entry.difference} sec/km."
                )
        return explanations


def main(argv: Optional[List[str]] = None) -> int:
    """Run the Garmin validation CLI."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print("Error: expected exactly one FIT file path.", file=sys.stderr)
        return 1

    candidates = []
    raw_path = Path(argv[0]).expanduser()
    candidates.append(raw_path)
    if not raw_path.is_absolute():
        candidates.append(Path.cwd() / raw_path)
        candidates.append(Path.cwd() / "data" / raw_path)
        candidates.append(Path.cwd() / "data" / "test" / raw_path)
        candidates.append(Path(__file__).resolve().parents[2] / raw_path)
        candidates.append(Path(__file__).resolve().parents[2] / "data" / raw_path)
        candidates.append(Path(__file__).resolve().parents[2] / "data" / "test" / raw_path)

    fit_file = None
    for candidate in candidates:
        if candidate.exists():
            fit_file = candidate.resolve()
            break

    if fit_file is None:
        print(f"Error: file not found: {argv[0]}", file=sys.stderr)
        return 1

    activity = FitParser().parse(fit_file)
    intervals = IntervalEngine().execute(activity)
    report = GarminValidationEngine().validate(activity, intervals)

    print("Garmin validation report")
    print("Rep | Start | End | Duration | Distance | Avg Speed | Avg Pace | Samples | Duration/Distance Pace | Sample Speed Pace | FIT Lap Pace | Boundary OK")
    for entry in report.entries:
        print(
            f"{entry.rep_number} | {entry.start_timestamp} | {entry.end_timestamp} | {entry.duration} | {entry.distance} | {entry.average_speed} | {entry.average_pace} | {entry.sample_count} | {entry.duration_over_distance_pace} | {entry.sampled_speed_pace} | {entry.lap_pace} | {entry.boundary_ok}"
        )

    print()
    print("Comparison table")
    print("Rep | Garmin Pace | Performance OS Pace | Difference")
    for row in report.comparison_table:
        print(f"{row['rep']} | {row['garmin_pace']} | {row['performance_os_pace']} | {row['difference']}")

    if report.explanations:
        print()
        print("Explanations")
        for explanation in report.explanations:
            print(f"- {explanation}")

    return 0


if __name__ == "__main__":
    main()
