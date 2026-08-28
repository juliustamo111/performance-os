"""Main Athlete Intelligence Engine — orchestrate all athlete learning."""
from __future__ import annotations
import uuid
from datetime import datetime
from typing import List, Optional, Tuple
from backend.athlete.athlete_models import (
    AthleteProfile, WorkoutMetadata, WorkoutEvidence, NoveltyAssessment,
    AthletePattern, AthleteBaseline,
)
from backend.athlete.athlete_repository import AthleteRepository
from backend.athlete.baseline_engine import BaselineEngine
from backend.athlete.trend_engine import TrendEngine
from backend.models.activity import ExecutedInterval


class AthleteEngine:
    """Learn and track athlete performance patterns."""

    def __init__(self, athlete_id: str, db_path: str = "backend/data/athlete.db"):
        self.athlete_id = athlete_id
        self.repo = AthleteRepository(db_path)
        self.baseline_engine = BaselineEngine()
        self.trend_engine = TrendEngine()

    def ingest_workout(
        self,
        activity: any,  # Activity object from parser
        intervals: List[ExecutedInterval],
        evidence_items: List[any],  # EvidenceItem objects
    ) -> Tuple[AthleteProfile, List[AthletePattern]]:
        """Process a new workout and update athlete profile."""
        
        # Extract metadata from activity
        sport = getattr(activity, "sport", "running").lower()
        workout_type = self._infer_workout_type(activity, intervals)
        
        # Calculate workout metrics
        hard_intervals = [iv for iv in intervals if iv.type.lower() == "interval"]
        recovery_intervals = [iv for iv in intervals if iv.type.lower() == "recovery"]
        
        paces = [iv.avg_pace for iv in hard_intervals if iv.avg_pace is not None]
        hrs = [iv.avg_hr for iv in hard_intervals if iv.avg_hr is not None]
        recovery_hrs = [iv.avg_hr for iv in recovery_intervals if iv.avg_hr is not None]
        
        avg_hard_pace = sum(paces) / len(paces) if paces else None
        avg_hard_hr = sum(hrs) / len(hrs) if hrs else None
        pace_fade = (paces[-1] - paces[0]) if len(paces) > 1 else None
        recovery_hr_increase = (recovery_hrs[-1] - recovery_hrs[0]) if len(recovery_hrs) > 1 else None
        
        total_distance = getattr(activity, "total_distance", 0)
        total_elevation = sum(iv.elevation_gain or 0 for iv in hard_intervals)
        total_duration = getattr(activity, "total_duration", 0)
        
        completion_rate = len(hard_intervals) / max(1, getattr(activity, "planned_reps", len(hard_intervals)))
        
        # Create workout metadata
        workout_id = str(uuid.uuid4())
        workout = WorkoutMetadata(
            athlete_id=self.athlete_id,
            workout_id=workout_id,
            date=datetime.now(),
            sport=sport,
            workout_type=workout_type,
            objective=getattr(activity, "workout_objective", None),
            workout_name=getattr(activity, "workout_title", None),
            duration=total_duration,
            distance=total_distance,
            elevation_gain=total_elevation,
            completed_intervals=len(hard_intervals),
            planned_intervals=getattr(activity, "planned_reps", len(hard_intervals)),
            completion_rate=completion_rate,
            avg_hard_pace=avg_hard_pace,
            avg_hard_hr=avg_hard_hr,
            avg_cadence=sum(iv.avg_cadence for iv in hard_intervals if iv.avg_cadence is not None) / len([iv for iv in hard_intervals if iv.avg_cadence is not None]) if hard_intervals else None,
            recovery_hr_increase=recovery_hr_increase,
            pace_fade_total=pace_fade,
            stored_at=datetime.now(),
        )

        # Save workout
        self.repo.save_workout(self.athlete_id, workout)

        # Get all workouts for this athlete
        all_workouts = self.repo.get_workouts(self.athlete_id)

        # Calculate/update baselines
        baseline = self.baseline_engine.calculate_baseline(all_workouts, sport, workout_type)
        if baseline is None:
            # First workout of this type — create baseline from this one
            baseline = AthleteBaseline(
                athlete_id=self.athlete_id,
                workout_type=workout_type,
                sport=sport,
                avg_interval_pace=avg_hard_pace,
                avg_interval_hr=avg_hard_hr,
                pace_fade_total=pace_fade,
                recovery_hr_increase=recovery_hr_increase,
                sample_count=1,
                last_updated=datetime.now(),
            )
        else:
            baseline = self.baseline_engine.update_baseline(baseline, workout)

        self.repo.save_baseline(baseline)

        # Rank evidence items by novelty and athleterelevance
        ranked_evidence = self._rank_evidence(evidence_items, baseline, workout)

        # Save evidence with rankings
        for item in ranked_evidence:
            self.repo.save_evidence(item)

        # Detect trends
        trends = []
        for metric in ["pace_fade", "recovery_hr", "avg_pace", "completion_rate"]:
            trend = self.trend_engine.detect_trend(all_workouts, metric, sport, workout_type)
            if trend:
                trends.append(trend)

        # Detect tendencies (only if enough workouts)
        tendencies = []
        if len(all_workouts) >= 8:
            tendency_names = self.trend_engine.detect_tendency(all_workouts, sport, workout_type)
            tendencies = tendency_names

        # Build athlete profile
        profile = AthleteProfile(
            athlete_id=self.athlete_id,
            workout_count=len(all_workouts),
            last_workout_date=workout.date,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

        # Generate patterns for frontend
        patterns = self._generate_patterns(baseline, workout, all_workouts, sport, workout_type, tendencies)

        return profile, patterns

    def _infer_workout_type(self, activity: any, intervals: List[ExecutedInterval]) -> str:
        """Infer workout type from activity structure."""
        # Check for explicit type in activity
        if hasattr(activity, "workout_type"):
            return activity.workout_type.lower()

        # Infer from metrics
        hard = [iv for iv in intervals if iv.type.lower() == "interval"]
        if not hard:
            return "easy"

        avg_pace = sum(iv.avg_pace or 0 for iv in hard) / len(hard) if hard else None
        
        # Very rough heuristics — would be improved with workout goal metadata
        if avg_pace is None:
            return "interval_session"
        
        # Pace categories (in s/km) — rough for different zones
        if avg_pace < 200:  # under 3:20/km
            return "vo2"
        elif avg_pace < 240:  # 3:20-4:00/km
            return "threshold"
        else:
            return "easy"

    def _rank_evidence(self, evidence_items: List[any], baseline: AthleteBaseline, workout: WorkoutMetadata) -> List[WorkoutEvidence]:
        """Rank evidence by novelty and athlete relevance."""
        ranked = []

        for item in evidence_items:
            # Calculate novelty
            novelty = self._assess_novelty(item, baseline, workout)

            # Actionability (some evidence is more actionable than others)
            actionability = self._assess_actionability(item.title)

            # Athlete relevance (is this important for this athlete?)
            athlete_relevance = self._assess_athlete_relevance(item.title, workout)

            # Overall priority
            overall_priority = (novelty * 0.4 + actionability * 0.3 + athlete_relevance * 0.3)

            evidence_obj = WorkoutEvidence(
                athlete_id=self.athlete_id,
                workout_id=workout.workout_id,
                title=item.title,
                category=item.category,
                question=getattr(item, "question", None),
                observation=item.observation,
                pattern=item.pattern,
                evidence=item.evidence,
                interpretation=item.interpretation,
                why_this_matters=getattr(item, "why_this_matters", None),
                importance=item.importance,
                confidence=item.confidence,
                novelty=novelty,
                actionability=actionability,
                athlete_relevance=athlete_relevance,
                overall_priority=overall_priority,
                created_at=datetime.now(),
            )
            ranked.append(evidence_obj)

        return sorted(ranked, key=lambda x: x.overall_priority, reverse=True)

    def _assess_novelty(self, item: any, baseline: Optional[AthleteBaseline], workout: WorkoutMetadata) -> float:
        """How novel/different is this evidence compared to baseline?"""
        if baseline is None or baseline.sample_count < 2:
            return 0.5  # Insufficient baseline data

        # Items that are usually novel
        if any(x in item.title.lower() for x in ["unusual", "turning point", "most unusual"]):
            return 0.9
        
        if "strong finish" in item.title.lower():
            return 0.7

        if "recovery hr" in item.title.lower() and workout.recovery_hr_increase and baseline.recovery_hr_increase:
            diff = abs(workout.recovery_hr_increase - baseline.recovery_hr_increase)
            if diff > 5:
                return 0.8
            elif diff > 2:
                return 0.5

        if "pace fade" in item.title.lower() and workout.pace_fade_total and baseline.pace_fade_total:
            diff = abs(workout.pace_fade_total - baseline.pace_fade_total)
            if diff > 10:
                return 0.7

        return 0.3

    def _assess_actionability(self, title: str) -> float:
        """How actionable is this evidence for the athlete?"""
        actionable_keywords = ["consistency", "trend", "pattern", "efficiency", "finish"]
        less_actionable = ["unusual", "interesting", "most unusual"]
        
        title_lower = title.lower()
        
        if any(x in title_lower for x in less_actionable):
            return 0.3
        
        if any(x in title_lower for x in actionable_keywords):
            return 0.8
        
        return 0.5

    def _assess_athlete_relevance(self, title: str, workout: WorkoutMetadata) -> float:
        """How relevant is this to the athlete's development?"""
        # Workouts with lower completion get lower relevance for most evidence
        if workout.completion_rate < 0.7:
            return 0.4
        
        # Completion evidence is always relevant
        if "completion" in title.lower():
            return 0.9
        
        return 0.6

    def _generate_patterns(
        self,
        baseline: AthleteBaseline,
        workout: WorkoutMetadata,
        all_workouts: List[WorkoutMetadata],
        sport: str,
        workout_type: str,
        tendencies: List[str],
    ) -> List[AthletePattern]:
        """Generate athlete patterns for frontend display."""
        patterns: List[AthletePattern] = []

        # Only show patterns after sufficient history
        if len(all_workouts) < 3:
            return patterns

        # Pattern 1: Pace consistency comparison
        if baseline.avg_interval_pace and workout.avg_hard_pace:
            diff = workout.avg_hard_pace - baseline.avg_interval_pace
            if abs(diff) > 5:
                direction = "faster" if diff < 0 else "slower"
                patterns.append(AthletePattern(
                    athlete_id=self.athlete_id,
                    title=f"Pace today vs typical",
                    pattern_type="baseline_comparison",
                    metric="avg_pace",
                    athlete_value=workout.avg_hard_pace,
                    baseline_value=baseline.avg_interval_pace,
                    comparison_text=f"{abs(diff):.0f}s/km {direction} than your typical {workout_type} session",
                    workout_type_context=workout_type,
                    confidence=0.9,
                    is_positive=diff < 0,
                ))

        # Pattern 2: Tendencies
        for tendency in tendencies:
            patterns.append(AthletePattern(
                athlete_id=self.athlete_id,
                title=self._format_tendency(tendency),
                pattern_type="tendency",
                metric=tendency,
                athlete_value=0,
                baseline_value=None,
                comparison_text=self._format_tendency(tendency),
                workout_type_context=workout_type,
                confidence=0.75,
            ))

        return patterns

    def _format_tendency(self, tendency: str) -> str:
        """Format a tendency as human-readable text."""
        mapping = {
            "usually_starts_conservatively": "You usually start interval sessions conservatively",
            "usually_starts_aggressively": "You usually start interval sessions aggressively",
            "often_fades_late": "You often fade in the second half of workouts",
            "strong_finisher": "You're a strong finisher — maintain pace at the end",
        }
        return mapping.get(tendency, tendency)
