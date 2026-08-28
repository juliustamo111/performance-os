"""Running-specific performance model definitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RunningSessionType:
    """A structured running session concept."""

    key: str
    label: str
    description: str
    intended_characteristics: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)


EASY_RUN = RunningSessionType(
    key="easy_run",
    label="Easy run",
    description="A low-stress aerobic run with relaxed form and controlled effort.",
    intended_characteristics=("low_strain", "relaxed_form", "steady_pacing"),
    metadata={"sport": "running"},
)

TEMPO_RUN = RunningSessionType(
    key="tempo_run",
    label="Tempo run",
    description="A sustained threshold-style effort that should feel controlled and repeatable.",
    intended_characteristics=("threshold_effort", "controlled_pacing", "sustainable_rhythm"),
    metadata={"sport": "running"},
)

LONG_RUN = RunningSessionType(
    key="long_run",
    label="Long run",
    description="A long aerobic session used to build durability and aerobic endurance.",
    intended_characteristics=("aerobic_endurance", "durability", "steady_recovery"),
    metadata={"sport": "running"},
)

HILL_REPEATS = RunningSessionType(
    key="hill_repeats",
    label="Hill repeats",
    description="A strength-oriented session that should preserve form despite increasing power demand.",
    intended_characteristics=("strength", "form_control", "repeatable_efforts"),
    metadata={"sport": "running"},
)

VO2_SESSION = RunningSessionType(
    key="vo2_session",
    label="VO2 session",
    description="A high-intensity interval session intended to increase aerobic power and capacity.",
    intended_characteristics=("high_intensity", "power_output", "controlled_recovery"),
    metadata={"sport": "running"},
)

RUNNING_SESSION_TYPES = (
    EASY_RUN,
    TEMPO_RUN,
    LONG_RUN,
    HILL_REPEATS,
    VO2_SESSION,
)
