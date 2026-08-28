"""Deterministic coaching findings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

Severity = Literal["positive", "neutral", "warning"]
Category = Literal["execution", "pacing", "physiology", "mechanics", "fatigue", "recovery"]


@dataclass(frozen=True)
class Finding:
    """A structured coaching insight generated from deterministic rules."""

    severity: Severity
    category: Category
    title: str
    description: str
    confidence: int = 50
    evidence: Optional[str] = None
