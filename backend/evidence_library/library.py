"""Run all evidence detectors and return ranked results."""
from __future__ import annotations
from typing import Any, List
from backend.evidence_library.models import EvidenceItem
from backend.evidence_library import detectors
from backend.models.activity import ExecutedInterval


class EvidenceLibrary:
    """Orchestrate all detectors and return evidence sorted by importance."""

    def run(self, all_intervals: List[ExecutedInterval], planned_reps: int = 0) -> List[EvidenceItem]:
        hard = [iv for iv in all_intervals if iv.type.lower() == "interval"]
        recovery = [iv for iv in all_intervals if iv.type.lower() == "recovery"]

        detector_calls = [
            (detectors.detect_interval_consistency, (hard,)),
            (detectors.detect_pace_trajectory, (hard,)),
            (detectors.detect_best_interval, (hard,)),
            (detectors.detect_most_efficient_interval, (hard,)),
            (detectors.detect_recovery_hr_trend, (recovery,)),
            (detectors.detect_recovery_pace_trend, (recovery,)),
            (detectors.detect_heart_rate_stability, (hard,)),
            (detectors.detect_cadence_stability, (hard,)),
            (detectors.detect_cadence_drop, (hard,)),
            (detectors.detect_turning_point, (hard,)),
            (detectors.detect_strong_finish, (hard,)),
            (detectors.detect_positive_negative_split, (hard,)),
            (detectors.detect_execution_consistency, (hard,)),
            (detectors.detect_workout_completion, (all_intervals, planned_reps)),
            (detectors.detect_most_interesting_observation, (hard,)),
        ]

        results: List[EvidenceItem] = []
        for fn, args in detector_calls:
            try:
                item = fn(*args)
                if item is not None:
                    results.append(item)
            except Exception:
                continue  # never let a detector failure break the pipeline

        return sorted(results, key=lambda x: x.importance, reverse=True)
