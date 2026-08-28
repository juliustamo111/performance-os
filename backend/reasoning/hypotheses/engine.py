"""Deterministic performance reasoning engine."""

from __future__ import annotations

from backend.reasoning.evidence import Evidence
from backend.reasoning.hypotheses.confidence import confidence_from_evidence
from backend.reasoning.hypotheses.models import Hypothesis
from backend.reasoning.hypotheses.ranking import rank_hypotheses


class PerformanceReasoningEngine:
    """Create structured hypotheses from evidence objects only."""

    def build(self, evidence: list[Evidence]) -> list[Hypothesis]:
        evidence_lookup = {item.id: item for item in evidence}
        hypotheses: list[Hypothesis] = []

        hypotheses.extend(self._pacing_hypotheses(evidence_lookup))
        hypotheses.extend(self._recovery_hypotheses(evidence_lookup))
        hypotheses.extend(self._fatigue_hypotheses(evidence_lookup))
        hypotheses.extend(self._cardiovascular_hypotheses(evidence_lookup))
        hypotheses.extend(self._execution_hypotheses(evidence_lookup))

        return rank_hypotheses(hypotheses)

    def _pacing_hypotheses(self, evidence_lookup: dict[str, Evidence]) -> list[Hypothesis]:
        hypotheses: list[Hypothesis] = []
        pace_fade = self._by_id(evidence_lookup, "pacing.pace_fade")
        pace_variability = self._by_id(evidence_lookup, "pacing.pace_variability")
        fastest_interval = self._by_id(evidence_lookup, "pacing.fastest_interval")
        slowest_interval = self._by_id(evidence_lookup, "pacing.slowest_interval")

        if pace_fade is not None and pace_fade.value is not None and pace_fade.value >= 10:
            hypotheses.append(
                Hypothesis(
                    id="pacing.late_fade",
                    category="pacing",
                    title="Late Fade",
                    confidence=confidence_from_evidence([("pace_fade", True), ("pace_variability", pace_variability.value is not None and pace_variability.value > 5)], base=0.8),
                    severity="moderate",
                    supporting_evidence=["pace_fade", "pace_variability"],
                    contradicting_evidence=[],
                    reasoning=["Pace slowed through the later portion of the session.", "The spread between fastest and slowest intervals widened."],
                    metadata={"evidence_ids": ["pacing.pace_fade", "pacing.pace_variability"]},
                )
            )

        if fastest_interval is not None and slowest_interval is not None:
            hypotheses.append(
                Hypothesis(
                    id="pacing.positive_pacing",
                    category="pacing",
                    title="Positive Pacing",
                    confidence=confidence_from_evidence([("fastest_interval", True), ("slowest_interval", True)], base=0.75),
                    severity="low",
                    supporting_evidence=["fastest_interval", "slowest_interval"],
                    contradicting_evidence=[],
                    reasoning=["The interval sequence showed a meaningful early-to-late pace split."],
                    metadata={"evidence_ids": ["pacing.fastest_interval", "pacing.slowest_interval"]},
                )
            )

        if pace_variability is not None and pace_variability.value is not None and pace_variability.value <= 3:
            hypotheses.append(
                Hypothesis(
                    id="pacing.even_pacing",
                    category="pacing",
                    title="Even Pacing",
                    confidence=confidence_from_evidence([("pace_variability", True)], base=0.78),
                    severity="low",
                    supporting_evidence=["pace_variability"],
                    contradicting_evidence=[],
                    reasoning=["Pace variability stayed low across the interval sequence."],
                    metadata={"evidence_ids": ["pacing.pace_variability"]},
                )
            )

        return hypotheses

    def _recovery_hypotheses(self, evidence_lookup: dict[str, Evidence]) -> list[Hypothesis]:
        hypotheses: list[Hypothesis] = []
        recovery_pace = self._by_id(evidence_lookup, "recovery.average_recovery_pace")
        recovery_hr = self._by_id(evidence_lookup, "recovery.average_recovery_hr")
        recovery_consistency = self._by_id(evidence_lookup, "recovery.recovery_consistency")

        recovery_consistency_value = recovery_consistency.value if recovery_consistency is not None else None
        recovery_pace_value = recovery_pace.value if recovery_pace is not None else None
        recovery_hr_value = recovery_hr.value if recovery_hr is not None else None

        if (
            recovery_consistency_value is not None and recovery_consistency_value >= 4.0
        ) or (
            recovery_pace_value is not None and recovery_pace_value >= 300.0
        ) or (
            recovery_hr_value is not None and recovery_hr_value >= 120.0
        ):
            hypotheses.append(
                Hypothesis(
                    id="recovery.incomplete_recovery",
                    category="recovery",
                    title="Incomplete Recovery",
                    confidence=confidence_from_evidence([("recovery_pace", recovery_pace_value is not None and recovery_pace_value >= 300.0), ("recovery_hr", recovery_hr_value is not None and recovery_hr_value >= 120.0), ("recovery_consistency", recovery_consistency_value is not None and recovery_consistency_value >= 4.0)], base=0.74),
                    severity="moderate",
                    supporting_evidence=["recovery_consistency", "average_recovery_pace", "average_recovery_hr"],
                    contradicting_evidence=[],
                    reasoning=["Recovery consistency was weak.", "Recovery pacing and HR stayed inconsistent between efforts."],
                    metadata={"evidence_ids": ["recovery.recovery_consistency", "recovery.average_recovery_pace", "recovery.average_recovery_hr"]},
                )
            )

        if recovery_consistency_value is not None and recovery_consistency_value <= 3.5:
            hypotheses.append(
                Hypothesis(
                    id="recovery.effective_recovery",
                    category="recovery",
                    title="Effective Recovery",
                    confidence=confidence_from_evidence([("recovery_consistency", True)], base=0.72),
                    severity="low",
                    supporting_evidence=["recovery_consistency"],
                    contradicting_evidence=[],
                    reasoning=["Recovery consistency remained controlled."],
                    metadata={"evidence_ids": ["recovery.recovery_consistency"]},
                )
            )

        return hypotheses

    def _fatigue_hypotheses(self, evidence_lookup: dict[str, Evidence]) -> list[Hypothesis]:
        hypotheses: list[Hypothesis] = []
        pace_fade = self._by_id(evidence_lookup, "pacing.pace_fade")
        hr_drift = self._by_id(evidence_lookup, "heart_rate.hr_drift")
        cadence_fade = self._by_id(evidence_lookup, "cadence.cadence_fade")

        if pace_fade is not None and pace_fade.value is not None and pace_fade.value >= 10 and cadence_fade is not None and cadence_fade.value is not None and cadence_fade.value > 0:
            hypotheses.append(
                Hypothesis(
                    id="fatigue.mechanical_fatigue",
                    category="fatigue",
                    title="Mechanical Fatigue",
                    confidence=confidence_from_evidence([("pace_fade", True), ("cadence_fade", True), ("hr_drift", hr_drift.value is not None and hr_drift.value <= 5)], base=0.82),
                    severity="moderate",
                    supporting_evidence=["pace_fade", "cadence_fade", "hr_drift"],
                    contradicting_evidence=[],
                    reasoning=["Pace slowed while cadence declined.", "Heart-rate drift did not dominate the picture."],
                    metadata={"evidence_ids": ["pacing.pace_fade", "cadence.cadence_fade", "heart_rate.hr_drift"]},
                )
            )

        if hr_drift is not None and hr_drift.value is not None and hr_drift.value > 8:
            hypotheses.append(
                Hypothesis(
                    id="fatigue.cardiovascular_fatigue",
                    category="fatigue",
                    title="Cardiovascular Fatigue",
                    confidence=confidence_from_evidence([("hr_drift", True), ("pace_fade", pace_fade.value is not None and pace_fade.value >= 10)], base=0.78),
                    severity="moderate",
                    supporting_evidence=["hr_drift", "pace_fade"],
                    contradicting_evidence=[],
                    reasoning=["Heart-rate drift increased through the workout.", "The later intervals appeared more physiologically demanding."],
                    metadata={"evidence_ids": ["heart_rate.hr_drift", "pacing.pace_fade"]},
                )
            )

        if hr_drift is not None and hr_drift.value is not None and hr_drift.value <= 3 and pace_fade is not None and pace_fade.value is not None and pace_fade.value <= 5:
            hypotheses.append(
                Hypothesis(
                    id="fatigue.minimal_fatigue_response",
                    category="fatigue",
                    title="Minimal Fatigue Response",
                    confidence=confidence_from_evidence([("hr_drift", True), ("pace_fade", True)], base=0.76),
                    severity="low",
                    supporting_evidence=["hr_drift", "pace_fade"],
                    contradicting_evidence=[],
                    reasoning=["Both pacing drift and heart-rate drift remained low."],
                    metadata={"evidence_ids": ["heart_rate.hr_drift", "pacing.pace_fade"]},
                )
            )

        return hypotheses

    def _cardiovascular_hypotheses(self, evidence_lookup: dict[str, Evidence]) -> list[Hypothesis]:
        hypotheses: list[Hypothesis] = []
        hr_drift = self._by_id(evidence_lookup, "heart_rate.hr_drift")
        avg_hr = self._by_id(evidence_lookup, "heart_rate.average_interval_hr")
        recovery_hr = self._by_id(evidence_lookup, "heart_rate.average_recovery_hr")
        peak_hr = self._by_id(evidence_lookup, "heart_rate.peak_hr")

        if hr_drift is not None and hr_drift.value is not None and hr_drift.value > 8:
            hypotheses.append(
                Hypothesis(
                    id="cardiovascular.increasing_strain",
                    category="cardiovascular",
                    title="Increasing Cardiovascular Strain",
                    confidence=confidence_from_evidence([("hr_drift", True), ("avg_hr", avg_hr.value is not None), ("recovery_hr", recovery_hr.value is not None)], base=0.8),
                    severity="moderate",
                    supporting_evidence=["hr_drift", "average_interval_hr", "average_recovery_hr"],
                    contradicting_evidence=[],
                    reasoning=["Heart-rate drift increased as the workout progressed.", "Recovery HR remained elevated enough to indicate strain."],
                    metadata={"evidence_ids": ["heart_rate.hr_drift", "heart_rate.average_interval_hr", "heart_rate.average_recovery_hr"]},
                )
            )

        if hr_drift is not None and hr_drift.value is not None and hr_drift.value <= 3:
            hypotheses.append(
                Hypothesis(
                    id="cardiovascular.stable_response",
                    category="cardiovascular",
                    title="Stable Cardiovascular Response",
                    confidence=confidence_from_evidence([("hr_drift", True)], base=0.77),
                    severity="low",
                    supporting_evidence=["hr_drift"],
                    contradicting_evidence=[],
                    reasoning=["Heart-rate drift stayed low across the workout."],
                    metadata={"evidence_ids": ["heart_rate.hr_drift"]},
                )
            )

        if peak_hr is not None and peak_hr.value is not None and peak_hr.value >= 180:
            hypotheses.append(
                Hypothesis(
                    id="cardiovascular.high_stress",
                    category="cardiovascular",
                    title="High Cardiovascular Stress",
                    confidence=confidence_from_evidence([("peak_hr", True), ("hr_drift", hr_drift.value is not None and hr_drift.value > 5)], base=0.79),
                    severity="moderate",
                    supporting_evidence=["peak_hr", "hr_drift"],
                    contradicting_evidence=[],
                    reasoning=["Peak HR reached a high level during the workout."],
                    metadata={"evidence_ids": ["heart_rate.peak_hr", "heart_rate.hr_drift"]},
                )
            )

        return hypotheses

    def _execution_hypotheses(self, evidence_lookup: dict[str, Evidence]) -> list[Hypothesis]:
        hypotheses: list[Hypothesis] = []
        completion = self._by_id(evidence_lookup, "completion.workout_completed")
        cadence = self._by_id(evidence_lookup, "cadence.cadence_variability")
        pacing = self._by_id(evidence_lookup, "pacing.pace_variability")
        recovery = self._by_id(evidence_lookup, "recovery.recovery_consistency")

        if completion is not None and completion.value == 1.0 and pacing is not None and pacing.value is not None and pacing.value <= 3 and recovery is not None and recovery.value is not None and recovery.value <= 4:
            hypotheses.append(
                Hypothesis(
                    id="execution.excellent_execution",
                    category="execution",
                    title="Excellent Execution",
                    confidence=confidence_from_evidence([("completion", True), ("pacing", True), ("recovery", True)], base=0.86),
                    severity="moderate",
                    supporting_evidence=["completion", "pacing", "recovery"],
                    contradicting_evidence=[],
                    reasoning=["The workout completed and pacing and recovery remained controlled."],
                    metadata={"evidence_ids": ["completion.workout_completed", "pacing.pace_variability", "recovery.recovery_consistency"]},
                )
            )

        if completion is not None and completion.value == 1.0 and pacing is not None and pacing.value is not None and pacing.value <= 8:
            hypotheses.append(
                Hypothesis(
                    id="execution.good_execution",
                    category="execution",
                    title="Good Execution",
                    confidence=confidence_from_evidence([("completion", True), ("pacing", True)], base=0.74),
                    severity="low",
                    supporting_evidence=["completion", "pacing"],
                    contradicting_evidence=[],
                    reasoning=["The workout completed and pacing was broadly controlled."],
                    metadata={"evidence_ids": ["completion.workout_completed", "pacing.pace_variability"]},
                )
            )

        if completion is not None and completion.value == 0.0:
            hypotheses.append(
                Hypothesis(
                    id="execution.poor_execution",
                    category="execution",
                    title="Poor Execution",
                    confidence=confidence_from_evidence([("completion", True)], base=0.72),
                    severity="moderate",
                    supporting_evidence=["completion"],
                    contradicting_evidence=[],
                    reasoning=["The workout did not complete as planned."],
                    metadata={"evidence_ids": ["completion.workout_completed"]},
                )
            )

        return hypotheses

    def _by_id(self, evidence_lookup: dict[str, Evidence], evidence_id: str) -> Evidence | None:
        return evidence_lookup.get(evidence_id)
