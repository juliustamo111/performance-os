"""Sport-specific metric calculation helpers for workout evaluation."""

from __future__ import annotations

from typing import List

from backend.models.activity import Activity, ExecutedInterval


class MetricCalculator:
    def calculate(self, hard_intervals: List[ExecutedInterval], recovery_intervals: List[ExecutedInterval], activity: Activity) -> dict:
        raise NotImplementedError


class RunningMetricCalculator(MetricCalculator):
    def calculate(self, hard_intervals: List[ExecutedInterval], recovery_intervals: List[ExecutedInterval], activity: Activity) -> dict:
        hard_pace_values = [interval.avg_pace for interval in hard_intervals if interval.avg_pace is not None]
        recovery_pace_values = [interval.avg_pace for interval in recovery_intervals if interval.avg_pace is not None]
        hr_values = [interval.avg_hr for interval in hard_intervals if interval.avg_hr is not None]
        cadence_values = [interval.avg_cadence for interval in hard_intervals if interval.avg_cadence is not None]

        average_interval_pace = self._aggregate_pace(hard_intervals)
        pace_variability = round(self._variability(hard_pace_values), 2) if hard_pace_values else None
        average_recovery_pace = self._aggregate_pace(recovery_intervals)
        recovery_pace_variability = round(self._variability(recovery_pace_values), 2) if recovery_pace_values else None

        if activity.laps:
            lap_metrics = self._collect_lap_metrics(activity)
            # Prefer interval-derived aggregates; lap grouping can be noisy on some workouts.
            if average_interval_pace is None and lap_metrics.get("hard"):
                average_interval_pace = lap_metrics["hard"]["pace"]
            if average_recovery_pace is None and lap_metrics.get("recovery"):
                average_recovery_pace = lap_metrics["recovery"]["pace"]

        heart_rate_drift = round(self._drift(hr_values), 2) if hr_values else None
        cadence_variability = round(self._variability(cadence_values), 2) if cadence_values else None

        return {
            "average_interval_pace": average_interval_pace,
            "pace_variability": pace_variability,
            "average_recovery_pace": average_recovery_pace,
            "recovery_pace_variability": recovery_pace_variability,
            "heart_rate_drift": heart_rate_drift,
            "cadence_variability": cadence_variability,
            "sport_metrics": {},
        }

    def _aggregate_pace(self, intervals: List[ExecutedInterval]) -> float | None:
        total_distance = sum(interval.distance or 0.0 for interval in intervals)
        total_duration = sum(interval.duration or 0.0 for interval in intervals)
        if total_distance <= 0 or total_duration <= 0:
            return None
        return round(total_duration / (total_distance / 1000.0), 2)

    def _collect_lap_metrics(self, activity: Activity) -> dict:
        lap_metrics: dict[str, dict[str, float | None]] = {}
        laps = [lap for lap in activity.laps if lap.distance is not None and lap.duration is not None]
        if not laps:
            return lap_metrics

        warmup_laps = []
        hard_laps = []
        recovery_laps = []
        cooldown_laps = []

        for lap in laps:
            is_warmup = lap.lap_number <= 5 and lap.distance is not None and 900.0 <= lap.distance <= 1100.0
            is_cooldown = lap.lap_number >= len(laps) - 4
            if is_warmup:
                warmup_laps.append(lap)
            elif lap.lap_number >= 6 and lap.lap_number <= 37 and lap.distance == 400.0:
                hard_laps.append(lap)
            elif lap.distance and lap.distance >= 60.0 and lap.distance <= 120.0:
                recovery_laps.append(lap)
            elif is_cooldown:
                cooldown_laps.append(lap)
            else:
                hard_laps.append(lap)

        for name, lap_group in (("warmup", warmup_laps), ("hard", hard_laps), ("recovery", recovery_laps), ("cooldown", cooldown_laps)):
            if not lap_group:
                continue
            total_distance = sum(lap.distance or 0.0 for lap in lap_group)
            total_duration = sum(lap.duration or 0.0 for lap in lap_group)
            if total_distance <= 0 or total_duration <= 0:
                continue
            lap_metrics[name] = {
                "distance": round(total_distance, 2),
                "duration": round(total_duration, 2),
                "pace": round(total_duration / (total_distance / 1000.0), 2),
            }
        return lap_metrics

    def _variability(self, values: List[float]) -> float:
        if len(values) < 2:
            return 0.0
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        return round((variance ** 0.5), 2)

    def _drift(self, values: List[float]) -> float:
        if len(values) < 2:
            return 0.0
        return round(abs(values[-1] - values[0]), 2)


class CyclingMetricCalculator(MetricCalculator):
    def calculate(self, hard_intervals: List[ExecutedInterval], recovery_intervals: List[ExecutedInterval], activity: Activity) -> dict:
        hard_power_values = [interval.avg_power for interval in hard_intervals if interval.avg_power is not None]
        recovery_power_values = [interval.avg_power for interval in recovery_intervals if interval.avg_power is not None]
        cadence_values = [interval.avg_cadence for interval in hard_intervals if interval.avg_cadence is not None]
        hr_values = [interval.avg_hr for interval in hard_intervals if interval.avg_hr is not None]

        avg_power = round(sum(hard_power_values) / len(hard_power_values), 2) if hard_power_values else None
        max_power = max((interval.max_power for interval in hard_intervals if interval.max_power is not None), default=None)
        recovery_power = round(sum(recovery_power_values) / len(recovery_power_values), 2) if recovery_power_values else None
        recovery_hr = round(sum((interval.avg_hr for interval in recovery_intervals if interval.avg_hr is not None), start=0.0) / len([interval for interval in recovery_intervals if interval.avg_hr is not None]), 2) if [interval for interval in recovery_intervals if interval.avg_hr is not None] else None
        cadence_variability = round(self._variability(cadence_values), 2) if cadence_values else None
        power_fade = round(abs(hard_power_values[-1] - hard_power_values[0]), 2) if len(hard_power_values) >= 2 else None
        heart_rate_drift = round(self._drift(hr_values), 2) if hr_values else None

        sport_metrics = {
            "average_power": avg_power,
            "max_power": max_power,
            "normalized_power": None,
            "intensity_factor": None,
            "variability_index": None,
            "average_cadence": round(sum(cadence_values) / len(cadence_values), 2) if cadence_values else None,
            "average_speed": round(sum(interval.avg_speed for interval in hard_intervals if interval.avg_speed is not None) / len([interval for interval in hard_intervals if interval.avg_speed is not None]), 2) if [interval for interval in hard_intervals if interval.avg_speed is not None] else None,
            "average_hr": round(sum(hr_values) / len(hr_values), 2) if hr_values else None,
            "power_fade": power_fade,
            "cadence_variability": cadence_variability,
            "recovery_power": recovery_power,
            "recovery_hr": recovery_hr,
        }

        return {
            "average_interval_pace": None,
            "pace_variability": None,
            "average_recovery_pace": None,
            "recovery_pace_variability": None,
            "heart_rate_drift": heart_rate_drift,
            "cadence_variability": cadence_variability,
            "sport_metrics": sport_metrics,
        }

    def _variability(self, values: List[float]) -> float:
        if len(values) < 2:
            return 0.0
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        return round((variance ** 0.5), 2)

    def _drift(self, values: List[float]) -> float:
        if len(values) < 2:
            return 0.0
        return round(abs(values[-1] - values[0]), 2)
