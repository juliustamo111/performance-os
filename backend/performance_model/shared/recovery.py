"""Structured recovery concepts for the performance model."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RecoveryLevel:
    """A structured recovery quality level."""

    key: str
    label: str
    description: str
    physiological_characteristics: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)


EXCELLENT_RECOVERY = RecoveryLevel(
    key="excellent",
    label="Excellent",
    description="Recovery is efficient and complete between efforts.",
    physiological_characteristics=("low_recovery_hr", "stable_recovery_pace", "rapid_return_to_baseline"),
    metadata={"severity": "low"},
)

GOOD_RECOVERY = RecoveryLevel(
    key="good",
    label="Good",
    description="Recovery is mostly effective with only minor residual strain.",
    physiological_characteristics=("moderate_recovery_hr", "acceptable_recovery_pace", "minor_residual_strain"),
    metadata={"severity": "low"},
)

MODERATE_RECOVERY = RecoveryLevel(
    key="moderate",
    label="Moderate",
    description="Recovery is partially effective and some strain carries into the next effort.",
    physiological_characteristics=("elevated_recovery_hr", "slower_recovery_pace", "clear_residual_strain"),
    metadata={"severity": "moderate"},
)

POOR_RECOVERY = RecoveryLevel(
    key="poor",
    label="Poor",
    description="Recovery quality is limited and the athlete arrives at subsequent efforts under strain.",
    physiological_characteristics=("high_recovery_hr", "very_slow_recovery_pace", "persistent_strain"),
    metadata={"severity": "high"},
)

VERY_POOR_RECOVERY = RecoveryLevel(
    key="very_poor",
    label="Very Poor",
    description="Recovery is ineffective and the session becomes increasingly demanding from one effort to the next.",
    physiological_characteristics=("very_high_recovery_hr", "poor_recovery_pace_control", "severe_residual_strain"),
    metadata={"severity": "critical"},
)

RECOVERY_LEVELS = (
    EXCELLENT_RECOVERY,
    GOOD_RECOVERY,
    MODERATE_RECOVERY,
    POOR_RECOVERY,
    VERY_POOR_RECOVERY,
)
