"""Confidence scoring for deterministic hypotheses."""

from __future__ import annotations

from typing import Any


def combine_confidence(base: float, supporting_count: int, contradiction_count: int) -> float:
    """Blend a base confidence with evidence support and contradiction counts."""

    adjusted = base + (0.04 * supporting_count) - (0.06 * contradiction_count)
    return round(max(0.0, min(0.99, adjusted)), 2)


def confidence_from_evidence(evidence_values: list[tuple[str, Any]], base: float = 0.6) -> float:
    """Create a confidence score from evidence signals."""

    if not evidence_values:
        return round(base, 2)
    supporting_count = sum(1 for _, value in evidence_values if bool(value))
    contradiction_count = sum(1 for _, value in evidence_values if value is False)
    return combine_confidence(base, supporting_count, contradiction_count)
