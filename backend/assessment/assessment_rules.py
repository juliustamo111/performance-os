"""Rule-based assessment heuristics for workout objectives."""

from __future__ import annotations

from backend.performance_model.shared.cardiovascular import CARDIOVASCULAR_RESPONSES
from backend.performance_model.shared.durability import DURABILITY_PROFILES
from backend.performance_model.shared.execution import EXECUTION_PROFILES
from backend.performance_model.shared.fatigue import CARDIOVASCULAR_FATIGUE, MECHANICAL_FATIGUE, UNKNOWN_FATIGUE
from backend.performance_model.shared.recovery import MODERATE_RECOVERY, POOR_RECOVERY
from backend.workout_intent.intent_models import WorkoutIntent


class AssessmentRules:
    """Translate intent, evidence, and hypotheses into a deterministic assessment."""

    def assess(self, intent: WorkoutIntent, evidence: list, hypotheses: list) -> dict:
        if intent.title == "Unknown":
            return self._unknown_assessment(intent)

        evidence_ids = [item.id for item in evidence]
        hypothesis_ids = [item.id for item in hypotheses]

        score = self._score_for(intent, evidence, hypotheses)
        assessment = self._assessment_label(score)
        confidence = self._confidence_for(intent, evidence, hypotheses)
        certainty = self._certainty_for(intent)
        primary_limiter = self._primary_limiter(intent, evidence, hypotheses)
        secondary_limiter = self._secondary_limiter(intent, evidence, hypotheses)
        strongest_characteristic = self._strongest_characteristic(intent, evidence, hypotheses)
        weakest_characteristic = self._weakest_characteristic(intent, evidence, hypotheses)
        training_effect = self._training_effect(intent, score)

        return {
            "workout_objective": intent.title,
            "objective_achieved_score": int(round(score)),
            "assessment": assessment,
            "confidence": round(confidence, 2),
            "certainty": round(certainty, 2),
            "primary_limiter": primary_limiter,
            "secondary_limiter": secondary_limiter,
            "strongest_characteristic": strongest_characteristic,
            "weakest_characteristic": weakest_characteristic,
            "training_effect": training_effect,
            "evidence_used": evidence_ids,
            "hypothesis_used": hypothesis_ids,
            "supporting_evidence": evidence_ids,
            "supporting_hypotheses": hypothesis_ids,
            "metadata": {
                "intent_key": intent.id,
                "definition_key": intent.definition.key if intent.definition is not None else None,
            },
        }

    def _unknown_assessment(self, intent: WorkoutIntent) -> dict:
        return {
            "workout_objective": intent.title,
            "objective_achieved_score": 0,
            "assessment": "Unknown",
            "confidence": 0.2,
            "certainty": 0.2,
            "primary_limiter": "Unknown",
            "secondary_limiter": "Unknown",
            "strongest_characteristic": "Unknown",
            "weakest_characteristic": "Unknown",
            "training_effect": "Unknown",
            "evidence_used": [],
            "hypothesis_used": [],
            "supporting_evidence": [],
            "supporting_hypotheses": [],
            "metadata": {"intent_key": intent.id},
        }

    def _score_for(self, intent: WorkoutIntent, evidence: list, hypotheses: list) -> float:
        base = 85.0
        if intent.title == "VO2 Max":
            base = 90.0
        if intent.title in {"Long Run", "Endurance Ride"}:
            base = 88.0
        if intent.title in {"Easy Run", "Recovery Run", "Recovery Ride"}:
            base = 95.0
        if intent.title in {"Threshold", "Tempo", "Tempo Ride", "Sweet Spot"}:
            base = 84.0

        if any("incomplete_recovery" in hypothesis.id for hypothesis in hypotheses):
            base -= 12
        if any("fatigue" in hypothesis.id for hypothesis in hypotheses):
            base -= 8
        if any("execution" in hypothesis.id for hypothesis in hypotheses):
            base -= 6
        if any("pacing" in hypothesis.id for hypothesis in hypotheses):
            base -= 5
        if any("excellent_execution" in hypothesis.id for hypothesis in hypotheses):
            base += 8
        if any("effective_recovery" in hypothesis.id for hypothesis in hypotheses):
            base += 6

        for evidence_item in evidence:
            if evidence_item.id == "completion.workout_completed" and evidence_item.value == 0.0:
                base -= 25
            if evidence_item.id == "recovery.average_recovery_hr" and evidence_item.value is not None and evidence_item.value >= 120.0:
                base -= 10

        return max(0.0, min(100.0, base))

    def _assessment_label(self, score: float) -> str:
        if score >= 95:
            return "Excellent"
        if score >= 90:
            return "Very Good"
        if score >= 80:
            return "Good"
        if score >= 70:
            return "Acceptable"
        if score >= 55:
            return "Below Target"
        if score >= 25:
            return "Incomplete"
        return "Unknown"

    def _confidence_for(self, intent: WorkoutIntent, evidence: list, hypotheses: list) -> float:
        if intent.title == "Unknown":
            return 0.2
        confidence = 0.6
        if evidence:
            confidence += min(0.25, len(evidence) * 0.02)
        if hypotheses:
            confidence += min(0.15, len(hypotheses) * 0.03)
        return min(0.98, confidence)

    def _certainty_for(self, intent: WorkoutIntent) -> float:
        if intent.title == "Unknown":
            return 0.2
        if intent.detection_method == "Structured Garmin workout":
            return 0.95
        if intent.detection_method in {"Workout metadata", "Interval structure", "Duration"}:
            return 0.7
        return 0.6

    def _primary_limiter(self, intent: WorkoutIntent, evidence: list, hypotheses: list) -> str:
        if any("incomplete_recovery" in hypothesis.id for hypothesis in hypotheses):
            return "Recovery"
        if any("fatigue" in hypothesis.id for hypothesis in hypotheses):
            return "Cardiovascular Fatigue"
        if any("pacing" in hypothesis.id for hypothesis in hypotheses):
            return "Pacing"
        if any("execution" in hypothesis.id for hypothesis in hypotheses):
            return "Execution"
        return "Unknown"

    def _secondary_limiter(self, intent: WorkoutIntent, evidence: list, hypotheses: list) -> str:
        if any("pacing" in hypothesis.id for hypothesis in hypotheses):
            return "Pacing"
        if any("execution" in hypothesis.id for hypothesis in hypotheses):
            return "Execution"
        if any("fatigue" in hypothesis.id for hypothesis in hypotheses):
            return "Cardiovascular Fatigue"
        return "Unknown"

    def _strongest_characteristic(self, intent: WorkoutIntent, evidence: list, hypotheses: list) -> str:
        if any("effective_recovery" in hypothesis.id for hypothesis in hypotheses):
            return "Recovery"
        if any("stable_response" in hypothesis.id for hypothesis in hypotheses):
            return "Cardiovascular Response"
        if any("excellent_execution" in hypothesis.id for hypothesis in hypotheses):
            return "Execution"
        if any("even_pacing" in hypothesis.id for hypothesis in hypotheses):
            return "Pacing"
        return "Consistency"

    def _weakest_characteristic(self, intent: WorkoutIntent, evidence: list, hypotheses: list) -> str:
        if any("incomplete_recovery" in hypothesis.id for hypothesis in hypotheses):
            return "Recovery"
        if any("fatigue" in hypothesis.id for hypothesis in hypotheses):
            return "Durability"
        if any("pacing" in hypothesis.id for hypothesis in hypotheses):
            return "Pacing"
        return "Execution"

    def _training_effect(self, intent: WorkoutIntent, score: float) -> str:
        if intent.title == "Unknown":
            return "Unknown"
        if score >= 90 or intent.title in {"Threshold", "Tempo", "Tempo Ride", "Sweet Spot"} and score >= 82:
            if intent.title == "VO2 Max":
                return "High-quality VO2 stimulus"
            if intent.title in {"Threshold", "Tempo", "Tempo Ride", "Sweet Spot"}:
                return "Successful Threshold stimulus"
            if intent.title in {"Long Run", "Endurance Ride"}:
                return "Strong Aerobic stimulus"
            return "High-quality training stimulus"
        if score >= 70:
            return "Moderate training effect"
        if score >= 40:
            return "Low Training Effect"
        return "Incomplete stimulus"
