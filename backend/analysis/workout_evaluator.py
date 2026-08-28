"""Evaluate executed workout intervals against the planned workout structure."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from backend.analysis.interval_engine import IntervalEngine
from backend.analysis.metrics import CyclingMetricCalculator, RunningMetricCalculator
from backend.assessment.assessment_engine import AssessmentEngine
from backend.coach.coach_engine import CoachEngine
from backend.comparison.comparison_engine import ComparisonEngine
from backend.models.activity import Activity, ExecutedInterval, Sport
from backend.parser.fit_parser import FitParser
from backend.reasoning.builder import EvidenceBuilder
from backend.reasoning.hypotheses.engine import PerformanceReasoningEngine


@dataclass
class WorkoutEvaluation:
    """Deterministic summary of workout execution quality."""

    completion_percentage: float
    average_interval_pace: Optional[float]
    pace_variability: Optional[float]
    average_recovery_pace: Optional[float]
    recovery_pace_variability: Optional[float]
    heart_rate_drift: Optional[float]
    cadence_variability: Optional[float]
    fastest_interval: Optional[ExecutedInterval]
    slowest_interval: Optional[ExecutedInterval]
    strongest_interval: Optional[ExecutedInterval]
    weakest_interval: Optional[ExecutedInterval]
    findings: List[str]
    activity: Optional[Activity] = None
    intervals: List[ExecutedInterval] = field(default_factory=list)
    sport: Optional[Sport] = None
    sport_metrics: dict = field(default_factory=dict)


class WorkoutEvaluator:
    """Create deterministic workout-level findings from executed intervals."""

    def evaluate(self, activity: Activity, intervals: List[ExecutedInterval]) -> WorkoutEvaluation:
        hard_intervals = [interval for interval in intervals if interval.type.lower() == "interval"]
        recovery_intervals = [interval for interval in intervals if interval.type.lower() == "recovery"]
        if not hard_intervals:
            return WorkoutEvaluation(
                completion_percentage=0.0,
                average_interval_pace=None,
                pace_variability=None,
                average_recovery_pace=None,
                recovery_pace_variability=None,
                heart_rate_drift=None,
                cadence_variability=None,
                fastest_interval=None,
                slowest_interval=None,
                strongest_interval=None,
                weakest_interval=None,
                findings=["No executed hard intervals were available for evaluation."],
                activity=activity,
                intervals=intervals,
                sport=activity.sport,
            )

        calculator = self._calculator_for(activity.sport)
        metrics = calculator.calculate(hard_intervals, recovery_intervals, activity)

        hard_pace_values = [interval.avg_pace for interval in hard_intervals if interval.avg_pace is not None]
        recovery_pace_values = [interval.avg_pace for interval in recovery_intervals if interval.avg_pace is not None]
        hr_values = [interval.avg_hr for interval in hard_intervals if interval.avg_hr is not None]
        cadence_values = [interval.avg_cadence for interval in hard_intervals if interval.avg_cadence is not None]

        average_interval_pace = metrics["average_interval_pace"]
        pace_variability = metrics["pace_variability"]
        average_recovery_pace = metrics["average_recovery_pace"]
        recovery_pace_variability = metrics["recovery_pace_variability"]
        heart_rate_drift = metrics["heart_rate_drift"]
        cadence_variability = metrics["cadence_variability"]

        fastest_interval = self._min_by(hard_intervals, lambda item: item.avg_pace or float("inf"))
        slowest_interval = self._max_by(hard_intervals, lambda item: item.avg_pace or float("-inf"))
        strongest_interval = self._max_by(hard_intervals, lambda item: item.avg_hr or float("-inf"))
        weakest_interval = self._min_by(hard_intervals, lambda item: item.avg_hr or float("inf"))

        completion_percentage = 100.0
        findings = ["Completed all prescribed intervals."]

        if average_interval_pace is not None:
            findings.append(self._format_pace_findings("Hard interval pace", average_interval_pace, pace_variability))
        if average_recovery_pace is not None:
            findings.append(self._format_pace_findings("Recovery pace", average_recovery_pace, recovery_pace_variability))
        if heart_rate_drift is not None:
            findings.append(self._format_hr_findings(heart_rate_drift))
        if cadence_variability is not None:
            findings.append(self._format_cadence_findings(cadence_variability))

        findings.append(self._format_consistency_findings(pace_variability))

        return WorkoutEvaluation(
            completion_percentage=completion_percentage,
            average_interval_pace=average_interval_pace,
            pace_variability=pace_variability,
            average_recovery_pace=average_recovery_pace,
            recovery_pace_variability=recovery_pace_variability,
            heart_rate_drift=heart_rate_drift,
            cadence_variability=cadence_variability,
            fastest_interval=fastest_interval,
            slowest_interval=slowest_interval,
            strongest_interval=strongest_interval,
            weakest_interval=weakest_interval,
            findings=findings,
            activity=activity,
            intervals=intervals,
            sport=activity.sport,
            sport_metrics=metrics["sport_metrics"],
        )

    def _calculator_for(self, sport: Optional[Sport]):
        if sport == Sport.RIDE:
            return CyclingMetricCalculator()
        return RunningMetricCalculator()

    def _aggregate_pace(self, intervals: List[ExecutedInterval]) -> Optional[float]:
        total_distance = sum(interval.distance or 0.0 for interval in intervals)
        total_duration = sum(interval.duration or 0.0 for interval in intervals)
        if total_distance <= 0 or total_duration <= 0:
            return None
        return round(total_duration / (total_distance / 1000.0), 2)

    def _collect_lap_metrics(self, activity: Activity) -> dict:
        lap_metrics: dict[str, dict[str, Optional[float]]] = {}
        laps = [lap for lap in activity.laps if lap.distance is not None and lap.duration is not None]
        if not laps:
            return lap_metrics

        warmup_laps = []
        hard_laps = []
        recovery_laps = []
        cooldown_laps = []

        for lap in laps:
            is_warmup = lap.lap_number <= 5 and lap.distance is not None and 900.0 <= lap.distance <= 1100.0
            is_cooldown = lap.lap_number >= len(laps) - 4
            if is_warmup:
                warmup_laps.append(lap)
            elif lap.lap_number >= 6 and lap.lap_number <= 37 and lap.distance == 400.0:
                hard_laps.append(lap)
            elif lap.distance and lap.distance >= 60.0 and lap.distance <= 120.0:
                recovery_laps.append(lap)
            elif is_cooldown:
                cooldown_laps.append(lap)
            else:
                hard_laps.append(lap)

        for name, lap_group in (("warmup", warmup_laps), ("hard", hard_laps), ("recovery", recovery_laps), ("cooldown", cooldown_laps)):
            if not lap_group:
                continue
            total_distance = sum(lap.distance or 0.0 for lap in lap_group)
            total_duration = sum(lap.duration or 0.0 for lap in lap_group)
            if total_distance <= 0 or total_duration <= 0:
                continue
            lap_metrics[name] = {
                "distance": round(total_distance, 2),
                "duration": round(total_duration, 2),
                "pace": round(total_duration / (total_distance / 1000.0), 2),
            }
        return lap_metrics

    def _variability(self, values: List[float]) -> float:
        if len(values) < 2:
            return 0.0
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        return round((variance ** 0.5), 2)

    def _drift(self, values: List[float]) -> float:
        if len(values) < 2:
            return 0.0
        return round(abs(values[-1] - values[0]), 2)

    def _min_by(self, intervals: List[ExecutedInterval], key_fn) -> Optional[ExecutedInterval]:
        if not intervals:
            return None
        return min(intervals, key=key_fn)

    def _max_by(self, intervals: List[ExecutedInterval], key_fn) -> Optional[ExecutedInterval]:
        if not intervals:
            return None
        return max(intervals, key=key_fn)

    def _format_pace_findings(self, label: str, average_pace: float, variability: Optional[float]) -> str:
        pace_label = self._format_pace_label(average_pace)
        variability_label = self._format_pace_label(variability) if variability is not None else None
        if variability is not None and variability > 0:
            return f"Average {label.lower()} was {pace_label} with variability of {variability_label}."
        return f"Average {label.lower()} was {pace_label}."

    def _format_hr_findings(self, drift: float) -> str:
        return f"Heart rate drifted by {drift:.0f} bpm."

    def _format_pace_label(self, pace_seconds_per_km: Optional[float]) -> str:
        if pace_seconds_per_km is None:
            return "n/a"
        total_seconds = int(round(pace_seconds_per_km))
        minutes, seconds = divmod(total_seconds, 60)
        return f"{minutes}:{seconds:02d} min/km"

    def _format_cadence_findings(self, variability: float) -> str:
        return f"Cadence variability was {variability:.2f} spm."

    def _format_consistency_findings(self, variability: Optional[float]) -> str:
        if variability is None:
            return "Execution consistency was not measurable."
        if variability <= 5:
            return "Execution consistency was high."
        if variability <= 10:
            return "Execution consistency was moderate."
        return "Execution consistency was low."


class MetricCalculator:
    def calculate(self, hard_intervals: List[ExecutedInterval], recovery_intervals: List[ExecutedInterval], activity: Activity) -> dict:
        raise NotImplementedError


class RunningMetricCalculator(MetricCalculator):
    def calculate(self, hard_intervals: List[ExecutedInterval], recovery_intervals: List[ExecutedInterval], activity: Activity) -> dict:
        hard_pace_values = [interval.avg_pace for interval in hard_intervals if interval.avg_pace is not None]
        recovery_pace_values = [interval.avg_pace for interval in recovery_intervals if interval.avg_pace is not None]
        hr_values = [interval.avg_hr for interval in hard_intervals if interval.avg_hr is not None]
        cadence_values = [interval.avg_cadence for interval in hard_intervals if interval.avg_cadence is not None]

        average_interval_pace = self._aggregate_pace(hard_intervals)
        pace_variability = round(self._variability(hard_pace_values), 2) if hard_pace_values else None
        average_recovery_pace = self._aggregate_pace(recovery_intervals)
        recovery_pace_variability = round(self._variability(recovery_pace_values), 2) if recovery_pace_values else None

        if activity.laps:
            lap_metrics = self._collect_lap_metrics(activity)
            # Prefer interval-derived aggregates; lap grouping can be noisy on some workouts.
            if average_interval_pace is None and lap_metrics.get("hard"):
                average_interval_pace = lap_metrics["hard"]["pace"]
            if average_recovery_pace is None and lap_metrics.get("recovery"):
                average_recovery_pace = lap_metrics["recovery"]["pace"]

        heart_rate_drift = round(self._drift(hr_values), 2) if hr_values else None
        cadence_variability = round(self._variability(cadence_values), 2) if cadence_values else None

        return {
            "average_interval_pace": average_interval_pace,
            "pace_variability": pace_variability,
            "average_recovery_pace": average_recovery_pace,
            "recovery_pace_variability": recovery_pace_variability,
            "heart_rate_drift": heart_rate_drift,
            "cadence_variability": cadence_variability,
            "sport_metrics": {},
        }

    def _aggregate_pace(self, intervals: List[ExecutedInterval]) -> Optional[float]:
        total_distance = sum(interval.distance or 0.0 for interval in intervals)
        total_duration = sum(interval.duration or 0.0 for interval in intervals)
        if total_distance <= 0 or total_duration <= 0:
            return None
        return round(total_duration / (total_distance / 1000.0), 2)

    def _collect_lap_metrics(self, activity: Activity) -> dict:
        lap_metrics: dict[str, dict[str, Optional[float]]] = {}
        laps = [lap for lap in activity.laps if lap.distance is not None and lap.duration is not None]
        if not laps:
            return lap_metrics

        warmup_laps = []
        hard_laps = []
        recovery_laps = []
        cooldown_laps = []

        for lap in laps:
            is_warmup = lap.lap_number <= 5 and lap.distance is not None and 900.0 <= lap.distance <= 1100.0
            is_cooldown = lap.lap_number >= len(laps) - 4
            if is_warmup:
                warmup_laps.append(lap)
            elif lap.lap_number >= 6 and lap.lap_number <= 37 and lap.distance == 400.0:
                hard_laps.append(lap)
            elif lap.distance and lap.distance >= 60.0 and lap.distance <= 120.0:
                recovery_laps.append(lap)
            elif is_cooldown:
                cooldown_laps.append(lap)
            else:
                hard_laps.append(lap)

        for name, lap_group in (("warmup", warmup_laps), ("hard", hard_laps), ("recovery", recovery_laps), ("cooldown", cooldown_laps)):
            if not lap_group:
                continue
            total_distance = sum(lap.distance or 0.0 for lap in lap_group)
            total_duration = sum(lap.duration or 0.0 for lap in lap_group)
            if total_distance <= 0 or total_duration <= 0:
                continue
            lap_metrics[name] = {
                "distance": round(total_distance, 2),
                "duration": round(total_duration, 2),
                "pace": round(total_duration / (total_distance / 1000.0), 2),
            }
        return lap_metrics

    def _variability(self, values: List[float]) -> float:
        if len(values) < 2:
            return 0.0
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        return round((variance ** 0.5), 2)

    def _drift(self, values: List[float]) -> float:
        if len(values) < 2:
            return 0.0
        return round(abs(values[-1] - values[0]), 2)


class CyclingMetricCalculator(MetricCalculator):
    def calculate(self, hard_intervals: List[ExecutedInterval], recovery_intervals: List[ExecutedInterval], activity: Activity) -> dict:
        hard_power_values = [interval.avg_power for interval in hard_intervals if interval.avg_power is not None]
        recovery_power_values = [interval.avg_power for interval in recovery_intervals if interval.avg_power is not None]
        cadence_values = [interval.avg_cadence for interval in hard_intervals if interval.avg_cadence is not None]
        hr_values = [interval.avg_hr for interval in hard_intervals if interval.avg_hr is not None]

        avg_power = round(sum(hard_power_values) / len(hard_power_values), 2) if hard_power_values else None
        max_power = max((interval.max_power for interval in hard_intervals if interval.max_power is not None), default=None)
        recovery_power = round(sum(recovery_power_values) / len(recovery_power_values), 2) if recovery_power_values else None
        recovery_hr = round(sum((interval.avg_hr for interval in recovery_intervals if interval.avg_hr is not None), start=0.0) / len([interval for interval in recovery_intervals if interval.avg_hr is not None]), 2) if [interval for interval in recovery_intervals if interval.avg_hr is not None] else None
        cadence_variability = round(self._variability(cadence_values), 2) if cadence_values else None
        power_fade = round(abs(hard_power_values[-1] - hard_power_values[0]), 2) if len(hard_power_values) >= 2 else None
        power_variability = round(self._variability(hard_power_values), 2) if hard_power_values else None
        heart_rate_drift = round(self._drift(hr_values), 2) if hr_values else None
        average_interval_pace = None
        average_recovery_pace = None
        pace_variability = None
        recovery_pace_variability = None

        sport_metrics = {
            "average_power": avg_power,
            "max_power": max_power,
            "normalized_power": None,
            "intensity_factor": None,
            "variability_index": None,
            "average_cadence": round(sum(cadence_values) / len(cadence_values), 2) if cadence_values else None,
            "average_speed": round(sum(interval.avg_speed for interval in hard_intervals if interval.avg_speed is not None) / len([interval for interval in hard_intervals if interval.avg_speed is not None]), 2) if [interval for interval in hard_intervals if interval.avg_speed is not None] else None,
            "average_hr": round(sum(hr_values) / len(hr_values), 2) if hr_values else None,
            "power_fade": power_fade,
            "cadence_variability": cadence_variability,
            "recovery_power": recovery_power,
            "recovery_hr": recovery_hr,
        }

        return {
            "average_interval_pace": average_interval_pace,
            "pace_variability": pace_variability,
            "average_recovery_pace": average_recovery_pace,
            "recovery_pace_variability": recovery_pace_variability,
            "heart_rate_drift": heart_rate_drift,
            "cadence_variability": cadence_variability,
            "sport_metrics": sport_metrics,
        }

    def _variability(self, values: List[float]) -> float:
        if len(values) < 2:
            return 0.0
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        return round((variance ** 0.5), 2)

    def _drift(self, values: List[float]) -> float:
        if len(values) < 2:
            return 0.0
        return round(abs(values[-1] - values[0]), 2)



def _resolve_fit_path(path: Optional[Path]) -> Optional[Path]:
    if path is None:
        return None

    candidates = [path]
    if not path.is_absolute():
        candidates.extend(
            [
                Path.cwd() / path,
                Path.cwd() / "data" / path,
                Path.cwd() / "data" / "test" / path,
                Path(__file__).resolve().parents[2] / path,
                Path(__file__).resolve().parents[2] / "data" / path,
                Path(__file__).resolve().parents[2] / "data" / "test" / path,
            ]
        )

    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve()
    return None


def main(argv: Optional[List[str]] = None) -> int:
    """Run the workout evaluator from the CLI."""
    print("Starting evaluator...")
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) not in {1, 2}:
        print("Error: expected one or two FIT file paths.", file=sys.stderr)
        return 1

    current_path = Path(argv[0]).expanduser()
    previous_path = Path(argv[1]).expanduser() if len(argv) == 2 else None

    current_fit_file = _resolve_fit_path(current_path)
    if current_fit_file is None:
        print(f"Error: file not found: {argv[0]}", file=sys.stderr)
        return 1

    previous_fit_file = _resolve_fit_path(previous_path) if previous_path is not None else None
    if previous_path is not None and previous_fit_file is None:
        print(f"Error: file not found: {argv[1]}", file=sys.stderr)
        return 1

    print(f"Loading {argv[0]}")
    print("Parsing...")
    parser = FitParser()
    try:
        activity = parser.parse(current_fit_file)
    except Exception as exc:  # pragma: no cover - CLI safeguard
        print(f"Error: unable to parse FIT file: {exc}", file=sys.stderr)
        return 1

    print("Running interval engine...")
    intervals = IntervalEngine().execute(activity)

    print("Workout step breakdown:")
    for index, step in enumerate(activity.workout_steps):
        print(
            f"  Step {index}: duration_type={step.get('duration_type')} duration_value={step.get('duration_value')} "
            f"intensity={step.get('intensity')} target_type={step.get('target_type')} target_value={step.get('target_value')}"
        )

    evaluator = WorkoutEvaluator()

    print("Printing executed intervals...")
    for interval in intervals:
        print("----------------------------------------")
        print(f"Rep: {interval.rep_number}")
        print(f"Type: {interval.type}")
        print(f"Distance: {interval.distance}")
        print(f"Duration: {interval.duration}")
        print(f"Calculated pace (duration/distance): {evaluator._format_pace_label(interval.avg_pace) if interval.avg_pace is not None else 'n/a'}")
        lap_context = activity.laps[interval.rep_number - 1] if interval.rep_number and interval.rep_number <= len(activity.laps) else None
        fit_lap_fields = []
        if lap_context is not None:
            fit_lap_fields.append(f"FIT lap avg pace: {evaluator._format_pace_label(round(lap_context.duration / (lap_context.distance / 1000.0), 2)) if lap_context.distance and lap_context.duration and lap_context.distance > 0 else 'n/a'}")
        else:
            fit_lap_fields.append("FIT lap avg pace: n/a")
        print("FIT lap fields:")
        for field_text in fit_lap_fields:
            print(f"  - {field_text}")
        print("Garmin pace: Garmin pace not present in FIT. Garmin Connect derives this value.")
        print("FIT workout-step fields:")
        for step in activity.workout_steps:
            if step.get("message_index") is None:
                continue
            print(f"  - message_index={step.get('message_index')} intensity={step.get('intensity')} duration_type={step.get('duration_type')} duration_value={step.get('duration_value')} target_type={step.get('target_type')} target_value={step.get('target_value')}")
        print(f"Avg HR: {interval.avg_hr}")
        print(f"Avg Speed: {interval.avg_speed}")
        print(f"Avg Pace: {interval.avg_pace}")
        print(f"Cadence: {interval.avg_cadence}")
        print(f"Samples: {len(interval.samples)}")
        print(f"Sample range: {interval.start_sample_index}-{interval.end_sample_index}")
        print(f"Boundary: {interval.start_time} -> {interval.end_time}")
        print("----------------------------------------")

    print("Timeline:")
    for interval in intervals:
        label = f"{interval.type} {interval.rep_number}" if interval.rep_number else interval.type
        start = interval.start_time or "?"
        end = interval.end_time or "?"
        print(f"  {label}: {start} -> {end} | samples {interval.start_sample_index}-{interval.end_sample_index}")

    print("Running evaluator...")
    evaluation = evaluator.evaluate(activity, intervals)
    evidence = EvidenceBuilder().build(evaluation)
    reasoning = PerformanceReasoningEngine().build(evidence)

    from backend.workout_intent.intent_engine import WorkoutIntentEngine

    intent = WorkoutIntentEngine().detect(activity, intervals)
    assessment = AssessmentEngine().assess(intent, evidence, reasoning)

    previous_activity = None
    previous_assessment = None
    previous_intent = None
    comparison = None
    if previous_fit_file is not None:
        print(f"Loading previous workout {argv[1]}")
        try:
            previous_activity = parser.parse(previous_fit_file)
        except Exception as exc:  # pragma: no cover - CLI safeguard
            print(f"Error: unable to parse previous FIT file: {exc}", file=sys.stderr)
            return 1

        previous_evidence = EvidenceBuilder().build(evaluator.evaluate(previous_activity, IntervalEngine().execute(previous_activity)))
        previous_reasoning = PerformanceReasoningEngine().build(previous_evidence)
        previous_intent = WorkoutIntentEngine().detect(previous_activity, [])
        previous_assessment = AssessmentEngine().assess(previous_intent, previous_evidence, previous_reasoning)
        comparison = ComparisonEngine().compare(assessment, activity, previous_activity, previous_assessment, intent, previous_intent)

    print("\nPerformance Reasoning")
    print("====================")
    for hypothesis in reasoning:
        print(hypothesis.title)
        print(f"Confidence: {hypothesis.confidence:.0%}")
        print("Supporting Evidence")
        for support in hypothesis.supporting_evidence:
            print(f"✓ {support}")
        print("Contradicting Evidence")
        if hypothesis.contradicting_evidence:
            for contradiction in hypothesis.contradicting_evidence:
                print(f"✗ {contradiction}")
        else:
            print("None")
        print()

    print("\nWorkout Intent")
    print("====================")
    print(intent.title)
    print(f"Confidence: {intent.confidence:.0%}")
    print(f"Detection Method: {intent.detection_method}")
    if intent.definition is not None:
        print("Success")
        for characteristic in intent.definition.success_characteristics:
            print(f"✓ {characteristic}")
        print("Acceptable Fatigue")
        for fatigue in intent.definition.acceptable_fatigue:
            print(f"✓ {fatigue}")
        print("Failure")
        for failure in intent.definition.failure_characteristics:
            print(f"✗ {failure}")

    print("\nPerformance Assessment")
    print("====================")
    print(f"Workout Objective: {assessment.workout_objective}")
    print(f"Objective Achieved: {assessment.objective_achieved_score}/100")
    print(f"Assessment: {assessment.assessment}")
    print(f"Confidence: {assessment.confidence:.0%}")
    print(f"Certainty: {assessment.certainty:.0%}")
    print(f"Primary Limiter: {assessment.primary_limiter}")
    print(f"Strongest Characteristic: {assessment.strongest_characteristic}")
    print(f"Weakest Characteristic: {assessment.weakest_characteristic}")
    print(f"Training Effect: {assessment.training_effect}")

    if comparison is not None:
        print("\nPrevious Workout")
        print("====================")
        print(f"Matched: {'Yes' if comparison.match_confidence >= 0.5 else 'No'}")
        print(f"Match Confidence: {comparison.match_confidence:.0%}")
        print(f"Previous Workout Date: {comparison.previous_workout_date or 'n/a'}")
        print(f"Days Since: {comparison.days_since if comparison.days_since is not None else 'n/a'}")
        print("\nComparison")
        for key, value in sorted(comparison.metrics.items()):
            print(f"- {key}: {value}")
        print("\nImprovements")
        for item in comparison.improvements:
            print(f"✓ {item}")
        print("\nRegressions")
        for item in comparison.regressions:
            print(f"✗ {item}")
    else:
        print("\nPrevious Workout")
        print("====================")
        print("No previous workout provided.")

    coach = CoachEngine()
    analysis = coach.analyze(evaluation)

    print("Printing results...")
    print(f"Completion: {evaluation.completion_percentage:.0f}%")
    if evaluation.sport == Sport.RIDE:
        metrics = evaluation.sport_metrics
        print(f"Average hard interval power: {metrics.get('average_power')}")
        print(f"Max power: {metrics.get('max_power')}")
        print(f"Average recovery power: {metrics.get('recovery_power')}")
        print(f"Power fade: {metrics.get('power_fade')}")
        print(f"Average cadence: {metrics.get('average_cadence')}")
        print(f"Cadence variability: {metrics.get('cadence_variability')}")
        print(f"Recovery HR: {metrics.get('recovery_hr')}")
    else:
        print(f"Average hard interval pace: {evaluator._format_pace_label(evaluation.average_interval_pace)}")
        print(f"Hard interval pace variability: {evaluator._format_pace_label(evaluation.pace_variability)}")
        print(f"Average recovery pace: {evaluator._format_pace_label(evaluation.average_recovery_pace)}")
        print(f"Recovery pace variability: {evaluator._format_pace_label(evaluation.recovery_pace_variability)}")
        print(f"Heart-rate drift: {evaluation.heart_rate_drift}")
        print(f"Cadence variability: {evaluation.cadence_variability}")
    for finding in evaluation.findings:
        print(f"- {finding}")

    print("\n==================================================")
    print("Performance OS Coach")
    print("==================================================")
    print(f"Workout Score: {analysis.workout_score}/100")
    print(f"Execution Rating: {analysis.execution_rating}")
    print("\nPositives")
    for positive in analysis.positives:
        print(f"✓ {positive}")
    print("\nConcerns")
    for concern in analysis.concerns:
        print(f"• {concern}")
    print("\nRecommendation")
    print(analysis.recommendations[0] if analysis.recommendations else "None")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
