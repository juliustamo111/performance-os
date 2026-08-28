"""Deterministic recommendation generation for coaching."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from backend.analysis.workout_evaluator import WorkoutEvaluation


class RecommendationEngine:
    """Create a single deterministic recommendation from the workout evaluation."""

    def generate(self, evaluation: "WorkoutEvaluation", athlete_context: dict[str, Any] | None = None) -> str:
        _ = athlete_context
        if evaluation.completion_percentage < 100.0 and evaluation.heart_rate_drift is not None and evaluation.heart_rate_drift > 5:
            return "You completed the workout but the session became too demanding to finish at full quality. Next time, start a little more conservatively so you can hold the later reps with better control."
        if evaluation.pace_variability is not None and evaluation.pace_variability > 6 and evaluation.heart_rate_drift is not None and evaluation.heart_rate_drift > 3:
            return "You held the session together well, but your pace drifted as fatigue rose. Starting the first 2–3 reps a touch easier would help you protect your rhythm through the final quarter."
        if evaluation.recovery_pace_variability is not None and evaluation.recovery_pace_variability > 6 and evaluation.heart_rate_drift is not None and evaluation.heart_rate_drift > 4:
            return "Your recoveries were not quite as controlled as the work intervals, and your heart rate stayed elevated between efforts. A slightly longer recovery next time should help you arrive at the next rep with more composure."
        if evaluation.cadence_variability is not None and evaluation.cadence_variability > 4 and evaluation.pace_variability is not None and evaluation.pace_variability > 4:
            return "Your cadence and pace both became less consistent late in the workout, which usually points to form breaking down before fitness does. Keep the first half relaxed and focus on rhythm through the final reps."
        return "You kept the session controlled and productive. Keep the same pacing structure and protect your recovery so the quality stays high through the last efforts."
