"""Rule-based comparison heuristics for workout comparisons."""

from __future__ import annotations

from backend.assessment.assessment_models import AssessmentResult
from backend.models.activity import Activity, Sport
from backend.workout_intent.intent_models import WorkoutIntent


class ComparisonRules:
    """Create deterministic, athlete-relevant workout comparisons."""

    def match(self, current_workout: Activity, previous_workout: Activity, current_intent: WorkoutIntent, previous_intent: WorkoutIntent) -> tuple[bool, float]:
        current_title = getattr(current_workout, "title", None) or getattr(current_workout, "id", None)
        previous_title = getattr(previous_workout, "title", None) or getattr(previous_workout, "id", None)

        if current_title and previous_title and str(current_title).lower() == str(previous_title).lower():
            return True, 0.98

        current_steps = getattr(current_workout, "workout_steps", None) or []
        previous_steps = getattr(previous_workout, "workout_steps", None) or []
        if current_steps and previous_steps and current_title and previous_title and str(current_title).lower() == str(previous_title).lower() and self._step_signature(current_steps) == self._step_signature(previous_steps):
            return True, 0.9

        return False, 0.2

    def compare(self, current_assessment: AssessmentResult, previous_assessment: AssessmentResult, current_workout: Activity, previous_workout: Activity, current_intent: WorkoutIntent, previous_intent: WorkoutIntent) -> dict:
        matched, confidence = self.match(current_workout, previous_workout, current_intent, previous_intent)
        if not matched:
            return {
                "previous_workout_date": None,
                "days_since": None,
                "match_confidence": confidence,
                "metrics": {},
                "improvements": [],
                "regressions": [],
                "similar": ["No matching previous workout was found."],
            }

        metrics = self._build_metrics(current_assessment, previous_assessment, current_workout, previous_workout)
        improvements = self._build_improvements(metrics, current_assessment, previous_assessment)
        regressions = self._build_regressions(metrics, current_assessment, previous_assessment)
        similar = self._build_similar(metrics, current_assessment, previous_assessment)

        return {
            "previous_workout_date": getattr(previous_workout, "start_time", None).strftime("%Y-%m-%d") if getattr(previous_workout, "start_time", None) else None,
            "days_since": self._days_since(current_workout, previous_workout),
            "match_confidence": confidence,
            "metrics": metrics,
            "improvements": improvements,
            "regressions": regressions,
            "similar": similar,
        }

    def _build_metrics(self, current_assessment: AssessmentResult, previous_assessment: AssessmentResult, current_workout: Activity, previous_workout: Activity) -> dict:
        sport = current_workout.sport
        metrics = {
            "objective_achieved": {
                "today": current_assessment.objective_achieved_score,
                "last": previous_assessment.objective_achieved_score,
                "difference": current_assessment.objective_achieved_score - previous_assessment.objective_achieved_score,
                "status": self._status(current_assessment.objective_achieved_score, previous_assessment.objective_achieved_score),
            },
            "completion": {
                "today": 100,
                "last": 100,
                "difference": 0,
                "status": "Stable",
            },
            "primary_limiter": {
                "today": current_assessment.primary_limiter,
                "last": previous_assessment.primary_limiter,
                "status": "Stable",
            },
        }

        if sport == Sport.RUN:
            metrics["average_hard_interval_pace"] = {
                "today": None,
                "last": None,
                "difference": None,
                "status": "Unknown",
            }
            metrics["recovery_hr"] = {
                "today": None,
                "last": None,
                "difference": None,
                "status": "Unknown",
            }
            metrics["cadence"] = {
                "today": None,
                "last": None,
                "difference": None,
                "status": "Stable",
            }
        else:
            metrics["average_interval_power"] = {
                "today": None,
                "last": None,
                "difference": None,
                "status": "Unknown",
            }
            metrics["average_speed"] = {
                "today": None,
                "last": None,
                "difference": None,
                "status": "Unknown",
            }
            metrics["cadence"] = {
                "today": None,
                "last": None,
                "difference": None,
                "status": "Stable",
            }

        return metrics

    def _build_improvements(self, metrics: dict, current_assessment: AssessmentResult, previous_assessment: AssessmentResult) -> list[str]:
        improvements = []
        if current_assessment.objective_achieved_score > previous_assessment.objective_achieved_score:
            improvements.append("Objective achieved improved")
        if current_assessment.primary_limiter == previous_assessment.primary_limiter:
            improvements.append("Primary limiter remained consistent")
        return improvements

    def _build_regressions(self, metrics: dict, current_assessment: AssessmentResult, previous_assessment: AssessmentResult) -> list[str]:
        regressions = []
        if current_assessment.objective_achieved_score < previous_assessment.objective_achieved_score:
            regressions.append("Objective achieved regressed")
        return regressions

    def _build_similar(self, metrics: dict, current_assessment: AssessmentResult, previous_assessment: AssessmentResult) -> list[str]:
        similar = []
        if current_assessment.primary_limiter == previous_assessment.primary_limiter:
            similar.append("Primary limiter was unchanged")
        return similar

    def _status(self, current_value: int, previous_value: int) -> str:
        if current_value > previous_value:
            return "Improved"
        if current_value < previous_value:
            return "Regressed"
        return "Stable"

    def _days_since(self, current_workout: Activity, previous_workout: Activity) -> int | None:
        current_time = getattr(current_workout, "start_time", None)
        previous_time = getattr(previous_workout, "start_time", None)
        if current_time is None or previous_time is None:
            return None
        return max(0, (current_time - previous_time).days)

    def _step_signature(self, steps: list) -> tuple:
        return tuple(sorted((step.get("duration_type"), step.get("duration_value"), step.get("intensity")) for step in steps if isinstance(step, dict)))
