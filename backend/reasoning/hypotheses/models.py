"""Structured hypothesis models for the performance reasoning engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Hypothesis:
    """A deterministic, structured hypothesis about what happened during a workout."""

    id: str
    category: str
    title: str
    confidence: float
    severity: str
    supporting_evidence: list[str] = field(default_factory=list)
    contradicting_evidence: list[str] = field(default_factory=list)
    reasoning: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
