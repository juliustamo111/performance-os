"""Ranking helpers for reasoning hypotheses."""

from __future__ import annotations

from backend.reasoning.hypotheses.models import Hypothesis


def rank_hypotheses(hypotheses: list[Hypothesis]) -> list[Hypothesis]:
    """Sort hypotheses by confidence, severity, and category importance."""

    severity_rank = {"critical": 4, "high": 3, "moderate": 2, "low": 1, "minimal": 0}
    category_rank = {
        "fatigue": 3,
        "pacing": 2,
        "recovery": 2,
        "cardiovascular": 2,
        "execution": 2,
        "general": 1,
    }

    return sorted(
        hypotheses,
        key=lambda hypothesis: (
            -hypothesis.confidence,
            -severity_rank.get(hypothesis.severity, 0),
            -category_rank.get(hypothesis.category, 0),
            hypothesis.title,
        ),
    )
