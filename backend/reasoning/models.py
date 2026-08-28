"""Structured evidence models for the reasoning layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Evidence:
    """Structured, deterministic evidence for future reasoning modules."""

    id: str
    category: str
    title: str
    value: float | int | None
    unit: str
    confidence: float
    severity: str
    direction: str
    supporting_metrics: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
