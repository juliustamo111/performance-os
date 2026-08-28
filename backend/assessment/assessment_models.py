"""Assessment result models for deterministic workout evaluation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AssessmentResult:
    """Deterministic assessment of how well the workout achieved its objective."""

    workout_objective: str
    objective_achieved_score: int
    assessment: str
    confidence: float
    certainty: float
    primary_limiter: str
    secondary_limiter: str
    strongest_characteristic: str
    weakest_characteristic: str
    training_effect: str
    evidence_used: list[str] = field(default_factory=list)
    hypothesis_used: list[str] = field(default_factory=list)
    supporting_evidence: list[str] = field(default_factory=list)
    supporting_hypotheses: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
