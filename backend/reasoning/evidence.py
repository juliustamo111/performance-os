"""Deterministic evidence generation helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.models.activity import ExecutedInterval
from backend.reasoning.models import Evidence

if TYPE_CHECKING:
    from backend.analysis.workout_evaluator import WorkoutEvaluation


def _intervals_for(evaluation: "WorkoutEvaluation", interval_type: str) -> list[ExecutedInterval]:
    return [interval for interval in evaluation.intervals if interval.type.lower() == interval_type.lower()]


def build_pacing_evidence(evaluation: "WorkoutEvaluation") -> list[Evidence]:
    hard_intervals = _intervals_for(evaluation, "Interval")
    pace_values = [interval.avg_pace for interval in hard_intervals if interval.avg_pace is not None]
    first_pace = pace_values[0] if pace_values else None
    last_pace = pace_values[-1] if pace_values else None
    pace_fade = round(abs(last_pace - first_pace), 2) if first_pace is not None and last_pace is not None else None
    fastest_interval = min(hard_intervals, key=lambda interval: interval.avg_pace or float("inf")) if hard_intervals else None
    slowest_interval = max(hard_intervals, key=lambda interval: interval.avg_pace or float("-inf")) if hard_intervals else None

    return [
        Evidence(
            id="pacing.average_pace",
            category="pacing",
            title="Average pace",
            value=evaluation.average_interval_pace,
            unit="sec/km",
            confidence=0.9,
            severity="moderate",
            direction="neutral",
            supporting_metrics=["average_interval_pace"],
            metadata={"interval_count": len(hard_intervals)},
        ),
        Evidence(
            id="pacing.pace_variability",
            category="pacing",
            title="Pace variability",
            value=evaluation.pace_variability,
            unit="sec/km",
            confidence=0.88,
            severity="moderate",
            direction="negative" if evaluation.pace_variability is not None and evaluation.pace_variability > 5 else "neutral",
            supporting_metrics=["pace_variability"],
            metadata={"interval_count": len(hard_intervals)},
        ),
        Evidence(
            id="pacing.pace_fade",
            category="pacing",
            title="Pace fade",
            value=pace_fade,
            unit="sec/km",
            confidence=0.94,
            severity="moderate",
            direction="negative",
            supporting_metrics=["average_interval_pace", "fastest_interval", "slowest_interval"],
            metadata={"first_pace": first_pace, "last_pace": last_pace},
        ),
        Evidence(
            id="pacing.fastest_interval",
            category="pacing",
            title="Fastest interval",
            value=fastest_interval.avg_pace if fastest_interval is not None else None,
            unit="sec/km",
            confidence=0.9,
            severity="low",
            direction="neutral",
            supporting_metrics=["fastest_interval"],
            metadata={"rep_number": fastest_interval.rep_number if fastest_interval is not None else None},
        ),
        Evidence(
            id="pacing.slowest_interval",
            category="pacing",
            title="Slowest interval",
            value=slowest_interval.avg_pace if slowest_interval is not None else None,
            unit="sec/km",
            confidence=0.9,
            severity="low",
            direction="negative",
            supporting_metrics=["slowest_interval"],
            metadata={"rep_number": slowest_interval.rep_number if slowest_interval is not None else None},
        ),
    ]


def build_heart_rate_evidence(evaluation: "WorkoutEvaluation") -> list[Evidence]:
    hard_intervals = _intervals_for(evaluation, "Interval")
    hr_values = [interval.avg_hr for interval in hard_intervals if interval.avg_hr is not None]
    first_hr = hr_values[0] if hr_values else None
    last_hr = hr_values[-1] if hr_values else None
    hr_drift = round(abs(last_hr - first_hr), 2) if first_hr is not None and last_hr is not None else None
    average_interval_hr = round(sum(hr_values) / len(hr_values), 2) if hr_values else None
    recovery_intervals = _intervals_for(evaluation, "Recovery")
    recovery_hr_values = [interval.avg_hr for interval in recovery_intervals if interval.avg_hr is not None]
    average_recovery_hr = round(sum(recovery_hr_values) / len(recovery_hr_values), 2) if recovery_hr_values else None
    peak_hr = max((interval.avg_hr for interval in hard_intervals if interval.avg_hr is not None), default=None)

    return [
        Evidence(
            id="heart_rate.hr_drift",
            category="heart_rate",
            title="HR drift",
            value=evaluation.heart_rate_drift if evaluation.heart_rate_drift is not None else hr_drift,
            unit="bpm",
            confidence=0.92,
            severity="moderate",
            direction="negative" if evaluation.heart_rate_drift is not None and evaluation.heart_rate_drift > 5 else "neutral",
            supporting_metrics=["heart_rate_drift"],
            metadata={"first_hr": first_hr, "last_hr": last_hr},
        ),
        Evidence(
            id="heart_rate.average_interval_hr",
            category="heart_rate",
            title="Average interval HR",
            value=average_interval_hr,
            unit="bpm",
            confidence=0.9,
            severity="low",
            direction="neutral",
            supporting_metrics=["average_interval_hr"],
            metadata={"interval_count": len(hard_intervals)},
        ),
        Evidence(
            id="heart_rate.average_recovery_hr",
            category="heart_rate",
            title="Average recovery HR",
            value=average_recovery_hr,
            unit="bpm",
            confidence=0.88,
            severity="low",
            direction="neutral",
            supporting_metrics=["average_recovery_hr"],
            metadata={"recovery_count": len(recovery_intervals)},
        ),
        Evidence(
            id="heart_rate.peak_hr",
            category="heart_rate",
            title="Peak HR",
            value=peak_hr,
            unit="bpm",
            confidence=0.9,
            severity="moderate",
            direction="negative",
            supporting_metrics=["strongest_interval"],
            metadata={"peak_hr_interval": max((interval.rep_number for interval in hard_intervals if interval.avg_hr is not None), default=None, key=lambda rep: next((interval.avg_hr for interval in hard_intervals if interval.rep_number == rep), -1))},
        ),
    ]


def build_cadence_evidence(evaluation: "WorkoutEvaluation") -> list[Evidence]:
    hard_intervals = _intervals_for(evaluation, "Interval")
    cadence_values = [interval.avg_cadence for interval in hard_intervals if interval.avg_cadence is not None]
    first_cadence = cadence_values[0] if cadence_values else None
    last_cadence = cadence_values[-1] if cadence_values else None
    cadence_fade = round(abs(last_cadence - first_cadence), 2) if first_cadence is not None and last_cadence is not None else None
    average_cadence = round(sum(cadence_values) / len(cadence_values), 2) if cadence_values else None

    return [
        Evidence(
            id="cadence.cadence_variability",
            category="cadence",
            title="Cadence variability",
            value=evaluation.cadence_variability,
            unit="spm",
            confidence=0.87,
            severity="moderate",
            direction="negative" if evaluation.cadence_variability is not None and evaluation.cadence_variability > 2 else "neutral",
            supporting_metrics=["cadence_variability"],
            metadata={"interval_count": len(hard_intervals)},
        ),
        Evidence(
            id="cadence.average_cadence",
            category="cadence",
            title="Average cadence",
            value=average_cadence,
            unit="spm",
            confidence=0.86,
            severity="low",
            direction="neutral",
            supporting_metrics=["average_cadence"],
            metadata={"interval_count": len(hard_intervals)},
        ),
        Evidence(
            id="cadence.cadence_fade",
            category="cadence",
            title="Cadence fade",
            value=cadence_fade,
            unit="spm",
            confidence=0.83,
            severity="low",
            direction="negative" if cadence_fade is not None and cadence_fade > 0 else "neutral",
            supporting_metrics=["cadence_variability"],
            metadata={"first_cadence": first_cadence, "last_cadence": last_cadence},
        ),
    ]


def build_recovery_evidence(evaluation: "WorkoutEvaluation") -> list[Evidence]:
    recovery_intervals = _intervals_for(evaluation, "Recovery")
    recovery_pace_values = [interval.avg_pace for interval in recovery_intervals if interval.avg_pace is not None]
    recovery_hr_values = [interval.avg_hr for interval in recovery_intervals if interval.avg_hr is not None]
    average_recovery_pace = round(sum(recovery_pace_values) / len(recovery_pace_values), 2) if recovery_pace_values else evaluation.average_recovery_pace
    average_recovery_hr = round(sum(recovery_hr_values) / len(recovery_hr_values), 2) if recovery_hr_values else None
    recovery_consistency = evaluation.recovery_pace_variability

    return [
        Evidence(
            id="recovery.average_recovery_pace",
            category="recovery",
            title="Average recovery pace",
            value=average_recovery_pace,
            unit="sec/km",
            confidence=0.87,
            severity="moderate",
            direction="neutral",
            supporting_metrics=["average_recovery_pace"],
            metadata={"recovery_count": len(recovery_intervals)},
        ),
        Evidence(
            id="recovery.average_recovery_hr",
            category="recovery",
            title="Average recovery HR",
            value=average_recovery_hr,
            unit="bpm",
            confidence=0.86,
            severity="low",
            direction="neutral",
            supporting_metrics=["average_recovery_hr"],
            metadata={"recovery_count": len(recovery_intervals)},
        ),
        Evidence(
            id="recovery.recovery_consistency",
            category="recovery",
            title="Recovery consistency",
            value=recovery_consistency,
            unit="sec/km",
            confidence=0.85,
            severity="moderate",
            direction="negative" if recovery_consistency is not None and recovery_consistency > 4 else "neutral",
            supporting_metrics=["recovery_pace_variability"],
            metadata={"recovery_count": len(recovery_intervals)},
        ),
    ]


def build_completion_evidence(evaluation: "WorkoutEvaluation") -> list[Evidence]:
    hard_intervals = _intervals_for(evaluation, "Interval")
    completed_intervals = float(len(hard_intervals))
    missed_intervals = 0.0
    if evaluation.completion_percentage < 100.0:
        missed_intervals = max(0.0, float(len(hard_intervals)) - float(completed_intervals))

    return [
        Evidence(
            id="completion.workout_completed",
            category="completion",
            title="Workout completed",
            value=1.0 if evaluation.completion_percentage >= 100.0 else 0.0,
            unit="bool",
            confidence=0.99,
            severity="low",
            direction="positive" if evaluation.completion_percentage >= 100.0 else "negative",
            supporting_metrics=["completion_percentage"],
            metadata={"completion_percentage": evaluation.completion_percentage},
        ),
        Evidence(
            id="completion.completed_intervals",
            category="completion",
            title="Completed intervals",
            value=completed_intervals,
            unit="count",
            confidence=0.97,
            severity="low",
            direction="positive",
            supporting_metrics=["completion_percentage"],
            metadata={"interval_count": len(hard_intervals)},
        ),
        Evidence(
            id="completion.missed_intervals",
            category="completion",
            title="Missed intervals",
            value=missed_intervals,
            unit="count",
            confidence=0.97,
            severity="moderate",
            direction="negative" if missed_intervals > 0 else "neutral",
            supporting_metrics=["completion_percentage"],
            metadata={"interval_count": len(hard_intervals)},
        ),
    ]
