"""Track trends in athlete metrics over time."""
from __future__ import annotations
from typing import List, Optional
from datetime import datetime, timedelta
from backend.athlete.athlete_models import AthleterTrend, WorkoutMetadata


class TrendEngine:
    """Detect and track trends in athlete performance."""

    def detect_trend(
        self,
        workouts: List[WorkoutMetadata],
        metric: str,  # pace_consistency, recovery_hr, etc.
        sport: str,
        workout_type: str,
        min_samples: int = 5,
        time_window_days: int = 30,
    ) -> Optional[AthleterTrend]:
        """Detect a trend in a specific metric over a time window."""
        if not workouts:
            return None

        # Filter to relevant workouts
        now = datetime.now()
        cutoff = now - timedelta(days=time_window_days)
        
        matching = [
            w for w in workouts
            if w.sport == sport
            and w.workout_type == workout_type
            and w.date >= cutoff
        ]

        if len(matching) < min_samples:
            return None

        # Extract metric values in chronological order
        values = []
        if metric == "pace_consistency":
            values = [(w.date, -w.pace_fade_total if w.pace_fade_total else None) for w in matching]
        elif metric == "recovery_hr":
            values = [(w.date, w.recovery_hr_increase) for w in matching]
        elif metric == "pace_fade":
            values = [(w.date, w.pace_fade_total) for w in matching]
        elif metric == "avg_pace":
            values = [(w.date, w.avg_hard_pace) for w in matching]
        elif metric == "completion_rate":
            values = [(w.date, w.completion_rate) for w in matching]
        else:
            return None

        # Remove None values and sort by date
        values = [(d, v) for d, v in values if v is not None]
        values.sort(key=lambda x: x[0])

        if len(values) < min_samples:
            return None

        # Calculate slope (simple linear regression)
        nums = [v for _, v in values]
        xs = list(range(len(nums)))
        
        mean_x = sum(xs) / len(xs)
        mean_y = sum(nums) / len(nums)
        
        numerator = sum((xs[i] - mean_x) * (nums[i] - mean_y) for i in range(len(nums)))
        denominator = sum((xs[i] - mean_x) ** 2 for i in range(len(xs)))
        
        slope = numerator / denominator if denominator != 0 else 0

        # Determine direction
        direction = "stable"
        if abs(slope) < 0.1:
            direction = "stable"
        elif slope > 0:
            direction = "improving" if metric in ["pace_consistency", "completion_rate"] else "declining"
        else:
            direction = "declining" if metric in ["pace_consistency", "completion_rate"] else "improving"

        # Confidence based on consistency (std dev of residuals)
        predictions = [mean_y + slope * (x - mean_x) for x in xs]
        residuals = [nums[i] - predictions[i] for i in range(len(nums))]
        variance = sum(r ** 2 for r in residuals) / len(residuals) if residuals else 0
        
        # Lower variance = higher confidence in trend
        confidence = max(0, 1 - (variance / (mean_y ** 2))) if mean_y != 0 else 0.5
        confidence = min(1.0, confidence)

        return AthleterTrend(
            athlete_id=matching[0].athlete_id,
            workout_type=workout_type,
            sport=sport,
            metric=metric,
            direction=direction,
            magnitude=slope,
            confidence=confidence,
            sample_count=len(values),
            time_period_days=time_window_days,
            last_updated=datetime.now(),
        )

    def detect_tendency(self, workouts: List[WorkoutMetadata], sport: str, workout_type: str, min_samples: int = 8) -> List[str]:
        """Detect behavioral tendencies. Only after sufficient evidence."""
        if len(workouts) < min_samples:
            return []

        matching = [w for w in workouts if w.sport == sport and w.workout_type == workout_type]
        if len(matching) < min_samples:
            return []

        tendencies = []

        # Check for conservative starter vs aggressive starter
        first_rep_paces = []
        avg_paces = []
        for w in matching:
            if w.avg_hard_pace is not None:
                # Would need to store per-rep data; for now use pace_fade as proxy
                # Positive fade = slower later = started conservatively
                if w.pace_fade_total is not None:
                    if w.pace_fade_total > 10:
                        first_rep_paces.append("conservative")
                    elif w.pace_fade_total < -10:
                        first_rep_paces.append("aggressive")

        if len(first_rep_paces) >= min_samples * 0.6:
            if first_rep_paces.count("conservative") > len(first_rep_paces) * 0.7:
                tendencies.append("usually_starts_conservatively")
            elif first_rep_paces.count("aggressive") > len(first_rep_paces) * 0.7:
                tendencies.append("usually_starts_aggressively")

        # Check for fading pattern
        pace_fades = [w.pace_fade_total for w in matching if w.pace_fade_total is not None]
        if pace_fades and sum(1 for f in pace_fades if f > 15) > len(pace_fades) * 0.7:
            tendencies.append("often_fades_late")

        # Check for strong finisher
        completion_rates = [w.completion_rate for w in matching if w.completion_rate is not None]
        if completion_rates and sum(1 for c in completion_rates if c >= 0.95) > len(completion_rates) * 0.8:
            tendencies.append("strong_finisher")

        return tendencies
