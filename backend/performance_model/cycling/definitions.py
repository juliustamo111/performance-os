"""Cycling-specific performance model definitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class CyclingSessionType:
    """A structured cycling session concept."""

    key: str
    label: str
    description: str
    intended_characteristics: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)


ENDURANCE_RIDE = CyclingSessionType(
    key="endurance_ride",
    label="Endurance ride",
    description="A long steady ride focused on aerobic efficiency and durability.",
    intended_characteristics=("aerobic_endurance", "durability", "steady_output"),
    metadata={"sport": "cycling"},
)

SWEET_SPOT_RIDE = CyclingSessionType(
    key="sweet_spot_ride",
    label="Sweet spot ride",
    description="A controlled threshold-adjacent ride intended to build sustainable power.",
    intended_characteristics=("sustainable_power", "controlled_effort", "repeatable_output"),
    metadata={"sport": "cycling"},
)

THRESHOLD_RIDE = CyclingSessionType(
    key="threshold_ride",
    label="Threshold ride",
    description="A sustained high-output session intended to raise threshold power.",
    intended_characteristics=("threshold_power", "controlled_pacing", "durability"),
    metadata={"sport": "cycling"},
)

VO2_RIDE = CyclingSessionType(
    key="vo2_ride",
    label="VO2 ride",
    description="A high-intensity interval ride that stresses aerobic power and recovery capacity.",
    intended_characteristics=("high_intensity", "power_output", "controlled_recovery"),
    metadata={"sport": "cycling"},
)

SPRINT_SESSION = CyclingSessionType(
    key="sprint_session",
    label="Sprint session",
    description="A short, explosive session focused on neuromuscular power and repeatability.",
    intended_characteristics=("power", "neuromuscular", "repeatability"),
    metadata={"sport": "cycling"},
)

LONG_RIDE = CyclingSessionType(
    key="long_ride",
    label="Long ride",
    description="An extended ride designed to build endurance and resilience.",
    intended_characteristics=("endurance", "durability", "steady_recovery"),
    metadata={"sport": "cycling"},
)

CYCLING_SESSION_TYPES = (
    ENDURANCE_RIDE,
    SWEET_SPOT_RIDE,
    THRESHOLD_RIDE,
    VO2_RIDE,
    SPRINT_SESSION,
    LONG_RIDE,
)
