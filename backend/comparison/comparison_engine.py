"""Deterministic workout comparison engine."""

from __future__ import annotations

from backend.assessment.assessment_models import AssessmentResult
from backend.comparison.comparison_models import ComparisonResult
from backend.comparison.comparison_rules import ComparisonRules
from backend.models.activity import Activity
from backend.workout_intent.intent_models import WorkoutIntent


class ComparisonEngine:
    """Compare the current workout against a prior execution of the same workout."""

    def __init__(self, rules: ComparisonRules | None = None) -> None:
        self.rules = rules or ComparisonRules()

    def compare(
        self,
        current_assessment: AssessmentResult,
        current_workout: Activity,
        previous_workout: Activity,
        previous_assessment: AssessmentResult,
        current_intent: WorkoutIntent,
        previous_intent: WorkoutIntent,
    ) -> ComparisonResult:
        payload = self.rules.compare(current_assessment, previous_assessment, current_workout, previous_workout, current_intent, previous_intent)
        return ComparisonResult(
            previous_workout_date=payload.get("previous_workout_date"),
            days_since=payload.get("days_since"),
            match_confidence=payload.get("match_confidence", 0.0),
            metrics=payload.get("metrics", {}),
            improvements=payload.get("improvements", []),
            regressions=payload.get("regressions", []),
            similar=payload.get("similar", []),
        )
