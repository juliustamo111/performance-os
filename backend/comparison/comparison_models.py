"""Models for deterministic workout comparisons."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ComparisonResult:
    """Deterministic comparison between a current and previous workout execution."""

    previous_workout_date: str | None
    days_since: int | None
    match_confidence: float
    metrics: dict[str, Any] = field(default_factory=dict)
    improvements: list[str] = field(default_factory=list)
    regressions: list[str] = field(default_factory=list)
    similar: list[str] = field(default_factory=list)
