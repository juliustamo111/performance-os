"""Read-only debugging report for comparing FIT laps against engine intervals."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List, Optional

from backend.models.activity import Activity, ExecutedInterval, Lap
from backend.analysis.interval_engine import IntervalEngine
from backend.parser.fit_parser import FitParser


def build_lap_interval_debug_report(activity: Activity, intervals: List[ExecutedInterval]) -> str:
    """Build a human-readable report comparing FIT laps to engine intervals."""
    lines: List[str] = []
    lines.append("Lap/Interval Debug Report")
    lines.append("=" * 80)
    lines.append("")

    total_fit_laps = len(activity.laps)
    total_engine_intervals = len(intervals)
    lines.append(f"Total FIT laps: {total_fit_laps}")
    lines.append(f"Total engine intervals: {total_engine_intervals}")
    lines.append("")

    lines.append("FIT laps")
    lines.append("-" * 80)
    for index, lap in enumerate(activity.laps, start=1):
        start_time = lap.raw_fields.get("start_time") or getattr(lap, "start_time", None)
        end_time = lap.raw_fields.get("timestamp") or getattr(lap, "start_time", None)
        elapsed = lap.raw_fields.get("total_timer_time") or lap.raw_fields.get("total_elapsed_time")
        distance = lap.raw_fields.get("total_distance")
        avg_speed = lap.raw_fields.get("enhanced_avg_speed") or lap.raw_fields.get("avg_speed")
        avg_pace = None
        if distance and elapsed and distance > 0:
            avg_pace = round(float(elapsed) / (float(distance) / 1000.0), 2)

        lines.append(f"Lap {index}")
        lines.append(f"  Start timestamp: {start_time}")
        lines.append(f"  End timestamp: {end_time}")
        lines.append(f"  Elapsed time: {elapsed}")
        lines.append(f"  Distance: {distance}")
        lines.append(f"  Avg speed: {avg_speed}")
        lines.append(f"  Average pace: {avg_pace}")
        lines.append(f"  Lap trigger/event type: {lap.raw_fields.get('lap_trigger')} / {lap.raw_fields.get('event_type')}")
        lines.append(f"  Message index: {lap.raw_fields.get('message_index')}")
        lines.append("")

    lines.append("Engine intervals")
    lines.append("-" * 80)
    for index, interval in enumerate(intervals, start=1):
        lines.append(f"Interval {index}")
        lines.append(f"  Interval number: {interval.rep_number}")
        lines.append(f"  Type: {interval.type}")
        lines.append(f"  Start timestamp: {interval.start_time}")
        lines.append(f"  End timestamp: {interval.end_time}")
        lines.append(f"  Duration: {interval.duration}")
        lines.append(f"  Distance: {interval.distance}")
        lines.append(f"  Calculated pace: {interval.avg_pace}")
        lines.append(f"  Sample range: {interval.start_sample_index}-{interval.end_sample_index}")
        lines.append("")

    lines.append("Comparison table")
    lines.append("-" * 80)
    lines.append("")
    lines.append("Engine Interval | Matching FIT Lap | Time Overlap | Pace Difference | Distance Difference | Flag")
    lines.append("-" * 80)

    matched_intervals = 0
    unmatched_intervals = 0
    duplicated_fit_matches = 0
    offset_detected = False
    extra_laps = 0
    missing_laps = 0
    flagged = []
    overlap_scores: List[int] = []
    pace_differences: List[float] = []
    comparison_rows: List[dict] = []
    fit_cursor = 0
    matched_lap_indices: set[int] = set()

    for interval_index, interval in enumerate(intervals, start=1):
        interval_start = interval.start_time
        interval_end = interval.end_time
        best_match: Optional[tuple[int, Lap, int]] = None

        while fit_cursor < len(activity.laps):
            lap = activity.laps[fit_cursor]
            lap_start = lap.raw_fields.get("start_time") or getattr(lap, "start_time", None)
            lap_end = lap.raw_fields.get("timestamp") or getattr(lap, "start_time", None)
            if not lap_start or not lap_end:
                fit_cursor += 1
                continue

            if lap_end < interval_start:
                fit_cursor += 1
                continue

            if interval_end is not None and interval_end < lap_start:
                break

            if fit_cursor in matched_lap_indices or _is_warmup_or_cooldown_lap(lap):
                fit_cursor += 1
                continue

            candidate_cursor = fit_cursor
            while candidate_cursor < len(activity.laps):
                candidate_lap = activity.laps[candidate_cursor]
                candidate_start = candidate_lap.raw_fields.get("start_time") or getattr(candidate_lap, "start_time", None)
                candidate_end = candidate_lap.raw_fields.get("timestamp") or getattr(candidate_lap, "start_time", None)
                if not candidate_start or not candidate_end:
                    candidate_cursor += 1
                    continue

                if candidate_end < interval_start:
                    candidate_cursor += 1
                    continue

                if interval_end < candidate_start:
                    break

                if candidate_cursor in matched_lap_indices or _is_warmup_or_cooldown_lap(candidate_lap):
                    candidate_cursor += 1
                    continue

                overlap = _timestamp_overlap(candidate_start, candidate_end, interval_start, interval_end)
                if best_match is None or overlap > best_match[0]:
                    best_match = (overlap, candidate_lap, candidate_cursor)

                candidate_cursor += 1

            if best_match is not None:
                break

            fit_cursor += 1

        if best_match is None:
            unmatched_intervals += 1
            comparison_rows.append(
                {
                    "interval_index": interval_index,
                    "lap_number": None,
                    "overlap": 0,
                    "pace_diff_seconds": None,
                    "distance_diff": None,
                    "flag": "no-match",
                    "lap": None,
                    "interval": interval,
                    "lap_pace": None,
                    "interval_pace": interval.avg_pace,
                }
            )
            lines.append(f"Interval {interval_index} | none | 0% | n/a | n/a | no-match")
            continue

        overlap, lap, matched_lap_index = best_match
        if matched_lap_index in matched_lap_indices:
            duplicated_fit_matches += 1
        matched_lap_indices.add(matched_lap_index)
        fit_cursor = matched_lap_index + 1
        matched_intervals += 1
        overlap_scores.append(overlap)

        lap_start = lap.raw_fields.get("start_time") or getattr(lap, "start_time", None)
        lap_end = lap.raw_fields.get("timestamp") or getattr(lap, "start_time", None)

        lap_elapsed = lap.raw_fields.get("total_timer_time") or lap.raw_fields.get("total_elapsed_time")
        lap_distance = lap.raw_fields.get("total_distance")
        interval_distance = interval.distance

        lap_pace = None
        if lap_distance and lap_elapsed and lap_distance > 0:
            lap_pace = round(float(lap_elapsed) / (float(lap_distance) / 1000.0), 2)
        interval_pace = interval.avg_pace
        pace_diff_seconds = None
        if lap_pace is not None and interval_pace is not None:
            pace_diff_seconds = round(abs(lap_pace - interval_pace), 2)
            pace_differences.append(pace_diff_seconds)

        distance_diff = None
        if lap_distance is not None and interval_distance is not None:
            distance_diff = round(abs(float(lap_distance) - float(interval_distance)), 2)

        flag = ""
        if overlap < 90:
            flag += "low-overlap"
        if pace_diff_seconds is not None and pace_diff_seconds > 10.0:
            flag += ",pace-mismatch" if flag else "pace-mismatch"
        if distance_diff is not None and distance_diff > 10.0:
            flag += ",distance-mismatch" if flag else "distance-mismatch"

        comparison_rows.append(
            {
                "interval_index": interval_index,
                "lap_number": matched_lap_index + 1,
                "overlap": overlap,
                "pace_diff_seconds": pace_diff_seconds,
                "distance_diff": distance_diff,
                "flag": flag or "ok",
                "lap": lap,
                "interval": interval,
                "lap_pace": lap_pace,
                "interval_pace": interval_pace,
            }
        )

        lines.append(f"Interval {interval_index} | Lap {matched_lap_index + 1} | {overlap}% | {pace_diff_seconds if pace_diff_seconds is not None else 'n/a'} | {distance_diff if distance_diff is not None else 'n/a'} | {flag or 'ok'}")

        if flag:
            flagged.append((interval_index, overlap, pace_diff_seconds, distance_diff))

        if lap_start and interval_start and lap_end and interval_end:
            if interval_end < lap_start or interval_start > lap_end:
                offset_detected = True

    if total_fit_laps > total_engine_intervals:
        extra_laps = total_fit_laps - total_engine_intervals
    if total_engine_intervals > total_fit_laps:
        missing_laps = total_engine_intervals - total_fit_laps

    lines.append("")
    lines.append("Detailed comparisons")
    lines.append("-" * 80)
    for row in comparison_rows:
        interval_index = row["interval_index"]
        interval = row["interval"]
        lap = row["lap"]
        if lap is None:
            lines.append(f"Interval {interval_index}:")
            lines.append("  Matched FIT Lap: none")
            lines.append("  Overlap: 0%")
            lines.append("  Engine pace: n/a")
            lines.append("  FIT pace: n/a")
            lines.append("  Difference: n/a")
            lines.append("  Recommendation: no matching FIT lap found")
            continue

        lines.append(f"Interval {interval_index}:")
        lines.append(f"  Matched FIT Lap: Lap {row['lap_number']}")
        lines.append(f"  Overlap: {row['overlap']}%")
        lines.append(f"  Engine pace: {row['interval_pace']}")
        lines.append(f"  FIT pace: {row['lap_pace']}")
        lines.append(f"  Difference: {row['pace_diff_seconds'] if row['pace_diff_seconds'] is not None else 'n/a'}")
        lines.append("  Recommendation: review the flagged intervals first if overlap is low or pace/distance differ greatly")

    lines.append("")
    lines.append("Flagged mismatches")
    lines.append("-" * 80)
    if flagged:
        for entry in flagged:
            interval_index, overlap, pace_diff_seconds, distance_diff = entry
            lines.append(f"Interval {interval_index}: overlap={overlap}%, pace_diff={pace_diff_seconds}, distance_diff={distance_diff}")
    else:
        lines.append("None")

    lines.append("")
    lines.append("Summary")
    lines.append("-" * 80)
    lines.append(f"Total matched intervals: {matched_intervals}")
    lines.append(f"Unmatched intervals: {unmatched_intervals}")
    lines.append(f"Duplicated FIT matches: {duplicated_fit_matches}")
    avg_overlap = round(sum(overlap_scores) / len(overlap_scores), 2) if overlap_scores else 0.0
    avg_pace_diff = round(sum(pace_differences) / len(pace_differences), 2) if pace_differences else 0.0
    lines.append(f"Average timestamp overlap: {avg_overlap}%")
    lines.append(f"Average pace difference: {avg_pace_diff}")
    lines.append(f"Offset detected: {'YES' if offset_detected else 'NO'}")
    lines.append(f"Extra laps: {extra_laps}")
    lines.append(f"Missing laps: {missing_laps}")
    lines.append("")
    lines.append("Recommendation:")
    lines.append("  Review the flagged intervals first; if overlap is low or pace/distance differ greatly, inspect the corresponding FIT lap trigger/event fields and workout-step index to determine whether the mismatch is due to warmup, repeat blocks, cooldown, or auto/manual laps.")
    return "\n".join(lines)


def _timestamp_overlap(lap_start: datetime, lap_end: datetime, interval_start: datetime, interval_end: datetime) -> int:
    overlap_start = max(lap_start, interval_start)
    overlap_end = min(lap_end, interval_end)
    if overlap_end <= overlap_start:
        return 0
    lap_span = (lap_end - lap_start).total_seconds()
    interval_span = (interval_end - interval_start).total_seconds()
    if lap_span <= 0 or interval_span <= 0:
        return 0
    overlap_seconds = (overlap_end - overlap_start).total_seconds()
    overlap_ratio = int(round((overlap_seconds / min(lap_span, interval_span)) * 100.0))
    return max(0, min(100, overlap_ratio))


def _is_match(lap: Lap, interval: ExecutedInterval) -> bool:
    lap_distance = lap.raw_fields.get("total_distance")
    lap_elapsed = lap.raw_fields.get("total_timer_time") or lap.raw_fields.get("total_elapsed_time")
    interval_distance = interval.distance
    interval_duration = interval.duration
    if lap_distance is None or interval_distance is None or lap_elapsed is None or interval_duration is None:
        return False
    lap_pace = round(float(lap_elapsed) / (float(lap_distance) / 1000.0), 2)
    interval_pace = interval.avg_pace
    if interval_pace is None:
        return False
    return abs(lap_pace - interval_pace) <= 2.0


def _is_warmup_or_cooldown_lap(lap: Lap) -> bool:
    lap_trigger = lap.raw_fields.get("lap_trigger")
    event_type = lap.raw_fields.get("event_type")
    if lap_trigger == "distance" and event_type == "stop":
        return False
    if lap_trigger == "time" and event_type == "stop":
        return False
    return True


def main() -> None:
    fit_path = Path("data/test/23844981214_ACTIVITY.fit")
    activity = FitParser().parse(fit_path)
    intervals = IntervalEngine().execute(activity)
    print(build_lap_interval_debug_report(activity, intervals))


if __name__ == "__main__":
    raise SystemExit(main())
