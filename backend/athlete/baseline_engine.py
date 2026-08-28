"""Calculate and maintain athlete baselines."""
from __future__ import annotations
from typing import List, Optional
from datetime import datetime
from backend.athlete.athlete_models import AthleteBaseline, WorkoutMetadata


class BaselineEngine:
    """Maintain rolling baselines for different workout types."""

    def calculate_baseline(self, workouts: List[WorkoutMetadata], sport: str, workout_type: str) -> Optional[AthleteBaseline]:
        """Calculate baseline from a list of workouts of the same type."""
        if not workouts:
            return None

        matching = [w for w in workouts if w.sport == sport and w.workout_type == workout_type]
        if not matching:
            return None

        baseline = AthleteBaseline(
            athlete_id=matching[0].athlete_id,
            workout_type=workout_type,
            sport=sport,
            sample_count=len(matching),
            last_updated=datetime.now(),
        )

        # Pacing
        hard_paces = [w.avg_hard_pace for w in matching if w.avg_hard_pace is not None]
        if hard_paces:
            baseline.avg_interval_pace = sum(hard_paces) / len(hard_paces)
            # CV = std / mean
            if baseline.avg_interval_pace > 0:
                mean = baseline.avg_interval_pace
                var = sum((p - mean) ** 2 for p in hard_paces) / len(hard_paces)
                std = var ** 0.5
                baseline.pace_consistency_cv = (std / mean * 100) if mean > 0 else 0

        pace_fades = [w.pace_fade_total for w in matching if w.pace_fade_total is not None]
        if pace_fades:
            baseline.pace_fade_total = sum(pace_fades) / len(pace_fades)

        # Heart rate
        hard_hrs = [w.avg_hard_hr for w in matching if w.avg_hard_hr is not None]
        if hard_hrs:
            baseline.avg_interval_hr = sum(hard_hrs) / len(hard_hrs)

        recovery_hrs = [w.recovery_hr_increase for w in matching if w.recovery_hr_increase is not None]
        if recovery_hrs:
            baseline.recovery_hr_increase = sum(recovery_hrs) / len(recovery_hrs)

        # Cadence
        cads = [w.avg_cadence for w in matching if w.avg_cadence is not None]
        if cads:
            baseline.avg_cadence = sum(cads) / len(cads)

        # Completion
        completions = [w.completion_rate for w in matching if w.completion_rate is not None]
        if completions:
            baseline.completion_rate = sum(completions) / len(completions)

        return baseline

    def update_baseline(self, baseline: AthleteBaseline, new_workout: WorkoutMetadata, alpha: float = 0.15) -> AthleteBaseline:
        """
        Update baseline with exponential moving average.
        
        alpha controls how much weight the new workout gets.
        Typical: alpha=0.15 means new workout is 15% of the new baseline value.
        """
        if new_workout.avg_hard_pace is not None and baseline.avg_interval_pace is not None:
            baseline.avg_interval_pace = alpha * new_workout.avg_hard_pace + (1 - alpha) * baseline.avg_interval_pace

        if new_workout.pace_fade_total is not None and baseline.pace_fade_total is not None:
            baseline.pace_fade_total = alpha * new_workout.pace_fade_total + (1 - alpha) * baseline.pace_fade_total

        if new_workout.avg_hard_hr is not None and baseline.avg_interval_hr is not None:
            baseline.avg_interval_hr = alpha * new_workout.avg_hard_hr + (1 - alpha) * baseline.avg_interval_hr

        if new_workout.recovery_hr_increase is not None and baseline.recovery_hr_increase is not None:
            baseline.recovery_hr_increase = alpha * new_workout.recovery_hr_increase + (1 - alpha) * baseline.recovery_hr_increase

        if new_workout.avg_cadence is not None and baseline.avg_cadence is not None:
            baseline.avg_cadence = alpha * new_workout.avg_cadence + (1 - alpha) * baseline.avg_cadence

        if new_workout.completion_rate is not None and baseline.completion_rate is not None:
            baseline.completion_rate = alpha * new_workout.completion_rate + (1 - alpha) * baseline.completion_rate

        baseline.sample_count += 1
        baseline.last_updated = datetime.now()
        return baseline

    def compare_to_baseline(self, metric_value: float, baseline_value: Optional[float], metric_name: str = "") -> dict:
        """Compare a metric to its baseline. Returns deviation info."""
        if baseline_value is None or baseline_value == 0:
            return {"deviation": None, "std_devs": None, "is_different": False}

        deviation = metric_value - baseline_value
        return {
            "deviation": deviation,
            "pct_change": (deviation / baseline_value * 100) if baseline_value != 0 else 0,
            "is_faster": deviation < 0 if "pace" in metric_name.lower() else None,
        }
