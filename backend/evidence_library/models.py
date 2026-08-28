"""Evidence data models."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class EvidenceItem:
    title: str
    category: str  # pacing | heart_rate | cadence | recovery | execution
    importance: float  # 0.0–1.0
    confidence: float  # 0.0–1.0
    observation: str
    pattern: str
    evidence: list  # [{"label": str, "value": str}]
    interpretation: str
    question: Optional[str] = None  # athlete-facing question this card answers
    why_this_matters: Optional[str] = None
