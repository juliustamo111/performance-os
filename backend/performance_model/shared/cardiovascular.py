"""Structured cardiovascular response concepts for the performance model."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class CardiovascularResponse:
    """A structured cardiovascular response concept."""

    key: str
    label: str
    description: str
    expected_evidence: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)


STABLE_RESPONSE = CardiovascularResponse(
    key="stable_response",
    label="Stable response",
    description="Heart rate and workload remain relatively aligned across the session.",
    expected_evidence=("stable_hr", "stable_recovery_hr", "modest_drift"),
    metadata={"domain": "cardiovascular"},
)

INCREASING_STRAIN = CardiovascularResponse(
    key="increasing_strain",
    label="Increasing strain",
    description="Heart rate rises progressively and recovery becomes less efficient.",
    expected_evidence=("hr_drift", "high_recovery_hr", "increasing_peak_hr"),
    metadata={"domain": "cardiovascular"},
)

HIGH_STRAIN = CardiovascularResponse(
    key="high_strain",
    label="High strain",
    description="The workload produces a strong cardiovascular cost and elevated stress across the session.",
    expected_evidence=("high_peak_hr", "strong_hr_drift", "elevated_recovery_hr"),
    metadata={"domain": "cardiovascular"},
)

LOW_STRAIN = CardiovascularResponse(
    key="low_strain",
    label="Low strain",
    description="The session stays physiologically light relative to the prescribed effort.",
    expected_evidence=("stable_hr", "low_peak_hr", "low_recovery_hr"),
    metadata={"domain": "cardiovascular"},
)

CARDIOVASCULAR_RESPONSES = (
    STABLE_RESPONSE,
    INCREASING_STRAIN,
    HIGH_STRAIN,
    LOW_STRAIN,
)
