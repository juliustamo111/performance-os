"""Structured execution concepts for the performance model."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ExecutionProfile:
    """A structured execution quality profile."""

    key: str
    label: str
    description: str
    characteristics: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)


CONTROLLED_EXECUTION = ExecutionProfile(
    key="controlled",
    label="Controlled",
    description="The athlete holds the intended pacing and rhythm with a disciplined execution pattern.",
    characteristics=("stable_pacing", "stable_rhythm", "good_timing"),
    metadata={"domain": "execution"},
)

VARIABLE_EXECUTION = ExecutionProfile(
    key="variable",
    label="Variable",
    description="The athlete shows inconsistent pacing or rhythm and drifts from the target execution.",
    characteristics=("variable_pacing", "variable_rhythm", "timing_drift"),
    metadata={"domain": "execution"},
)

UNCONTROLLED_EXECUTION = ExecutionProfile(
    key="uncontrolled",
    label="Uncontrolled",
    description="The athlete loses control of the session and the intended structure deteriorates.",
    characteristics=("pacing_breakdown", "rhythm_breakdown", "poor_timing"),
    metadata={"domain": "execution"},
)

EXECUTION_PROFILES = (CONTROLLED_EXECUTION, VARIABLE_EXECUTION, UNCONTROLLED_EXECUTION)
