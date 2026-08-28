"""Models for inferred workout intent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class IntentDefinition:
    """Definition of a workout intent with behavioral expectations."""

    key: str
    title: str
    description: str
    success_characteristics: tuple[str, ...] = field(default_factory=tuple)
    acceptable_fatigue: tuple[str, ...] = field(default_factory=tuple)
    failure_characteristics: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class WorkoutIntent:
    """Inferred workout intent for a given activity."""

    id: str
    title: str
    confidence: float
    detection_method: str
    expected_characteristics: tuple[str, ...]
    definition: IntentDefinition | None = None
