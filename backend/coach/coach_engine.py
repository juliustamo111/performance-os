"""Deterministic coach engine for converting workout evaluation into coaching analysis."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from backend.coach.coach_analysis import CoachAnalysis
from backend.coach.finding import Finding
from backend.coach.recommendation_engine import RecommendationEngine
from backend.coach.workout_score import WorkoutScoreCalculator
from backend.models.activity import Sport
from backend.reasoning.builder import EvidenceBuilder

if TYPE_CHECKING:
    from backend.analysis.workout_evaluator import WorkoutEvaluation
    from backend.models.activity import ExecutedInterval


class CoachEngine:
    """Build deterministic coaching insights from a workout evaluation."""

    def __init__(self) -> None:
        self._score_calculator = WorkoutScoreCalculator()
        self._recommendation_engine = RecommendationEngine()
        self._evidence_builder = EvidenceBuilder()

    def analyze(self, workout_evaluation: "WorkoutEvaluation", athlete_context: dict[str, Any] | None = None) -> CoachAnalysis:
        evidence = self._evidence_builder.build(workout_evaluation)
        evidence_lookup = {item.id: item for item in evidence}

        completion_percentage = self._evidence_value(
            evidence_lookup,
            "completion.workout_completed",
            workout_evaluation.completion_percentage,
            transform=lambda value: 100.0 if value >= 1.0 else 0.0,
        )
        pace_variability = self._evidence_value(evidence_lookup, "pacing.pace_variability", workout_evaluation.pace_variability)
        recovery_pace_variability = self._evidence_value(evidence_lookup, "recovery.recovery_consistency", workout_evaluation.recovery_pace_variability)
        heart_rate_drift = self._evidence_value(evidence_lookup, "heart_rate.hr_drift", workout_evaluation.heart_rate_drift)
        cadence_variability = self._evidence_value(evidence_lookup, "cadence.cadence_variability", workout_evaluation.cadence_variability)

        score = self._score_calculator.calculate(
            completion_percentage=completion_percentage,
            pace_variability=pace_variability,
            recovery_pace_variability=recovery_pace_variability,
            heart_rate_drift=heart_rate_drift,
            cadence_variability=cadence_variability,
        )

        findings = self._build_findings(workout_evaluation, athlete_context, evidence_lookup)
        positives = [finding.description for finding in findings if finding.severity == "positive"]
        concerns = [finding.description for finding in findings if finding.severity == "warning"]
        recommendation = self._recommendation_engine.generate(workout_evaluation, athlete_context)

        summary_metrics = {
            "evidence_count": len(evidence),
            "completion_percentage": round(completion_percentage, 2),
            "average_hard_pace": self._evidence_value(evidence_lookup, "pacing.average_pace", workout_evaluation.average_interval_pace),
            "pace_fade": self._evidence_value(evidence_lookup, "pacing.pace_fade", workout_evaluation.heart_rate_drift),
            "recovery_pace": self._evidence_value(evidence_lookup, "recovery.average_recovery_pace", workout_evaluation.average_recovery_pace),
            "recovery_hr": self._evidence_value(evidence_lookup, "heart_rate.average_recovery_hr", workout_evaluation.heart_rate_drift),
            "cadence_variability": cadence_variability,
            "fatigue_onset": heart_rate_drift,
            "best_interval": workout_evaluation.fastest_interval,
            "weakest_interval": workout_evaluation.weakest_interval,
        }

        return CoachAnalysis(
            workout_score=score.score,
            execution_rating=score.rating,
            positives=positives,
            concerns=concerns,
            recommendations=[recommendation],
            findings=findings,
            summary_metrics=summary_metrics,
            athlete_context=athlete_context,
        )

    def _build_findings(self, workout_evaluation: "WorkoutEvaluation", athlete_context: dict[str, Any] | None = None, evidence_lookup: dict[str, Any] | None = None) -> list[Finding]:
        findings: list[Finding] = []
        findings.append(self._build_execution_finding(workout_evaluation, evidence_lookup))
        findings.append(self._build_pacing_finding(workout_evaluation, evidence_lookup))
        findings.append(self._build_fatigue_finding(workout_evaluation, evidence_lookup))
        findings.append(self._build_recovery_finding(workout_evaluation, evidence_lookup))
        findings.append(self._build_consistency_finding(workout_evaluation, evidence_lookup))
        findings.append(self._build_best_and_weakest_finding(workout_evaluation, evidence_lookup))
        _ = athlete_context
        return findings

    def _build_execution_finding(self, workout_evaluation: "WorkoutEvaluation", evidence_lookup: dict[str, Any] | None = None) -> Finding:
        completion_percentage = self._evidence_value(
            evidence_lookup,
            "completion.workout_completed",
            workout_evaluation.completion_percentage,
            transform=lambda value: 100.0 if value >= 1.0 else 0.0,
        )
        if completion_percentage >= 100.0:
            return Finding(
                severity="positive",
                category="execution",
                title="You completed the full workout plan.",
                description="You finished every prescribed rep and kept the session productive from start to finish, which matters more than one or two slightly imperfect efforts.",
                confidence=90,
                evidence="completion_percentage=100",
            )
        return Finding(
            severity="warning",
            category="execution",
            title="The session fell short of the prescribed workload.",
            description="You didn’t finish the planned volume, so the workout was less useful for building the intended fitness stimulus than it could have been.",
            confidence=85,
            evidence=f"completion_percentage={completion_percentage:.1f}",
        )

    def _build_pacing_finding(self, workout_evaluation: "WorkoutEvaluation", evidence_lookup: dict[str, Any] | None = None) -> Finding:
        if workout_evaluation.sport == Sport.RIDE:
            metrics = workout_evaluation.sport_metrics or {}
            power_fade = metrics.get("power_fade")
            if power_fade is not None and power_fade >= 20:
                return Finding("warning", "pacing", "Significant power fade in the final repetitions.", "Power dropped materially late in the session, suggesting fatigue or pacing drift.", confidence=80, evidence=f"power_fade={power_fade}")
            if metrics.get("average_power") is not None:
                return Finding("positive", "pacing", "Excellent power consistency.", "Power output stayed smooth across the interval sequence.", confidence=78, evidence=f"average_power={metrics.get('average_power')}")

        intervals = self._hard_intervals(workout_evaluation)
        variability = self._evidence_value(evidence_lookup, "pacing.pace_variability", workout_evaluation.pace_variability)
        if not intervals:
            if variability is None:
                return Finding("neutral", "pacing", "Pacing pattern could not be assessed.", "Insufficient pace data to classify pacing strategy.", confidence=40)
            if variability <= 3.0:
                return Finding("positive", "pacing", "Even pacing.", "Intervals were executed with highly consistent pace from start to finish.", confidence=80, evidence=f"pace_variability={variability}")
            if variability <= 8.0:
                return Finding("neutral", "pacing", "Started conservatively.", "The workout began somewhat conservatively and then settled into a steadier rhythm.", confidence=70, evidence=f"pace_variability={variability}")
            return Finding("warning", "pacing", "Positive split or significant pace fade.", "The workout drifted noticeably slower over the later repetitions.", confidence=78, evidence=f"pace_variability={variability}")

        pace_values = [interval.avg_pace for interval in intervals if interval.avg_pace is not None]
        if not pace_values:
            return Finding("neutral", "pacing", "Pacing pattern could not be assessed.", "The interval sequence did not contain pace data.", confidence=42)

        first_pace = pace_values[0]
        last_pace = pace_values[-1]
        slowest_interval = max(intervals, key=lambda item: item.avg_pace or float("-inf"))
        slowest_label = slowest_interval.rep_number or "unknown"

        if variability is not None and variability <= 3.0:
            return Finding("positive", "pacing", "Your pacing stayed steady.", "You kept your rhythm controlled from the opening reps through the final efforts, which is exactly what you want in a quality interval session.", confidence=80, evidence=f"pace_variability={variability}")

        if last_pace - first_pace >= 10.0:
            return Finding(
                "warning",
                "pacing",
                "You gradually lost pace late in the session.",
                f"The later reps felt noticeably harder than the early ones, and Rep {slowest_label} became your weakest rep when pace and fatigue started to work against you.",
                confidence=78,
                evidence=f"pace_variability={variability}, slowest_rep={slowest_label}",
            )

        if variability is not None and variability <= 8.0:
            return Finding("neutral", "pacing", "You started a little conservatively.", "The first repetitions were a touch more controlled than the later ones, so the workout became more demanding as it progressed.", confidence=70, evidence=f"pace_variability={variability}")

        return Finding("warning", "pacing", "Your pacing drifted under fatigue.", "The session stayed productive, but your rhythm became less controlled as the workout wore on.", confidence=78, evidence=f"pace_variability={variability}")

    def _build_fatigue_finding(self, workout_evaluation: "WorkoutEvaluation", evidence_lookup: dict[str, Any] | None = None) -> Finding:
        intervals = self._hard_intervals(workout_evaluation)
        drift = self._evidence_value(evidence_lookup, "heart_rate.hr_drift", workout_evaluation.heart_rate_drift)
        if not intervals:
            if drift is None:
                return Finding("neutral", "fatigue", "Fatigue profile could not be assessed.", "Heart-rate data was insufficient to classify fatigue development.", confidence=35)
            if drift <= 3.0:
                return Finding("positive", "fatigue", "Minimal fatigue response.", "The athlete maintained a stable physiological response throughout the session.", confidence=75, evidence=f"heart_rate_drift={drift}")
            if drift <= 5.0:
                return Finding("neutral", "fatigue", "Gradual fade.", "Fatigue became evident gradually as the workout progressed.", confidence=80, evidence=f"heart_rate_drift={drift}")
            return Finding("warning", "fatigue", "Pronounced fatigue response.", "Fatigue became materially more apparent as the workout progressed.", confidence=82, evidence=f"heart_rate_drift={drift}")

        hr_values = [interval.avg_hr for interval in intervals if interval.avg_hr is not None]
        if not hr_values:
            if drift is None:
                return Finding("neutral", "fatigue", "Fatigue profile could not be assessed.", "Heart-rate data was insufficient to classify fatigue development.", confidence=35)
            return Finding("neutral", "fatigue", "Fatigue profile could not be assessed.", "The rep-level data did not include heart-rate values.", confidence=40, evidence=f"heart_rate_drift={drift}")

        first_hr = hr_values[0]
        last_hr = hr_values[-1]
        highest_hr_interval = max(intervals, key=lambda item: item.avg_hr or float("-inf"))
        highest_hr_label = highest_hr_interval.rep_number or "unknown"

        if drift is not None and drift <= 3.0:
            return Finding("positive", "fatigue", "Your effort stayed controlled.", "Your heart rate stayed remarkably stable, which suggests you paced the session well and didn’t let fatigue take over too early.", confidence=75, evidence=f"heart_rate_drift={drift}")
        if drift is not None and drift <= 5.0:
            return Finding(
                "neutral",
                "fatigue",
                "Fatigue started to build late in the workout.",
                f"The session still felt sustainable at first, but Rep {highest_hr_label} pushed your body into a more demanding zone as the workout wore on.",
                confidence=80,
                evidence=f"heart_rate_drift={drift}, max_hr_rep={highest_hr_label}",
            )
        if drift is not None and drift <= 8.0:
            return Finding(
                "warning",
                "fatigue",
                "The workload became more demanding than the early reps suggested.",
                f"Your heart rate climbed meaningfully through the session, so the later efforts likely felt heavier than your pacing alone would suggest.",
                confidence=82,
                evidence=f"heart_rate_drift={drift}, max_hr_rep={highest_hr_label}",
            )
        return Finding(
            "warning",
            "fatigue",
            "Fatigue clearly shaped the second half of the workout.",
            f"The later efforts came with a much higher physiological cost, and your heart rate rose enough that your body was no longer holding the same rhythm it started with.",
            confidence=82,
            evidence=f"heart_rate_drift={drift}, max_hr_rep={highest_hr_label}",
        )

    def _build_recovery_finding(self, workout_evaluation: "WorkoutEvaluation", evidence_lookup: dict[str, Any] | None = None) -> Finding:
        if workout_evaluation.sport == Sport.RIDE:
            metrics = workout_evaluation.sport_metrics or {}
            recovery_power = metrics.get("recovery_power")
            recovery_hr = metrics.get("recovery_hr")
            if recovery_power is not None and recovery_power >= 180:
                return Finding("warning", "recovery", "Recovery power remained too high.", "The recovery intervals were not easing enough to let power settle before the next effort.", confidence=78, evidence=f"recovery_power={recovery_power}")
            if recovery_hr is not None:
                return Finding("positive", "recovery", "Strong recovery between efforts.", "The athlete recovered well enough to maintain controlled power and heart rate between reps.", confidence=76, evidence=f"recovery_hr={recovery_hr}")

        recovery_intervals = [interval for interval in workout_evaluation.intervals if interval.type.lower() == "recovery"]
        recovery_pace_var = self._evidence_value(evidence_lookup, "recovery.recovery_consistency", workout_evaluation.recovery_pace_variability)
        drift = self._evidence_value(evidence_lookup, "heart_rate.hr_drift", workout_evaluation.heart_rate_drift)
        if not recovery_intervals:
            if recovery_pace_var is None:
                return Finding("neutral", "recovery", "Recovery quality could not be assessed.", "Recovery interval data was not sufficient to judge recovery quality.", confidence=40)
            if recovery_pace_var <= 4.0 and (drift is None or drift <= 5.0):
                return Finding("positive", "recovery", "Recoveries were efficient.", "Recovery pace and heart-rate response stayed controlled before the next rep.", confidence=78, evidence=f"recovery_pace_variability={recovery_pace_var}, heart_rate_drift={drift}")
            return Finding("warning", "recovery", "Recoveries were incomplete.", "The athlete appeared to recover less effectively between efforts, especially late in the workout.", confidence=76, evidence=f"recovery_pace_variability={recovery_pace_var}, heart_rate_drift={drift}")
        if recovery_pace_var is None:
            return Finding("neutral", "recovery", "Recovery quality could not be assessed.", "Recovery interval data was not sufficient to judge recovery quality.", confidence=40)
        if recovery_pace_var <= 4.0 and (drift is None or drift <= 5.0):
            return Finding("positive", "recovery", "Your recoveries stayed controlled.", "You came back to the next rep with enough calm to keep the session feeling purposeful rather than chaotic.", confidence=78, evidence=f"recovery_pace_variability={recovery_pace_var}, heart_rate_drift={drift}")
        return Finding("warning", "recovery", "Your recoveries were still too demanding.", "Your heart rate stayed relatively high between reps, so the next interval likely started before you were fully settled.", confidence=76, evidence=f"recovery_pace_variability={recovery_pace_var}, heart_rate_drift={drift}")

    def _build_consistency_finding(self, workout_evaluation: "WorkoutEvaluation", evidence_lookup: dict[str, Any] | None = None) -> Finding:
        if workout_evaluation.sport == Sport.RIDE:
            metrics = workout_evaluation.sport_metrics or {}
            cadence_var = metrics.get("cadence_variability")
            if cadence_var is not None and cadence_var <= 3.0:
                return Finding("positive", "mechanics", "Smooth cadence throughout intervals.", "Cadence stayed steadier than expected through the hard efforts.", confidence=78, evidence=f"cadence_variability={cadence_var}")
            if cadence_var is not None and cadence_var >= 6.0:
                return Finding("warning", "mechanics", "Cadence dropped under fatigue.", "Cadence variability rose as fatigue became more pronounced late in the session.", confidence=76, evidence=f"cadence_variability={cadence_var}")

        pace_var = self._evidence_value(evidence_lookup, "pacing.pace_variability", workout_evaluation.pace_variability) or 0.0
        cadence_var = self._evidence_value(evidence_lookup, "cadence.cadence_variability", workout_evaluation.cadence_variability) or 0.0
        if pace_var <= 3.0 and cadence_var <= 2.0:
            return Finding("positive", "mechanics", "Your rhythm stayed strong.", "Pace and cadence were both stable, which usually points to good movement quality and a well-controlled effort.", confidence=77, evidence=f"pace_variability={pace_var}, cadence_variability={cadence_var}")
        if pace_var <= 8.0 and cadence_var <= 4.0:
            return Finding("neutral", "mechanics", "Your mechanics stayed mostly intact.", "The workout was largely controlled, though a little more variability in cadence or pace would suggest form started to slip late.", confidence=72, evidence=f"pace_variability={pace_var}, cadence_variability={cadence_var}")
        return Finding("warning", "mechanics", "Your form started to unravel under fatigue.", "Cadence and pacing both drifted as the session progressed, so mechanics likely became less efficient in the final third.", confidence=75, evidence=f"pace_variability={pace_var}, cadence_variability={cadence_var}")

    def _build_best_and_weakest_finding(self, workout_evaluation: "WorkoutEvaluation", evidence_lookup: dict[str, Any] | None = None) -> Finding:
        best_interval = workout_evaluation.fastest_interval
        weakest_interval = workout_evaluation.weakest_interval
        if best_interval is None or weakest_interval is None:
            return Finding("neutral", "fatigue", "Best and weakest reps could not be determined.", "Insufficient interval metadata for a rep-level comparison.", confidence=40)
        best_label = best_interval.rep_number or "unknown"
        weakest_label = weakest_interval.rep_number or "unknown"
        best_pace = best_interval.avg_pace
        weakest_pace = weakest_interval.avg_pace
        pace_context = f" at {self._format_pace(best_pace)}" if best_pace is not None else ""
        weak_pace_context = f" at {self._format_pace(weakest_pace)}" if weakest_pace is not None else ""
        return Finding(
            severity="neutral",
            category="fatigue",
            title="Your best and weakest reps were clearly separated.",
            description=f"Rep {best_label} looked most controlled because it combined a strong pace{pace_context} with the clearest rhythm, while Rep {weakest_label} was the point where fatigue started to affect your execution{weak_pace_context}.",
            confidence=70,
            evidence=f"best_rep={best_label}, weakest_rep={weakest_label}",
        )

    def _evidence_value(self, evidence_lookup: dict[str, Any] | None, evidence_id: str, fallback: Any, transform: Any = None) -> Any:
        evidence = evidence_lookup.get(evidence_id) if evidence_lookup else None
        value = getattr(evidence, "value", None) if evidence is not None else None
        if value is None:
            return fallback
        if transform is not None:
            return transform(value)
        return value

    def _hard_intervals(self, workout_evaluation: "WorkoutEvaluation") -> list["ExecutedInterval"]:
        return [interval for interval in workout_evaluation.intervals if interval.type.lower() == "interval"]

    def _format_pace(self, pace_seconds_per_km: float | None) -> str:
        if pace_seconds_per_km is None:
            return "n/a"
        total_seconds = int(round(pace_seconds_per_km))
        minutes, seconds = divmod(total_seconds, 60)
        return f"{minutes}:{seconds:02d} min/km"
