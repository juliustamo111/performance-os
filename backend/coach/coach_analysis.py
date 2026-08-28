"""Structured coaching analysis output."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend.coach.finding import Finding


@dataclass(frozen=True)
class CoachAnalysis:
    """Structured coaching output intended for downstream LLM consumption."""

    workout_score: int
    execution_rating: str
    positives: list[str] = field(default_factory=list)
    concerns: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    summary_metrics: dict[str, Any] = field(default_factory=dict)
    athlete_context: dict[str, Any] | None = None
