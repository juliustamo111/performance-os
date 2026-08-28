"""Structured durability concepts for the performance model."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class DurabilityProfile:
    """A structured durability concept."""

    key: str
    description: str
    characteristics: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)


DURABLE = DurabilityProfile(
    key="durable",
    description="The athlete maintains pace, power, heart rate, and cadence in a controlled way across the session.",
    characteristics=("stable_pace", "stable_power", "stable_hr", "stable_cadence"),
    metadata={"domain": "durability"},
)

LESS_DURABLE = DurabilityProfile(
    key="less_durable",
    description="The athlete begins to lose control of pace, power, heart rate, or cadence as the session progresses.",
    characteristics=("pace_fade", "power_fade", "hr_drift", "cadence_drop"),
    metadata={"domain": "durability"},
)

LOW_DURABILITY = DurabilityProfile(
    key="low_durability",
    description="The athlete shows pronounced drift in key performance variables and cannot sustain the intended stimulus.",
    characteristics=("large_pace_fade", "large_power_fade", "large_hr_drift", "marked_cadence_drop"),
    metadata={"domain": "durability"},
)

DURABILITY_PROFILES = (DURABLE, LESS_DURABLE, LOW_DURABILITY)
