"""Deterministic workout scoring for coaching analysis."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class WorkoutScore:
    """A deterministic score and rating for a completed workout."""

    score: int
    rating: str


class WorkoutScoreCalculator:
    """Calculate a reusable score out of 100 from workout evaluation metrics."""

    def calculate(self, completion_percentage: float, pace_variability: Optional[float], recovery_pace_variability: Optional[float], heart_rate_drift: Optional[float], cadence_variability: Optional[float]) -> WorkoutScore:
        completion_component = min(30.0, completion_percentage * 0.3)

        pacing_component = 28.0
        if pace_variability is not None:
            pacing_component = max(0.0, 28.0 - min(28.0, pace_variability * 2.0))

        recovery_component = 16.0
        if recovery_pace_variability is not None:
            recovery_component = max(0.0, 16.0 - min(16.0, recovery_pace_variability * 1.5))

        heart_rate_component = 16.0
        if heart_rate_drift is not None:
            heart_rate_component = max(0.0, 16.0 - min(16.0, heart_rate_drift * 1.5))

        cadence_component = 10.0
        if cadence_variability is not None:
            cadence_component = max(0.0, 10.0 - min(10.0, cadence_variability * 2.0))

        execution_component = 5.0
        if completion_percentage < 100.0:
            execution_component = max(0.0, 5.0 - ((100.0 - completion_percentage) * 0.1))

        score = round(completion_component + pacing_component + recovery_component + heart_rate_component + cadence_component + execution_component)
        score = max(0, min(100, score))
        return WorkoutScore(score=score, rating=self._rating_for_score(score))

    def _rating_for_score(self, score: int) -> str:
        if score >= 90:
            return "Excellent"
        if score >= 80:
            return "Very Good"
        if score >= 70:
            return "Good"
        if score >= 55:
            return "Average"
        return "Needs Improvement"
