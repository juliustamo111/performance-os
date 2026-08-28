"""Deterministic workout coaching insights for executed workouts."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from backend.analysis.interval_engine import IntervalEngine
from backend.analysis.workout_evaluator import WorkoutEvaluation, WorkoutEvaluator
from backend.models.activity import Activity, ExecutedInterval
from backend.parser.fit_parser import FitParser


@dataclass
class ExecutedSteps:
    """Container for the executed intervals used for coaching insights."""

    intervals: List[ExecutedInterval] = field(default_factory=list)


@dataclass
class WorkoutInsights:
    """Deterministic coaching insights for a workout."""

    summary: str
    strengths: List[str] = field(default_factory=list)
    weaknesses: List[str] = field(default_factory=list)
    observations: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)


class WorkoutInsightsEngine:
    """Build deterministic workout insights from evaluation and executed steps."""

    def build(self, activity: Activity, evaluation: WorkoutEvaluation, executed_steps: ExecutedSteps) -> WorkoutInsights:
        hard_intervals = [interval for interval in executed_steps.intervals if interval.type.lower() == "interval"]
        recovery_intervals = [interval for interval in executed_steps.intervals if interval.type.lower() == "recovery"]

        observations: List[str] = []
        strengths: List[str] = []
        weaknesses: List[str] = []
        recommendations: List[str] = []

        if evaluation.findings:
            observations.extend(evaluation.findings)

        if hard_intervals:
            first_four = hard_intervals[:4]
            last_four = hard_intervals[-4:]
            first_pace = self._average_interval_pace(first_four)
            last_pace = self._average_interval_pace(last_four)
            if first_pace is not None and last_pace is not None:
                pace_fade = int(round(last_pace - first_pace))
                if pace_fade > 0:
                    observations.append(f"Pace slowed by {pace_fade} sec/km over the session.")
                else:
                    observations.append("Pace remained stable over the session.")

            first_hr = self._average_hr(first_four)
            last_hr = self._average_hr(last_four)
            if first_hr is not None and last_hr is not None:
                hr_drift = int(round(last_hr - first_hr))
                if hr_drift > 0:
                    observations.append(f"Average HR increased by {hr_drift} bpm.")
                else:
                    observations.append("Average HR remained stable over the session.")

        fastest_interval = self._fastest_interval(hard_intervals)
        slowest_interval = self._slowest_interval(hard_intervals)
        if fastest_interval is not None:
            observations.append(f"Fastest interval: rep {fastest_interval.rep_number} at {self._format_pace(fastest_interval.avg_pace)}.")
        if slowest_interval is not None:
            observations.append(f"Slowest interval: rep {slowest_interval.rep_number} at {self._format_pace(slowest_interval.avg_pace)}.")

        best_interval = self._best_executed_interval(hard_intervals)
        if best_interval is not None:
            observations.append(
                f"Best executed interval: rep {best_interval.rep_number} with pace {self._format_pace(best_interval.avg_pace)} and HR {int(round(best_interval.avg_hr or 0))} bpm."
            )

        most_fatigued = self._most_fatigued_interval(hard_intervals)
        if most_fatigued is not None:
            observations.append(
                f"Most fatigued interval: rep {most_fatigued.rep_number} with HR {int(round(most_fatigued.avg_hr or 0))} bpm and pace {self._format_pace(most_fatigued.avg_pace)}."
            )

        if recovery_intervals:
            recovery_pace = self._average_interval_pace(recovery_intervals)
            recovery_hr = self._average_hr(recovery_intervals)
            if recovery_pace is not None:
                observations.append(f"Average recovery pace was {self._format_pace(recovery_pace)}.")
            if recovery_hr is not None:
                observations.append(f"Average recovery HR was {int(round(recovery_hr))} bpm.")

        summary = self._build_summary(activity, evaluation, hard_intervals, recovery_intervals)
        strengths = self._build_strengths(evaluation, hard_intervals, recovery_intervals)
        weaknesses = self._build_weaknesses(evaluation, hard_intervals, recovery_intervals)
        recommendations = self._build_recommendations(evaluation, hard_intervals, recovery_intervals)

        return WorkoutInsights(
            summary=summary,
            strengths=strengths,
            weaknesses=weaknesses,
            observations=observations,
            recommendations=recommendations,
        )

    def _build_summary(self, activity: Activity, evaluation: WorkoutEvaluation, hard_intervals: List[ExecutedInterval], recovery_intervals: List[ExecutedInterval]) -> str:
        completion = "completed all prescribed intervals successfully" if evaluation.completion_percentage >= 100.0 else "did not complete the full workout as planned"
        if hard_intervals:
            first_four = hard_intervals[:4]
            last_four = hard_intervals[-4:]
            first_pace = self._average_interval_pace(first_four)
            last_pace = self._average_interval_pace(last_four)
            pace_fade = int(round(last_pace - first_pace)) if first_pace is not None and last_pace is not None else 0
            recovery_text = self._format_pace(self._average_interval_pace(recovery_intervals)) if recovery_intervals else "controlled recovery"
            if pace_fade > 0:
                return (
                    f"You {completion}. Pace remained controlled early on, but the final quarter of the workout slowed by {pace_fade} sec/km while recovery stayed manageable at {recovery_text}."
                )
            return (
                f"You {completion}. Pace stayed consistent throughout the session, and recovery remained manageable at {recovery_text}."
            )
        return "The workout was executed with a clear structure and consistent pacing."

    def _build_strengths(self, evaluation: WorkoutEvaluation, hard_intervals: List[ExecutedInterval], recovery_intervals: List[ExecutedInterval]) -> List[str]:
        strengths: List[str] = []
        if evaluation.completion_percentage >= 100.0:
            strengths.append("Completed the full prescribed workout.")
        if evaluation.average_interval_pace is not None:
            strengths.append("Maintained a strong overall interval pace.")
        if recovery_intervals and self._average_interval_pace(recovery_intervals) is not None:
            strengths.append("Recovered steadily between hard efforts.")
        if hard_intervals:
            strengths.append("Stayed consistent across the hard efforts.")
        return strengths

    def _build_weaknesses(self, evaluation: WorkoutEvaluation, hard_intervals: List[ExecutedInterval], recovery_intervals: List[ExecutedInterval]) -> List[str]:
        weaknesses: List[str] = []
        if evaluation.average_interval_pace is not None and evaluation.average_interval_pace > 300.0:
            weaknesses.append("Interval pace was slower than the target range.")
        if hard_intervals and len(hard_intervals) >= 8:
            weaknesses.append("Pacing drifted later in the session.")
        if recovery_intervals and self._average_hr(recovery_intervals) is not None and self._average_hr(recovery_intervals) > 150.0:
            weaknesses.append("Recovery heart rate remained high.")
        if not weaknesses:
            weaknesses.append("No major weaknesses were detected.")
        return weaknesses

    def _build_recommendations(self, evaluation: WorkoutEvaluation, hard_intervals: List[ExecutedInterval], recovery_intervals: List[ExecutedInterval]) -> List[str]:
        recommendations: List[str] = []
        if evaluation.average_interval_pace is not None and evaluation.average_interval_pace > 300.0:
            recommendations.append("Hold the hard reps slightly faster to improve interval pace.")
        if hard_intervals and len(hard_intervals) >= 8:
            recommendations.append("Practice pacing the last quarter of the workout to reduce fade.")
        if recovery_intervals and self._average_hr(recovery_intervals) is not None and self._average_hr(recovery_intervals) > 150.0:
            recommendations.append("Use slightly easier recoveries to bring HR down before the next interval.")
        if not recommendations:
            recommendations.append("Maintain the current structure and keep the effort distribution even.")
        return recommendations

    def _fastest_interval(self, intervals: List[ExecutedInterval]) -> Optional[ExecutedInterval]:
        return min(intervals, key=lambda item: item.avg_pace or float("inf")) if intervals else None

    def _slowest_interval(self, intervals: List[ExecutedInterval]) -> Optional[ExecutedInterval]:
        return max(intervals, key=lambda item: item.avg_pace or float("-inf")) if intervals else None

    def _best_executed_interval(self, intervals: List[ExecutedInterval]) -> Optional[ExecutedInterval]:
        if not intervals:
            return None
        best = None
        best_score: Optional[float] = None
        for interval in intervals:
            pace = interval.avg_pace or float("inf")
            hr = interval.avg_hr or float("inf")
            cadence = interval.avg_cadence or 0.0
            score = (pace + hr * 0.5) - (cadence * 0.1)
            if best_score is None or score < best_score:
                best_score = score
                best = interval
        return best

    def _most_fatigued_interval(self, intervals: List[ExecutedInterval]) -> Optional[ExecutedInterval]:
        if not intervals:
            return None
        return max(
            intervals,
            key=lambda item: ((item.avg_hr or 0.0) * 10) - (item.avg_pace or 0.0),
        )

    def _average_interval_pace(self, intervals: List[ExecutedInterval]) -> Optional[float]:
        if not intervals:
            return None

        pace_values = [interval.avg_pace for interval in intervals if interval.avg_pace is not None]
        if pace_values:
            return round(sum(pace_values) / len(pace_values), 2)

        total_distance = sum(interval.distance or 0.0 for interval in intervals)
        total_duration = sum(interval.duration or 0.0 for interval in intervals)
        if total_distance <= 0 or total_duration <= 0:
            return None
        return round(total_duration / (total_distance / 1000.0), 2)

    def _average_hr(self, intervals: List[ExecutedInterval]) -> Optional[float]:
        values = [interval.avg_hr for interval in intervals if interval.avg_hr is not None]
        if not values:
            return None
        return round(sum(values) / len(values), 2)

    def _format_pace(self, pace_seconds_per_km: Optional[float]) -> str:
        if pace_seconds_per_km is None:
            return "n/a"
        total_seconds = int(round(pace_seconds_per_km))
        minutes, seconds = divmod(total_seconds, 60)
        return f"{minutes}:{seconds:02d} min/km"


def main(argv: Optional[List[str]] = None) -> int:
    """Run the workout insights engine from the CLI."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print("Error: expected exactly one FIT file path.", file=sys.stderr)
        return 1

    candidates = []
    raw_path = Path(argv[0]).expanduser()
    candidates.append(raw_path)
    if not raw_path.is_absolute():
        candidates.append(Path.cwd() / raw_path)
        candidates.append(Path.cwd() / "data" / raw_path)
        candidates.append(Path.cwd() / "data" / "test" / raw_path)
        candidates.append(Path(__file__).resolve().parents[2] / raw_path)
        candidates.append(Path(__file__).resolve().parents[2] / "data" / raw_path)
        candidates.append(Path(__file__).resolve().parents[2] / "data" / "test" / raw_path)

    fit_file = None
    for candidate in candidates:
        if candidate.exists():
            fit_file = candidate.resolve()
            break

    if fit_file is None:
        print(f"Error: file not found: {argv[0]}", file=sys.stderr)
        return 1

    activity = FitParser().parse(fit_file)
    intervals = IntervalEngine().execute(activity)
    evaluation = WorkoutEvaluator().evaluate(activity, intervals)
    insights = WorkoutInsightsEngine().build(activity, evaluation, ExecutedSteps(intervals))

    print("Workout Summary")
    print(insights.summary)
    print()
    print("Strengths")
    for item in insights.strengths:
        print(f"- {item}")
    print()
    print("Weaknesses")
    for item in insights.weaknesses:
        print(f"- {item}")
    print()
    print("Observations")
    for item in insights.observations:
        print(f"- {item}")
    print()
    print("Recommendations")
    for item in insights.recommendations:
        print(f"- {item}")

    return 0


if __name__ == "__main__":
    main()
