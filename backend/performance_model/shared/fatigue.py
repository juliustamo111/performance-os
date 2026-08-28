"""Structured fatigue concepts for the performance model."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class FatigueCategory:
    """A structured fatigue concept with supporting and contradictory evidence."""

    key: str
    description: str
    expected_evidence: tuple[str, ...] = field(default_factory=tuple)
    contradictory_evidence: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)


MECHANICAL_FATIGUE = FatigueCategory(
    key="mechanical",
    description="A decline in efficient movement mechanics under load, often reflected in slower pace and reduced cadence.",
    expected_evidence=("pace_fade", "cadence_decline", "stable_hr"),
    contradictory_evidence=("no_pace_fade", "stable_cadence"),
    metadata={"domain": "biomechanics"},
)

CARDIOVASCULAR_FATIGUE = FatigueCategory(
    key="cardiovascular",
    description="Increasing physiological strain as heart rate rises and recovery becomes less efficient.",
    expected_evidence=("hr_drift", "elevated_recovery_hr", "high_peak_hr"),
    contradictory_evidence=("stable_hr", "low_strain"),
    metadata={"domain": "cardiovascular"},
)

NEUROMUSCULAR_FATIGUE = FatigueCategory(
    key="neuromuscular",
    description="Reduced force output or rhythm quality caused by neuromuscular fatigue rather than pure cardiovascular stress.",
    expected_evidence=("cadence_drop", "power_drop", "reduced_torque"),
    contradictory_evidence=("stable_cadence", "stable_power"),
    metadata={"domain": "neuromuscular"},
)

THERMOREGULATORY_FATIGUE = FatigueCategory(
    key="thermoregulatory",
    description="Fatigue associated with heat stress, elevated thermal load, or reduced thermoregulation efficiency.",
    expected_evidence=("heat_load", "elevated_hr_for_work", "reduced_recovery"),
    contradictory_evidence=("cool_conditions", "stable_temperature"),
    metadata={"domain": "thermoregulation"},
)

FUEL_LIMITATION = FatigueCategory(
    key="fuel_limitation",
    description="A reduction in performance linked to substrate depletion or limited energy availability.",
    expected_evidence=("late_fade", "reduced_power", "high_rpe"),
    contradictory_evidence=("high_carbs", "stable_endurance"),
    metadata={"domain": "metabolism"},
)

UNKNOWN_FATIGUE = FatigueCategory(
    key="unknown",
    description="The available evidence does not clearly support a specific fatigue mechanism.",
    expected_evidence=(),
    contradictory_evidence=(),
    metadata={"domain": "unknown"},
)

FATIGUE_CATEGORIES = (
    MECHANICAL_FATIGUE,
    CARDIOVASCULAR_FATIGUE,
    NEUROMUSCULAR_FATIGUE,
    THERMOREGULATORY_FATIGUE,
    FUEL_LIMITATION,
    UNKNOWN_FATIGUE,
)
