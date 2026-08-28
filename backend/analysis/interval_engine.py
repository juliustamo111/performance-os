"""Convert parsed activities into executed intervals using workout steps and samples."""

from __future__ import annotations

import sys
from itertools import groupby
from pathlib import Path
from typing import Any, List, Optional

from backend.models.activity import Activity, DetectedInterval, ExecutedInterval, Sample, Sport
from backend.parser.fit_parser import FitParser


class IntervalEngine:
    """Create executed intervals from an activity and its workout definition."""

    def execute(self, activity: Activity) -> List[ExecutedInterval]:
        """Create executed intervals from structured workout steps and samples."""
        if not activity.workout_steps:
            return self._detect_intervals(activity)

        if activity.laps:
            lap_based = self._build_from_laps(activity)
            if lap_based:
                return lap_based

        planned: List[dict[str, Any]] = []
        valid_steps = [step for step in activity.workout_steps if isinstance(step, dict) and any(step.values())]
        pending_block: List[dict[str, Any]] = []

        for step in valid_steps:
            if not isinstance(step, dict):
                continue

            if self._is_repeat_step(step):
                repeat_count = self._parse_repeat_count(step)
                if repeat_count is not None and pending_block:
                    for rep_number in range(1, repeat_count + 1):
                        for block_step in pending_block:
                            planned.append(
                                {
                                    "type": self._step_label(block_step),
                                    "rep_number": rep_number,
                                    "step": block_step,
                                    "weight": self._step_weight(block_step),
                                }
                            )
                    pending_block = []
                continue

            if self._is_active_step(step) or self._is_recovery_step(step):
                pending_block.append(step)
                continue

            if pending_block:
                for block_step in pending_block:
                    planned.append(
                        {
                            "type": self._step_label(block_step),
                            "rep_number": 1,
                            "step": block_step,
                            "weight": self._step_weight(block_step),
                        }
                    )
                pending_block = []

            if self._is_warmup_step(step):
                planned.append({"type": "Warmup", "rep_number": 0, "step": step, "weight": self._step_weight(step)})
            elif self._is_cooldown_step(step):
                planned.append({"type": "Cooldown", "rep_number": 0, "step": step, "weight": self._step_weight(step)})

        if pending_block:
            for block_step in pending_block:
                planned.append(
                    {
                        "type": self._step_label(block_step),
                        "rep_number": 1,
                        "step": block_step,
                        "weight": self._step_weight(block_step),
                    }
                )

        if not planned:
            return []

        intervals: List[ExecutedInterval] = []
        sample_count = len(activity.samples)
        if sample_count == 0:
            return intervals

        cursor = 0
        for item in planned:
            step = item["step"]
            end_idx = self._find_step_end_index(activity.samples, cursor, step)
            if end_idx is None:
                end_idx = min(sample_count, cursor + 1)
            end_idx = max(cursor, min(sample_count, end_idx))
            samples = activity.samples[cursor:end_idx]
            cursor = end_idx

            duration = self._duration_from_samples(samples)
            distance = self._distance_from_samples(samples)
            if distance is None:
                distance = self._distance_from_step(step)
            avg_hr = self._average(samples, "heart_rate")
            max_hr = self._max(samples, "heart_rate")
            avg_speed = self._average(samples, "speed")
            if avg_speed is None:
                avg_speed = self._derive_speed(distance=distance, duration=duration, avg_speed=avg_speed)
            max_speed = self._max(samples, "speed")
            avg_pace = self._average_pace(samples)
            if avg_pace is None:
                avg_pace = self._derive_pace(distance=distance, duration=duration, avg_speed=avg_speed)
            avg_power = self._average(samples, "power")
            max_power = self._max(samples, "power")
            avg_cadence = self._average(samples, "cadence")

            interval = ExecutedInterval(
                id=f"{activity.id}-{item['type'].lower()}-{item['rep_number'] or 0}",
                rep_number=item["rep_number"],
                type=item["type"],
                start_time=self._first_timestamp(samples),
                end_time=self._last_timestamp(samples),
                start_sample_index=cursor - len(samples),
                end_sample_index=cursor,
                duration=duration,
                distance=distance,
                avg_hr=avg_hr,
                max_hr=max_hr,
                avg_speed=avg_speed,
                max_speed=max_speed,
                avg_pace=avg_pace,
                avg_power=avg_power,
                max_power=max_power,
                avg_cadence=avg_cadence,
                samples=samples,
            )
            intervals.append(interval)

        return intervals

    def _build_from_laps(self, activity: Activity) -> List[ExecutedInterval]:
        """Build executed intervals directly from FIT lap records using wkt_step_index."""
        step_map: dict[int, dict] = {}
        for step in activity.workout_steps:
            if isinstance(step, dict) and step.get("message_index") is not None:
                step_map[int(step["message_index"])] = step

        if not step_map:
            return []

        laps_with_step = []
        for lap in activity.laps:
            wkt_idx = (lap.raw_fields or {}).get("wkt_step_index")
            if wkt_idx is not None:
                laps_with_step.append((int(wkt_idx), lap))

        if not laps_with_step:
            return []

        intervals: List[ExecutedInterval] = []
        interval_rep = 0

        for step_idx, group in groupby(laps_with_step, key=lambda x: x[0]):
            group_laps = [item[1] for item in group]
            step = step_map.get(step_idx, {})

            if self._is_warmup_step(step):
                intervals.append(self._interval_from_laps(activity, group_laps, "Warmup", 0))
            elif self._is_cooldown_step(step):
                intervals.append(self._interval_from_laps(activity, group_laps, "Cooldown", 0))
            elif self._is_active_step(step):
                interval_rep += 1
                intervals.append(self._interval_from_laps(activity, group_laps, "Interval", interval_rep))
            elif self._is_recovery_step(step):
                intervals.append(self._interval_from_laps(activity, group_laps, "Recovery", interval_rep))

        return intervals

    def _interval_from_laps(self, activity: Activity, laps: list, interval_type: str, rep_number: int) -> ExecutedInterval:
        """Build a single ExecutedInterval from one or more FIT lap records."""
        total_duration = sum(lap.duration or 0.0 for lap in laps)
        total_distance = sum(lap.distance or 0.0 for lap in laps)
        rf_list = [lap.raw_fields for lap in laps if lap.raw_fields]

        avg_hr_values = [rf["avg_heart_rate"] for rf in rf_list if rf.get("avg_heart_rate") is not None]
        max_hr_values = [rf["max_heart_rate"] for rf in rf_list if rf.get("max_heart_rate") is not None]
        avg_cad_values = [rf["avg_cadence"] for rf in rf_list if rf.get("avg_cadence") is not None]

        avg_hr = round(sum(avg_hr_values) / len(avg_hr_values), 1) if avg_hr_values else None
        max_hr = round(max(max_hr_values), 1) if max_hr_values else None
        avg_cadence = round(sum(avg_cad_values) / len(avg_cad_values), 1) if avg_cad_values else None
        avg_pace = round(total_duration / (total_distance / 1000.0), 2) if total_distance > 0 and total_duration > 0 else None
        avg_speed = round(total_distance / total_duration, 3) if total_distance > 0 and total_duration > 0 else None
        elevation_gain_values = [rf["total_ascent"] for rf in rf_list if rf.get("total_ascent") is not None]
        elevation_gain = round(sum(elevation_gain_values), 1) if elevation_gain_values else None
        end_time = (laps[-1].raw_fields or {}).get("timestamp") if laps else None

        return ExecutedInterval(
            id=f"{activity.id}-{interval_type.lower()}-{rep_number}",
            rep_number=rep_number,
            type=interval_type,
            start_time=laps[0].start_time,
            end_time=end_time,
            start_sample_index=None,
            end_sample_index=None,
            duration=round(total_duration, 2),
            distance=round(total_distance, 2),
            avg_hr=avg_hr,
            max_hr=max_hr,
            avg_speed=avg_speed,
            max_speed=None,
            avg_pace=avg_pace,
            avg_power=None,
            max_power=None,
            avg_cadence=avg_cadence,
            elevation_gain=elevation_gain,
            samples=[],
        )

    def _detect_intervals(self, activity: Activity) -> List[ExecutedInterval]:
        if not activity.samples:
            return []

        samples = activity.samples
        if activity.sport == Sport.RIDE:
            hard_scores, recovery_scores = self._cycling_scores(samples)
            min_duration = 5.0
            hard_segments = self._segment_by_threshold(self._rolling_average(hard_scores, window=5), threshold=4.0, min_duration=min_duration)
            recovery_segments = self._segment_by_threshold(self._rolling_average(recovery_scores, window=5), threshold=2.0, min_duration=min_duration)
        else:
            hard_scores, recovery_scores = self._running_scores(samples)
            min_duration = 5.0
            hard_segments = self._segment_by_threshold(self._rolling_average(hard_scores, window=5), threshold=4.0, min_duration=min_duration)
            recovery_segments = self._segment_by_threshold(self._rolling_average(recovery_scores, window=5), threshold=2.0, min_duration=min_duration)

        intervals: List[ExecutedInterval] = []
        for index, (start_idx, end_idx) in enumerate(hard_segments, start=1):
            segment_samples = samples[start_idx:end_idx]
            if not segment_samples or len(segment_samples) < 2:
                continue
            duration = self._duration_from_samples(segment_samples)
            if duration is not None and duration < min_duration:
                continue
            classification = self._classify_interval(segment_samples, activity.sport, hard=True)
            intervals.append(self._build_detected_interval(activity, segment_samples, start_idx, end_idx, index, "Interval", classification))

        for index, (start_idx, end_idx) in enumerate(recovery_segments, start=1):
            segment_samples = samples[start_idx:end_idx]
            if not segment_samples or len(segment_samples) < 2:
                continue
            duration = self._duration_from_samples(segment_samples)
            if duration is not None and duration < min_duration:
                continue
            intervals.append(self._build_detected_interval(activity, segment_samples, start_idx, end_idx, len(intervals) + 1, "Recovery", "Recovery"))

        return intervals

    def _segment_by_threshold(self, effort_scores: List[float], threshold: float, min_duration: float) -> List[tuple[int, int]]:
        segments: List[tuple[int, int]] = []
        if not effort_scores:
            return segments

        start_idx: Optional[int] = None
        for index, score in enumerate(effort_scores):
            if score >= threshold:
                if start_idx is None:
                    start_idx = index
                continue
            if start_idx is not None:
                end_idx = index
                if end_idx - start_idx >= max(1, int(min_duration / 10.0)):
                    segments.append((start_idx, end_idx))
                start_idx = None

        if start_idx is not None:
            end_idx = len(effort_scores)
            if end_idx - start_idx >= max(1, int(min_duration / 10.0)):
                segments.append((start_idx, end_idx))
        return segments

    def _rolling_average(self, values: List[float], window: int) -> List[float]:
        if not values:
            return []
        if window <= 1:
            return values
        averaged: List[float] = []
        for index in range(len(values)):
            start = max(0, index - window // 2)
            end = min(len(values), index + window // 2 + 1)
            window_values = values[start:end]
            averaged.append(round(sum(window_values) / len(window_values), 2))
        return averaged

    def _running_scores(self, samples: List[Sample]) -> tuple[List[float], List[float]]:
        hard_scores = [0.0] * len(samples)
        recovery_scores = [0.0] * len(samples)
        for index in range(1, len(samples)):
            previous_window = samples[max(0, index - 5):index]
            current = samples[index]
            previous_speed_values = [sample.speed for sample in previous_window if sample.speed is not None]
            previous_hr_values = [sample.heart_rate for sample in previous_window if sample.heart_rate is not None]
            baseline_speed = sum(previous_speed_values) / len(previous_speed_values) if previous_speed_values else None
            baseline_hr = sum(previous_hr_values) / len(previous_hr_values) if previous_hr_values else None
            if current.speed is None or baseline_speed is None:
                hard_scores[index] = hard_scores[index - 1] * 0.7 if index > 0 else 0.0
            else:
                speed_delta = current.speed - baseline_speed
                hr_delta = (current.heart_rate or 0.0) - (baseline_hr or 0.0)
                hard_scores[index] = max(0.0, speed_delta * 10.0 + max(0.0, hr_delta) * 0.3)
                hard_scores[index] = max(hard_scores[index], hard_scores[index - 1] * 0.7 if index > 0 else 0.0)

            if current.speed is None or baseline_speed is None:
                recovery_scores[index] = 0.0
            else:
                recovery_scores[index] = max(0.0, (baseline_speed - current.speed) * 10.0)
        return hard_scores, recovery_scores

    def _cycling_scores(self, samples: List[Sample]) -> tuple[List[float], List[float]]:
        hard_scores = [0.0] * len(samples)
        recovery_scores = [0.0] * len(samples)
        for index in range(1, len(samples)):
            previous_window = samples[max(0, index - 5):index]
            current = samples[index]
            previous_power_values = [sample.power for sample in previous_window if sample.power is not None]
            previous_hr_values = [sample.heart_rate for sample in previous_window if sample.heart_rate is not None]
            baseline_power = sum(previous_power_values) / len(previous_power_values) if previous_power_values else None
            baseline_hr = sum(previous_hr_values) / len(previous_hr_values) if previous_hr_values else None
            if current.power is None or baseline_power is None:
                hard_scores[index] = hard_scores[index - 1] * 0.7 if index > 0 else 0.0
            else:
                power_delta = current.power - baseline_power
                hr_delta = (current.heart_rate or 0.0) - (baseline_hr or 0.0)
                hard_scores[index] = max(0.0, power_delta * 0.2 + max(0.0, hr_delta) * 0.08)
                hard_scores[index] = max(hard_scores[index], hard_scores[index - 1] * 0.7 if index > 0 else 0.0)

            if current.power is None or baseline_power is None:
                recovery_scores[index] = 0.0
            else:
                recovery_scores[index] = max(0.0, (baseline_power - current.power) * 0.2)
        return hard_scores, recovery_scores

    def _sample_metric_value(self, sample: Sample, metric_name: str) -> Optional[float]:
        if metric_name == "pace":
            if sample.pace is not None:
                return float(sample.pace)
            if sample.speed is not None and sample.speed > 0:
                return round(1000.0 / sample.speed, 2)
            return None
        if metric_name == "power":
            if sample.power is not None:
                return float(sample.power)
            return None
        return getattr(sample, metric_name, None)

    def _running_effort_score(self, sample: Sample, baseline_pace: Optional[float]) -> float:
        pace = self._sample_metric_value(sample, "pace")
        if pace is None:
            return 0.0
        if baseline_pace is None:
            baseline_pace = pace
        hr = sample.heart_rate or 0.0
        baseline_hr = 120.0
        pace_delta = max(0.0, baseline_pace - pace)
        hr_delta = max(0.0, hr - baseline_hr)
        return round(pace_delta + (hr_delta * 0.12), 2)

    def _cycling_effort_score(self, sample: Sample, baseline_power: Optional[float]) -> float:
        power = self._sample_metric_value(sample, "power")
        if power is None:
            return 0.0
        if baseline_power is None:
            baseline_power = power
        hr = sample.heart_rate or 0.0
        baseline_hr = 110.0
        power_delta = max(0.0, power - baseline_power)
        hr_delta = max(0.0, hr - baseline_hr)
        return round(power_delta * 0.05 + hr_delta * 0.08, 2)

    def _classify_interval(self, samples: List[Sample], sport: Sport, hard: bool) -> str:
        duration = self._duration_from_samples(samples) or 0.0
        if not hard:
            return "Recovery"
        if sport == Sport.RIDE:
            power = self._average(samples, "power") or 0.0
            if duration < 30.0 and power >= 250.0:
                return "Sprint"
            if duration < 90.0 and power >= 220.0:
                return "VO2"
            if duration < 240.0 and power >= 190.0:
                return "Threshold"
            if power >= 160.0:
                return "Tempo"
            return "Sweet Spot"

        pace = self._average_pace(samples)
        if pace is None:
            pace = 0.0
        if duration < 30.0 and pace <= 280.0:
            return "Sprint"
        if duration < 90.0 and pace <= 320.0:
            return "VO2"
        if duration < 240.0 and pace <= 360.0:
            return "Threshold"
        if pace <= 400.0:
            return "Tempo"
        return "Endurance"

    def _build_detected_interval(self, activity: Activity, samples: List[Sample], start_index: int, end_index: int, rep_number: int, interval_type: str, classification: str) -> DetectedInterval:
        start_sample = samples[0]
        end_sample = samples[-1]
        return DetectedInterval(
            id=f"{activity.id}-detected-{rep_number}",
            rep_number=rep_number,
            type=interval_type,
            start_time=start_sample.timestamp,
            end_time=end_sample.timestamp,
            start_sample_index=start_index,
            end_sample_index=end_index,
            duration=self._duration_from_samples(samples),
            distance=self._distance_from_samples(samples),
            avg_hr=self._average(samples, "heart_rate"),
            max_hr=self._max(samples, "heart_rate"),
            avg_speed=self._average(samples, "speed"),
            max_speed=self._max(samples, "speed"),
            avg_pace=self._average_pace(samples),
            avg_power=self._average(samples, "power"),
            max_power=self._max(samples, "power"),
            avg_cadence=self._average(samples, "cadence"),
            samples=samples,
            classification=classification,
        )

    def _median(self, values: List[Optional[float]]) -> Optional[float]:
        cleaned = [value for value in values if value is not None]
        if not cleaned:
            return None
        ordered = sorted(cleaned)
        mid = len(ordered) // 2
        if len(ordered) % 2 == 0:
            return round((ordered[mid - 1] + ordered[mid]) / 2.0, 2)
        return round(ordered[mid], 2)

    def _parse_repeat_count(self, step: dict) -> Optional[int]:
        if step.get("duration_type") == "repeat_until_steps_cmplt":
            value = step.get("target_value") if step.get("target_value") is not None else step.get("duration_value")
            if isinstance(value, (int, float)):
                return int(value)
        return None

    def _find_repeat_step(self, steps: List[dict], start_index: int) -> Optional[int]:
        for index in range(start_index + 1, len(steps)):
            if self._is_repeat_step(steps[index]):
                return index
        return None

    def _is_repeat_step(self, step: dict) -> bool:
        return step.get("duration_type") == "repeat_until_steps_cmplt"

    def _is_repeatable_block(self, steps: List[dict]) -> bool:
        if not steps:
            return False
        return any(self._is_active_step(step) or self._is_recovery_step(step) for step in steps)

    def _is_active_step(self, step: dict) -> bool:
        intensity = self._normalize_intensity(step.get("intensity"))
        return intensity in {"active", "interval", "work", "tempo", "sweetspot", "threshold", "vo2", "vo2max", "sprint", "freeride", "powerinterval", "powerintervals", "power"}

    def _is_recovery_step(self, step: dict) -> bool:
        intensity = self._normalize_intensity(step.get("intensity"))
        return intensity in {"rest", "recovery", "easy", "recover"}

    def _is_warmup_step(self, step: dict) -> bool:
        duration_type = str(step.get("duration_type") or "").lower()
        if duration_type == "open":
            return False
        intensity = str(step.get("intensity") or "").lower()
        return "warm" in intensity

    def _is_cooldown_step(self, step: dict) -> bool:
        duration_type = str(step.get("duration_type") or "").lower()
        if duration_type == "open":
            return False
        intensity = str(step.get("intensity") or "").lower()
        return "cool" in intensity

    def _step_label(self, step: dict) -> str:
        if self._is_recovery_step(step):
            return "Recovery"
        if self._is_active_step(step):
            return "Interval"
        return "Interval"

    def _normalize_intensity(self, value: Any) -> str:
        if value is None:
            return ""
        return str(value).strip().lower().replace(" ", "").replace("_", "")

    def _step_weight(self, step: dict) -> float:
        duration_type = step.get("duration_type")
        duration_value = step.get("duration_value")
        if duration_type == "distance" and duration_value is not None:
            return float(duration_value)
        if duration_type == "time" and duration_value is not None:
            return float(duration_value)
        return 1.0

    def _step_duration_seconds(self, step: dict) -> Optional[int]:
        duration_type = step.get("duration_type")
        duration_value = step.get("duration_value")
        if duration_type == "time" and duration_value is not None:
            return int(float(duration_value))
        return None

    def _find_step_end_index(self, samples: List[Sample], start_idx: int, step: dict) -> Optional[int]:
        duration_type = step.get("duration_type")
        duration_value = step.get("duration_value")
        if duration_type == "time" and duration_value is not None:
            target_seconds = float(duration_value)
            previous_timestamp: Optional[object] = None
            elapsed_seconds = 0.0
            for index in range(start_idx, len(samples)):
                current_timestamp = samples[index].timestamp
                if current_timestamp is None:
                    continue
                if previous_timestamp is None:
                    previous_timestamp = current_timestamp
                    continue
                elapsed_seconds += (current_timestamp - previous_timestamp).total_seconds()
                previous_timestamp = current_timestamp
                if elapsed_seconds >= target_seconds:
                    return index + 1
            return len(samples)

        if duration_type == "distance" and duration_value is not None:
            target_distance = float(duration_value)
            previous_distance: Optional[float] = None
            covered_distance = 0.0
            for index in range(start_idx, len(samples)):
                current_distance = samples[index].distance
                if current_distance is None:
                    continue
                if previous_distance is None:
                    previous_distance = current_distance
                    continue
                delta = current_distance - previous_distance
                if delta < 0:
                    delta = 0.0
                covered_distance += delta
                previous_distance = current_distance
                if covered_distance >= target_distance:
                    return index + 1
            return len(samples)

        return None

    def _distance_from_step(self, step: dict) -> Optional[float]:
        duration_type = step.get("duration_type")
        duration_value = step.get("duration_value")
        if duration_type == "distance" and duration_value is not None:
            return round(float(duration_value), 2)
        return None

    def _distance_from_samples(self, samples: List[Sample]) -> Optional[float]:
        values = [sample.distance for sample in samples if sample.distance is not None]
        if len(values) < 2:
            return None
        return round(values[-1] - values[0], 2)

    def _duration_from_samples(self, samples: List[Sample]) -> Optional[float]:
        if not samples:
            return None
        first = self._first_timestamp(samples)
        last = self._last_timestamp(samples)
        if first and last and last > first:
            return round((last - first).total_seconds(), 2)
        return float(len(samples))

    def _first_timestamp(self, samples: List[Sample]) -> Optional[object]:
        for sample in samples:
            if sample.timestamp is not None:
                return sample.timestamp
        return None

    def _last_timestamp(self, samples: List[Sample]) -> Optional[object]:
        for sample in reversed(samples):
            if sample.timestamp is not None:
                return sample.timestamp
        return None

    def _average(self, samples: List[Sample], field_name: str) -> Optional[float]:
        values = [getattr(sample, field_name, None) for sample in samples if getattr(sample, field_name, None) is not None]
        if not values:
            return None
        return round(sum(values) / len(values), 2)

    def _max(self, samples: List[Sample], field_name: str) -> Optional[float]:
        values = [getattr(sample, field_name, None) for sample in samples if getattr(sample, field_name, None) is not None]
        if not values:
            return None
        return round(max(values), 2)

    def _average_pace(self, samples: List[Sample]) -> Optional[float]:
        speeds = [sample.speed for sample in samples if sample.speed is not None]
        if not speeds:
            return None
        avg_speed = sum(speeds) / len(speeds)
        if avg_speed <= 0:
            return None
        return round(1000.0 / avg_speed, 2)

    def _derive_speed(self, *, distance: Optional[float], duration: Optional[float], avg_speed: Optional[float]) -> Optional[float]:
        if avg_speed is not None and avg_speed > 0:
            return round(avg_speed, 2)
        if distance is None or distance <= 0 or duration is None or duration <= 0:
            return None
        return round(distance / duration, 2)

    def _derive_pace(self, *, distance: Optional[float], duration: Optional[float], avg_speed: Optional[float]) -> Optional[float]:
        if avg_speed is not None and avg_speed > 0:
            return round(1000.0 / avg_speed, 2)
        if distance is None or distance <= 0 or duration is None or duration <= 0:
            return None
        return round(duration / (distance / 1000.0), 2)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python3 -m backend.analysis.interval_engine <fit_file>")
        raise SystemExit(1)

    fit_path = Path(sys.argv[1]).expanduser().resolve()
    if not fit_path.exists():
        print(f"✗ File not found: {fit_path}")
        raise SystemExit(1)

    parser = FitParser()
    try:
        activity = parser.parse(fit_path)
    except Exception as exc:
        print(f"✗ Unable to parse FIT file: {exc}")
        raise SystemExit(1) from exc

    intervals = IntervalEngine().execute(activity)
    print("Workout")
    if intervals:
        for interval in intervals:
            if interval.type == "Warmup":
                print("Warmup")
            elif interval.type == "Cooldown":
                print("Cooldown")
            elif interval.type == "Recovery":
                print(f"Recovery {interval.rep_number}")
            else:
                print(f"Rep {interval.rep_number}")
            if interval.duration is not None:
                print(f"  {int(interval.duration)}s")
            if interval.distance is not None and interval.distance > 0:
                print(f"  {int(interval.distance)}m")
            if interval.avg_hr is not None:
                print(f"  HR {int(interval.avg_hr)} bpm")
            if interval.avg_cadence is not None:
                print(f"  Cadence {int(interval.avg_cadence)} spm")
            if interval.avg_pace is not None:
                print(f"  Pace {interval.avg_pace:.2f}/km")
    else:
        print("No executed intervals generated")


if __name__ == "__main__":
    main()
