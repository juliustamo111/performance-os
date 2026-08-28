"""Builder for combining structured evidence objects."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.reasoning.evidence import (
    build_cadence_evidence,
    build_completion_evidence,
    build_heart_rate_evidence,
    build_pacing_evidence,
    build_recovery_evidence,
)
from backend.reasoning.models import Evidence

if TYPE_CHECKING:
    from backend.analysis.workout_evaluator import WorkoutEvaluation


class EvidenceBuilder:
    """Create a deterministic evidence list from a workout evaluation."""

    def build(self, workout: "WorkoutEvaluation") -> list[Evidence]:
        evidence: list[Evidence] = []
        evidence.extend(build_pacing_evidence(workout))
        evidence.extend(build_heart_rate_evidence(workout))
        evidence.extend(build_cadence_evidence(workout))
        evidence.extend(build_recovery_evidence(workout))
        evidence.extend(build_completion_evidence(workout))
        return evidence
