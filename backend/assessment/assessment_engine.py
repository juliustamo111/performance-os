"""Deterministic workout assessment engine for Performance OS."""

from __future__ import annotations

from backend.assessment.assessment_models import AssessmentResult
from backend.assessment.assessment_rules import AssessmentRules
from backend.reasoning.models import Evidence
from backend.reasoning.hypotheses.models import Hypothesis
from backend.workout_intent.intent_models import WorkoutIntent


class AssessmentEngine:
    """Combine intent, evidence, and reasoning into a single assessment result."""

    def __init__(self, rules: AssessmentRules | None = None) -> None:
        self.rules = rules or AssessmentRules()

    def assess(self, intent: WorkoutIntent, evidence: list[Evidence], hypotheses: list[Hypothesis]) -> AssessmentResult:
        payload = self.rules.assess(intent, evidence, hypotheses)
        return AssessmentResult(
            workout_objective=payload["workout_objective"],
            objective_achieved_score=payload["objective_achieved_score"],
            assessment=payload["assessment"],
            confidence=payload["confidence"],
            certainty=payload["certainty"],
            primary_limiter=payload["primary_limiter"],
            secondary_limiter=payload["secondary_limiter"],
            strongest_characteristic=payload["strongest_characteristic"],
            weakest_characteristic=payload["weakest_characteristic"],
            training_effect=payload["training_effect"],
            evidence_used=payload["evidence_used"],
            hypothesis_used=payload["hypothesis_used"],
            supporting_evidence=payload["supporting_evidence"],
            supporting_hypotheses=payload["supporting_hypotheses"],
            metadata=payload.get("metadata", {}),
        )
