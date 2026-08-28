"""Application service for analyzing uploaded FIT files."""

from __future__ import annotations

from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Optional
from datetime import datetime

from backend.analysis.history_engine import (
    HistoryEngine,
    build_fingerprint_from_metrics,
    build_session,
)
from backend.analysis.observation_engine import Observation
from backend.analysis.running_core import (
    build_recent_training_context,
    build_top_findings,
    build_workout_structure,
    classify_pace_pattern,
    detect_fade_and_events,
    rank_similar_sessions,
    recommendation_from_findings,
    structure_to_dict,
)
from backend.analysis.interval_engine import IntervalEngine
from backend.analysis.relevance_engine import RelevanceEngine
from backend.analysis.workout_evaluator import WorkoutEvaluator
from backend.assessment.assessment_engine import AssessmentEngine
from backend.athlete.athlete_engine import AthleteEngine
from backend.athlete.athlete_models import AthleteIdentity, WorkoutInvestigation
from backend.athlete.athlete_repository import AthleteRepository
from backend.athlete.performance_lab import PerformanceLab
from backend.comparison.comparison_engine import ComparisonEngine
from backend.evidence_library.library import EvidenceLibrary
from backend.parser.fit_parser import FitParser
from backend.reasoning.builder import EvidenceBuilder
from backend.reasoning.hypotheses.engine import PerformanceReasoningEngine
from backend.workout_intent.intent_engine import WorkoutIntentEngine


class AnalyzeService:
    """Coordinate FIT parsing, interval reconstruction, evaluation, and coaching."""

    def analyze_upload(
        self,
        filename: str,
        contents: bytes,
        previous_filename: Optional[str] = None,
        previous_contents: Optional[bytes] = None,
        leg_feel: Optional[str] = None,
        satisfaction_rating: Optional[int] = None,
        athlete_id: str = "user-default",
    ) -> dict[str, Any]:

        current_activity, current_intervals, current_evaluation = self._analyze_activity(filename, contents)
        intent = WorkoutIntentEngine().detect(current_activity, current_intervals)
        planned_reps = self._planned_reps(current_activity)

        hard_intervals = [i for i in current_evaluation.intervals if i.type.lower() == "interval"]
        recovery_intervals = [i for i in current_evaluation.intervals if i.type.lower() == "recovery"]

        # Deterministic workout-understanding layer
        workout_structure = build_workout_structure(current_activity, current_evaluation.intervals)
        rep_paces = [r.pace_s_per_km for r in workout_structure.reps if r.pace_s_per_km is not None]
        rep_hrs = [r.hr_bpm for r in workout_structure.reps if r.hr_bpm is not None]
        pace_pattern = classify_pace_pattern(rep_paces) if rep_paces else classify_pace_pattern([])
        fade_result, events = detect_fade_and_events(workout_structure.reps)

        # Load historical sessions and rank comparables using deterministic similarity
        history = HistoryEngine(athlete_id)
        sport = str(getattr(getattr(current_activity, "sport", None), "value", "run")).lower()
        workout_type = workout_structure.workout_family
        workout_family = workout_structure.workout_family
        interval_dist = workout_structure.interval_distance_m
        interval_duration = workout_structure.interval_duration_s
        workout_fingerprint = build_fingerprint_from_metrics(
            sport=sport,
            workout_family=workout_family,
            interval_count=workout_structure.repetitions,
            interval_distance_m=interval_dist,
            interval_duration_s=interval_duration,
            duration_s=getattr(current_activity, "duration", None),
            recovery_hr_increase=None,
        )

        history_sessions = history.get_sessions(limit=250, sport="run")
        today_profile = {
            "workout_family": workout_structure.workout_family,
            "interval_distance_m": workout_structure.interval_distance_m,
            "interval_duration_s": workout_structure.interval_duration_s,
            "recovery_duration_s": workout_structure.recovery_duration_s,
            "repetitions": workout_structure.repetitions,
            "total_hard_work_duration_s": workout_structure.total_hard_work_duration_s,
            "total_duration_s": getattr(current_activity, "duration", None),
            "total_distance_m": getattr(current_activity, "distance", None),
            "avg_hr": (sum(rep_hrs) / len(rep_hrs)) if rep_hrs else None,
            "avg_hard_pace": (sum(rep_paces) / len(rep_paces)) if rep_paces else None,
            "elevation_gain_m": getattr(current_activity, "elevation_gain", None),
        }
        ranked_similar = rank_similar_sessions(today_profile, history_sessions, top_n=6)
        session_by_id = {s.session_id: s for s in history_sessions}
        similar_sessions = [session_by_id[item.session_id] for item in ranked_similar if item.session_id in session_by_id]

        if len(similar_sessions) >= 3:
            label = f"your last {min(len(similar_sessions), 6)} comparable {workout_family.replace('_', ' ')} sessions"
            baselines = history.compute_baselines(similar_sessions[:6], label)
        else:
            baselines = None

        recent_context = build_recent_training_context(
            reference_date=(current_activity.start_time.date() if current_activity.start_time else datetime.utcnow().date()),
            historical_sessions=history_sessions,
        )

        historical_avg = {
            "avg_hard_pace": (sum(s.avg_hard_pace for s in similar_sessions if s.avg_hard_pace is not None) / len([s for s in similar_sessions if s.avg_hard_pace is not None]))
            if any(s.avg_hard_pace is not None for s in similar_sessions)
            else None,
            "avg_hr": (sum(s.avg_hr for s in similar_sessions if s.avg_hr is not None) / len([s for s in similar_sessions if s.avg_hr is not None]))
            if any(s.avg_hr is not None for s in similar_sessions)
            else None,
            "avg_fade_point": sorted([float(s.fade_point) for s in similar_sessions if s.fade_point is not None])[len([s for s in similar_sessions if s.fade_point is not None]) // 2]
            if any(s.fade_point is not None for s in similar_sessions)
            else None,
            "avg_pace_spread": sorted([s.pace_spread for s in similar_sessions if s.pace_spread is not None])[len([s for s in similar_sessions if s.pace_spread is not None]) // 2]
            if any(s.pace_spread is not None for s in similar_sessions)
            else None,
        }

        top_findings = build_top_findings(
            structure=workout_structure,
            pace_pattern=pace_pattern,
            fade_result=fade_result,
            historical_avg=historical_avg,
            recent_context=recent_context,
        )

        all_observations = [
            Observation(
                title=f"Observation {idx + 1}",
                text=finding["text"],
                evidence=finding["evidence"],
                coach_note="",
                learn_more="",
                confidence=min(0.98, max(0.7, finding["importance"])),
                theme=finding["theme"],
                signal_count=1,
                unexpected=True,
                actionable=finding["theme"] in {"durability", "context", "efficiency"},
                flagged_reps=[fade_result.fade_point] if fade_result.fade_point else [],
            )
            for idx, finding in enumerate(top_findings)
        ]

        # Events are shown in their own section — do not include them in 'What Stood Out'
        relevance = RelevanceEngine()
        ranked_observations = relevance.rank(all_observations)
        verdict = relevance.generate_verdict(all_observations, ranked_observations)
        recommendation = recommendation_from_findings(top_findings)

        # Save session to history after analysis
        workout_title = self._format_workout_title(hard_intervals, intent)
        session = build_session(
            activity=current_activity,
            hard_intervals=hard_intervals,
            recovery_intervals=recovery_intervals,
            workout_title=workout_title,
            workout_type=workout_type,
            ranked_observations=ranked_observations,
            watch_for=recommendation,
            verdict_title=verdict.title,
            athlete_id=athlete_id,
            leg_feel=leg_feel,
            satisfaction_rating=satisfaction_rating,
            workout_family=workout_family,
            workout_fingerprint=workout_fingerprint,
            recovery_duration_s=workout_structure.recovery_duration_s,
            elevation_gain_m=getattr(current_activity, "elevation_gain", None),
            total_hard_work_duration_s=workout_structure.total_hard_work_duration_s,
            total_hard_work_distance_m=workout_structure.total_hard_work_distance_m,
            fade_classification=fade_result.classification,
            structured=structure_to_dict(workout_structure),
            derived={
                "pace_pattern": {"classification": pace_pattern.classification, "details": pace_pattern.details},
                "fade": {"classification": fade_result.classification, "fade_point": fade_result.fade_point, "details": fade_result.details},
                "events": events,
                "historical_avg": historical_avg,
            },
            context=recent_context,
            athlete_input={"leg_feel": leg_feel, "satisfaction_rating": satisfaction_rating},
            similarity_debug={
                "ranking": [
                    {
                        "session_id": item.session_id,
                        "workout_title": item.workout_title,
                        "date": item.date,
                        "workout_family": item.workout_family,
                        "similarity": item.similarity,
                        "reasons": item.reasons,
                    }
                    for item in ranked_similar
                ]
            },
        )
        if not history.session_exists_for_date(session.date, sport=session.sport):
            history.save_session(session)
        history_comparison = self._build_history_comparison(
            session=session,
            baselines=baselines,
            similar_sessions=similar_sessions,
            workout_family=workout_family,
        )

        # Legacy engines kept for athlete memory / comparison
        evidence = EvidenceBuilder().build(current_evaluation)
        reasoning = PerformanceReasoningEngine().build(evidence)
        assessment = AssessmentEngine().assess(intent, evidence, reasoning)
        workout_evidence = EvidenceLibrary().run(current_evaluation.intervals, planned_reps)
        athlete_engine = AthleteEngine(athlete_id)
        athlete_profile, athlete_patterns = athlete_engine.ingest_workout(
            current_activity, current_intervals, workout_evidence
        )

        comparison = None
        if previous_filename and previous_contents:
            previous_activity, _, previous_evaluation = self._analyze_activity(previous_filename, previous_contents)
            previous_evidence = EvidenceBuilder().build(previous_evaluation)
            previous_reasoning = PerformanceReasoningEngine().build(previous_evidence)
            previous_intent = WorkoutIntentEngine().detect(previous_activity, [])
            previous_assessment = AssessmentEngine().assess(previous_intent, previous_evidence, previous_reasoning)
            comparison = ComparisonEngine().compare(
                assessment, current_activity, previous_activity,
                previous_assessment, intent, previous_intent,
            )

        response = self._build_response(
            current_activity, current_evaluation, intent,
            ranked_observations, verdict, recommendation, comparison, athlete_patterns, history_comparison,
        )
        response["workout_structure"] = structure_to_dict(workout_structure)
        response["similar_workout_ranking"] = [
            {
                "workout_title": item.workout_title,
                "date": item.date,
                "workout_family": item.workout_family,
                "similarity": item.similarity,
                "reasons": item.reasons,
            }
            for item in ranked_similar
        ]
        response["pace_pattern"] = {"classification": pace_pattern.classification, "details": pace_pattern.details}
        response["fade"] = {"classification": fade_result.classification, "fade_point": fade_result.fade_point, "details": fade_result.details}
        response["events"] = events
        response["recent_training_context"] = recent_context
        # Include baselines summary in response for frontend context
        if baselines:
            response["history_context"] = {
                "session_count": baselines.session_count,
                "comparison_label": baselines.comparison_label,
            }
        if history_comparison:
            response["history_comparison"] = history_comparison
        response["headline"] = self._generate_headline(
            session=session,
            history_comparison=history_comparison,
            pace_pattern=pace_pattern,
            fade_result=fade_result,
            workout_structure=workout_structure,
        )
        return response

    def bulk_import_activities(self, files: list[tuple[str, bytes]], athlete_id: str = "user-default") -> dict[str, Any]:
        """Bulk import FIT history and build athlete intelligence baselines.

        Pipeline per file:
        1) Parse FIT
        2) Detect workout type
        3) Extract metrics
        4) Run Observation Engine
        5) Derive execution metrics
        6) Persist full historical record
        """
        athlete_engine = AthleteEngine(athlete_id)
        history = HistoryEngine(athlete_id)

        import_summary: dict[str, Any] = {
            "total_imported": 0,
            "import_errors": [],
            "workouts_by_type": {},
            "baselines_by_type": [],
            "athlete_overview": {},
        }

        parsed_items: list[dict[str, Any]] = []

        # First pass: parse all files and keep successful parses
        for filename, contents in files:
            try:
                activity, intervals, evaluation = self._analyze_activity(filename, contents)
                parsed_items.append({
                    "filename": filename,
                    "activity": activity,
                    "intervals": intervals,
                    "evaluation": evaluation,
                })
            except Exception as exc:
                import_summary["import_errors"].append({"filename": filename, "error": str(exc)})

        # Sort chronologically so baselines are built in training order
        parsed_items.sort(
            key=lambda x: x["activity"].start_time.isoformat() if getattr(x["activity"], "start_time", None) else ""
        )

        for item in parsed_items:
            activity = item["activity"]
            intervals = item["intervals"]
            evaluation = item["evaluation"]

            intent = WorkoutIntentEngine().detect(activity, intervals)
            hard_intervals = [i for i in evaluation.intervals if i.type.lower() == "interval"]
            recovery_intervals = [i for i in evaluation.intervals if i.type.lower() == "recovery"]

            structure = build_workout_structure(activity, evaluation.intervals)
            rep_paces = [r.pace_s_per_km for r in structure.reps if r.pace_s_per_km is not None]
            rep_hrs = [r.hr_bpm for r in structure.reps if r.hr_bpm is not None]
            pace_pattern = classify_pace_pattern(rep_paces) if rep_paces else classify_pace_pattern([])
            fade_result, events = detect_fade_and_events(structure.reps)

            sport = str(getattr(getattr(activity, "sport", None), "value", str(getattr(activity, "sport", "run")))).lower()
            workout_type = structure.workout_family
            workout_family = structure.workout_family
            interval_dist = structure.interval_distance_m
            interval_duration = structure.interval_duration_s
            workout_fingerprint = build_fingerprint_from_metrics(
                sport=sport,
                workout_family=workout_family,
                interval_count=structure.repetitions,
                interval_distance_m=interval_dist,
                interval_duration_s=interval_duration,
                duration_s=getattr(activity, "duration", None),
                recovery_hr_increase=None,
            )

            history_sessions = history.get_sessions(limit=250, sport="run")
            today_profile = {
                "workout_family": structure.workout_family,
                "interval_distance_m": structure.interval_distance_m,
                "interval_duration_s": structure.interval_duration_s,
                "recovery_duration_s": structure.recovery_duration_s,
                "repetitions": structure.repetitions,
                "total_hard_work_duration_s": structure.total_hard_work_duration_s,
                "total_duration_s": getattr(activity, "duration", None),
                "total_distance_m": getattr(activity, "distance", None),
                "avg_hr": (sum(rep_hrs) / len(rep_hrs)) if rep_hrs else None,
                "avg_hard_pace": (sum(rep_paces) / len(rep_paces)) if rep_paces else None,
                "elevation_gain_m": getattr(activity, "elevation_gain", None),
            }
            ranked_similar = rank_similar_sessions(today_profile, history_sessions, top_n=6)
            session_by_id = {s.session_id: s for s in history_sessions}
            similar = [session_by_id[item.session_id] for item in ranked_similar if item.session_id in session_by_id]

            if len(similar) >= 3:
                label = f"your last {min(len(similar), 6)} comparable {workout_family.replace('_', ' ')} sessions"
                baselines = history.compute_baselines(similar[:6], label)
            else:
                baselines = None

            recent_context = build_recent_training_context(
                reference_date=(activity.start_time.date() if activity.start_time else datetime.utcnow().date()),
                historical_sessions=history_sessions,
            )
            historical_avg = {
                "avg_hard_pace": (sum(s.avg_hard_pace for s in similar if s.avg_hard_pace is not None) / len([s for s in similar if s.avg_hard_pace is not None]))
                if any(s.avg_hard_pace is not None for s in similar)
                else None,
                "avg_hr": (sum(s.avg_hr for s in similar if s.avg_hr is not None) / len([s for s in similar if s.avg_hr is not None]))
                if any(s.avg_hr is not None for s in similar)
                else None,
                "avg_fade_point": sorted([float(s.fade_point) for s in similar if s.fade_point is not None])[len([s for s in similar if s.fade_point is not None]) // 2]
                if any(s.fade_point is not None for s in similar) else None,
                "avg_pace_spread": sorted([s.pace_spread for s in similar if s.pace_spread is not None])[len([s for s in similar if s.pace_spread is not None]) // 2]
                if any(s.pace_spread is not None for s in similar) else None,
            }
            top_findings = build_top_findings(
                structure=structure,
                pace_pattern=pace_pattern,
                fade_result=fade_result,
                historical_avg=historical_avg,
                recent_context=recent_context,
            )

            observations = [
                Observation(
                    title=f"Observation {idx + 1}",
                    text=finding["text"],
                    evidence=finding["evidence"],
                    coach_note="",
                    learn_more="",
                    confidence=min(0.98, max(0.7, finding["importance"])),
                    theme=finding["theme"],
                    signal_count=1,
                    unexpected=True,
                    actionable=finding["theme"] in {"durability", "context", "efficiency"},
                    flagged_reps=[fade_result.fade_point] if fade_result.fade_point else [],
                )
                for idx, finding in enumerate(top_findings)
            ]
            # Events are stored separately — not included in ranked observations

            relevance = RelevanceEngine()
            ranked = relevance.rank(observations)
            verdict = relevance.generate_verdict(observations, ranked)
            watch_for = recommendation_from_findings(top_findings)

            workout_title = self._format_workout_title(hard_intervals, intent)

            # Persist complete historical workout record (rating/leg feel null for imports)
            session = build_session(
                activity=activity,
                hard_intervals=hard_intervals,
                recovery_intervals=recovery_intervals,
                workout_title=workout_title,
                workout_type=workout_type,
                ranked_observations=ranked,
                watch_for=watch_for,
                verdict_title=verdict.title,
                athlete_id=athlete_id,
                leg_feel=None,
                satisfaction_rating=None,
                workout_family=workout_family,
                workout_fingerprint=workout_fingerprint,
                recovery_duration_s=structure.recovery_duration_s,
                elevation_gain_m=getattr(activity, "elevation_gain", None),
                total_hard_work_duration_s=structure.total_hard_work_duration_s,
                total_hard_work_distance_m=structure.total_hard_work_distance_m,
                fade_classification=fade_result.classification,
                structured=structure_to_dict(structure),
                derived={
                    "pace_pattern": {"classification": pace_pattern.classification, "details": pace_pattern.details},
                    "fade": {"classification": fade_result.classification, "fade_point": fade_result.fade_point, "details": fade_result.details},
                    "events": events,
                    "historical_avg": historical_avg,
                },
                context=recent_context,
                athlete_input=None,
                similarity_debug={
                    "ranking": [
                        {
                            "session_id": item.session_id,
                            "workout_title": item.workout_title,
                            "date": item.date,
                            "workout_family": item.workout_family,
                            "similarity": item.similarity,
                            "reasons": item.reasons,
                        }
                        for item in ranked_similar
                    ]
                },
            )
            if not history.session_exists_for_date(session.date, sport=session.sport):
                history.save_session(session)
            else:
                import_summary["import_errors"].append({"filename": item["filename"], "error": f"Session already exists for {session.date}, skipped."})
                continue

            # Keep legacy athlete tables in sync
            planned_reps = self._planned_reps(activity)
            workout_evidence = EvidenceLibrary().run(evaluation.intervals, planned_reps)
            athlete_engine.ingest_workout(activity, intervals, workout_evidence)

            import_summary["total_imported"] += 1
            key = f"{sport}_{workout_type}"
            import_summary["workouts_by_type"][key] = import_summary["workouts_by_type"].get(key, 0) + 1

        # Baselines and first-import style athlete overview
        deduped_sessions = history.delete_duplicate_sessions()
        deduped_workouts = athlete_engine.repo.delete_duplicate_workouts(athlete_id)
        import_summary["baselines_by_type"] = history.baselines_by_workout_type(sport="run")
        import_summary["athlete_overview"] = history.athlete_overview(sport="run")
        import_summary["duplicates_removed"] = {
            "workout_sessions": deduped_sessions,
            "legacy_workouts": deduped_workouts,
        }
        return import_summary

    def _analyze_activity(self, filename: str, contents: bytes) -> tuple[Any, list[Any], Any]:
        with NamedTemporaryFile(suffix=Path(filename).suffix or ".fit", delete=False) as handle:
            handle.write(contents)
            temp_path = Path(handle.name)

        try:
            activity = FitParser().parse(temp_path)
            intervals = IntervalEngine().execute(activity)
            evaluation = WorkoutEvaluator().evaluate(activity, intervals)
        finally:
            temp_path.unlink(missing_ok=True)

        return activity, intervals, evaluation

    def _build_response(self, activity: Any, evaluation: Any, intent: Any, ranked_observations: list, verdict: Any, recommendation: str, comparison: Any, athlete_patterns: list, history_comparison: Any = None) -> dict[str, Any]:
        total_distance = getattr(activity, "distance", None)
        total_duration = getattr(activity, "duration", None)
        sport = activity.sport.value if getattr(activity.sport, "value", None) is not None else str(activity.sport)

        hard_intervals = [i for i in evaluation.intervals if i.type.lower() == "interval"]
        recovery_intervals = [i for i in evaluation.intervals if i.type.lower() == "recovery"]
        warmup_intervals = [i for i in evaluation.intervals if i.type.lower() == "warmup"]
        cooldown_intervals = [i for i in evaluation.intervals if i.type.lower() == "cooldown"]

        flagged_reps: set = set()
        for obs in ranked_observations:
            for r in obs.flagged_reps:
                flagged_reps.add(r)

        hard_distance_m = sum((i.distance or 0.0) for i in hard_intervals)
        hard_duration_s = sum((i.duration or 0.0) for i in hard_intervals)
        avg_hard_pace = (
            round(hard_duration_s / (hard_distance_m / 1000.0), 2)
            if hard_distance_m > 0 and hard_duration_s > 0
            else evaluation.average_interval_pace
        )
        hard_with_hr = [i.avg_hr for i in hard_intervals if i.avg_hr]
        avg_hr = round(sum(hard_with_hr) / len(hard_with_hr)) if hard_with_hr else getattr(activity, "avg_hr", None)

        # Pair each hard interval with the following recovery interval's HR
        rec_hr_by_rep: dict = {}
        rec_list = [i for i in recovery_intervals if i.avg_hr]
        for idx, hi in enumerate(hard_intervals):
            if idx < len(rec_list):
                rec_hr_by_rep[hi.rep_number] = round(rec_list[idx].avg_hr)

        return {
            "sport": sport,
            # ── Verdict ───────────────────────────────────────────────
            "verdict": {
                "title": verdict.title,
                "subtitle": verdict.subtitle,
                "category": verdict.category,
            },
            # ── Hero ──────────────────────────────────────────────────
            "hero": {
                "workout_type": self._format_workout_title(hard_intervals, intent),
                "date": activity.start_time.date().isoformat() if activity.start_time else None,
                "sport": sport,
                "duration": total_duration,
                "distance": total_distance,
                "completed_reps": len(hard_intervals),
            },
            # ── Key metrics ───────────────────────────────────────────
            "key_metrics": {
                "distance_m": total_distance,
                "avg_total_pace": round(total_duration / (total_distance / 1000.0), 1) if total_distance and total_duration and total_distance > 0 else None,
                "avg_hard_pace": avg_hard_pace,
                "avg_hr": avg_hr,
                "completed_reps": len(hard_intervals),
                "completion_pct": round(evaluation.completion_percentage, 1),
            },
            # ── Timeline sections ─────────────────────────────────────
            "timeline": self._build_timeline(warmup_intervals, hard_intervals, recovery_intervals, cooldown_intervals),
            # ── Trend data ────────────────────────────────────────────
            "pace_trend": [
                {"rep": i.rep_number, "pace": round(i.avg_pace) if i.avg_pace else None,
                 "hr": round(i.avg_hr) if i.avg_hr else None,
                 "recovery_hr": rec_hr_by_rep.get(i.rep_number),
                 "cadence": round(i.avg_cadence) if i.avg_cadence else None,
                 "elevation": round(i.elevation_gain) if i.elevation_gain else None}
                for i in hard_intervals
            ],
            "power_trend": [
                {"rep": i.rep_number, "power": round(i.avg_power) if getattr(i, "avg_power", None) else None}
                for i in hard_intervals
            ],
            "hr_trend": [
                {"rep": i.rep_number, "hr": round(i.avg_hr) if i.avg_hr else None,
                 "pace": round(i.avg_pace) if i.avg_pace else None}
                for i in hard_intervals
            ],
            "recovery_trend": [
                {"rep": i.rep_number, "hr": round(i.avg_hr) if i.avg_hr else None}
                for i in recovery_intervals
            ],
            # ── Observations ──────────────────────────────────────────
            "observations": [
                {
                    "rank": o.rank,
                    "title": o.title,
                    "text": o.text,
                    "evidence": o.evidence,
                    "coach_note": o.coach_note,
                    "learn_more": o.learn_more,
                    "confidence": round(o.confidence, 2),
                    "theme": o.theme,
                    "flagged_reps": o.flagged_reps,
                }
                for o in ranked_observations
            ],
            "recommendation": recommendation,
            # ── Interval table ────────────────────────────────────────
            "intervals": [
                {**self._serialize_interval(i),
                 "flagged": i.rep_number in flagged_reps,
                 "recovery_hr": rec_hr_by_rep.get(i.rep_number) if i.type.lower() == "interval" else None}
                for i in evaluation.intervals
            ],
            "intent": {"title": intent.title, "confidence": intent.confidence},
            "comparison": self._serialize_comparison(comparison),
            "athlete_patterns": [self._serialize_pattern(p) for p in athlete_patterns],
            "history_comparison": history_comparison,
        }

    def _format_workout_title(self, hard_intervals: list, intent: Any) -> str:
        """Build a title like '16×400m' or '8×1km VO₂ Max' from interval data."""
        n = len(hard_intervals)
        if n == 0:
            return intent.title or "Structured Workout"

        distances = [i.distance for i in hard_intervals if i.distance is not None and i.distance > 0]
        if not distances:
            return f"{n}× {intent.title}" if intent.title and intent.title != "Unknown" else "Structured Workout"

        # Use median distance to ignore warm-up bleed or anomalous reps
        sorted_d = sorted(distances)
        median_d = sorted_d[len(sorted_d) // 2]

        # Round to nearest sensible distance
        if median_d < 1000:
            # Snap to nearest 50m
            rounded = round(median_d / 50) * 50
            dist_str = f"{int(rounded)}m"
        else:
            # Round to nearest 100m, display as km
            rounded = round(median_d / 100) * 100
            km = rounded / 1000
            dist_str = f"{km:.1f}km".rstrip("0").rstrip(".")
            if not dist_str.endswith("km"):
                dist_str += "km"

        rep_dist = f"{n}×{dist_str}"

        intent_label = intent.title if intent.title and intent.title not in ("Unknown", "Structured Workout") else None
        return f"{rep_dist} — {intent_label}" if intent_label else rep_dist

    def _build_timeline(self, warmup: list, intervals: list, recoveries: list, cooldown: list) -> list:
        sections = []
        if warmup:
            sections.append(self._timeline_section("warmup", warmup))
        if intervals:
            sections.append(self._timeline_section("interval", intervals))
        if recoveries:
            sections.append(self._timeline_section("recovery", recoveries))
        if cooldown:
            sections.append(self._timeline_section("cooldown", cooldown))
        return sections

    def _timeline_section(self, section: str, intervals: list) -> dict:
        paces = [i.avg_pace for i in intervals if i.avg_pace is not None]
        hrs = [i.avg_hr for i in intervals if i.avg_hr is not None]
        durations = [i.duration for i in intervals if i.duration is not None]
        return {
            "section": section,
            "count": len(intervals),
            "avg_pace": round(sum(paces) / len(paces)) if paces else None,
            "avg_hr": round(sum(hrs) / len(hrs)) if hrs else None,
            "total_duration": round(sum(durations)) if durations else None,
        }

    def _serialize_comparison(self, comparison: Any) -> dict[str, Any] | None:
        if comparison is None:
            return None
        return {
            "previous_workout_date": comparison.previous_workout_date,
            "days_since": comparison.days_since,
            "match_confidence": comparison.match_confidence,
            "metrics": comparison.metrics,
            "improvements": comparison.improvements,
            "regressions": comparison.regressions,
            "similar": comparison.similar,
        }

    @staticmethod
    def _format_pace(seconds_per_km: Any) -> str:
        if seconds_per_km is None:
            return "—"
        try:
            total = round(float(seconds_per_km))
        except (TypeError, ValueError):
            return "—"
        return f"{total // 60}:{str(total % 60).zfill(2)}/km"

    def _build_history_comparison(self, session: Any, baselines: Any, similar_sessions: list[Any], workout_family: str) -> dict[str, Any] | None:
        # Sort chronologically (oldest first) so charts read left→right as time passes
        cohort_raw = sorted(similar_sessions[:6], key=lambda s: str(getattr(s, "date", "") or ""))

        # Filter pace outliers: drop sessions where pace deviates > 45 sec/km from today
        # This prevents misclassified long runs or old slow sessions wrecking the baseline
        today_pace = session.avg_hard_pace
        if today_pace is not None:
            cohort_raw = [s for s in cohort_raw if s.avg_hard_pace is None or abs(s.avg_hard_pace - today_pace) <= 45]

        cohort = cohort_raw

        def _median(values: list[float]) -> Optional[float]:
            clean = sorted(v for v in values if v is not None)
            if not clean:
                return None
            mid = len(clean) // 2
            return clean[mid] if len(clean) % 2 else (clean[mid - 1] + clean[mid]) / 2

        # Use median not mean so a single outlier session doesn't distort the baseline
        def _avg(values: list[float]) -> Optional[float]:
            return _median(values)

        def _fmt_float(v: Optional[float], suffix: str = "") -> str:
            if v is None:
                return "—"
            return f"{round(v)}{suffix}"

        def _fade_text(v: Optional[float]) -> str:
            return f"Rep {round(v)}" if v is not None else "—"

        def _comparison_context() -> str:
            n = len(cohort)
            if not cohort:
                return "No comparable sessions found yet"
            # Describe by interval distance/duration, not exact rep count
            if session.interval_distance_m is not None and session.interval_distance_m > 0:
                d = session.interval_distance_m
                if d < 1000:
                    dist_label = f"{int(round(d / 25) * 25)}m"
                else:
                    km = round(d / 1000, 1)
                    dist_label = f"{int(km)}km" if km == int(km) else f"{km}km"
                return f"your {n} most similar {dist_label} interval sessions"
            if session.interval_duration_s is not None and session.interval_duration_s > 0:
                mins = round(session.interval_duration_s / 60)
                return f"your {n} most similar {mins}-minute interval sessions"
            return f"your {n} most comparable sessions"

        pace_cohort = [s for s in cohort if s.avg_hard_pace is not None]
        pace_series = [s.avg_hard_pace for s in pace_cohort]
        pace_dates = [s.date for s in pace_cohort]
        hr_series = [s.avg_hr for s in cohort if s.avg_hr is not None]
        fade_series = [float(s.fade_point) for s in cohort if s.fade_point is not None]
        rec_series = [s.recovery_hr_increase for s in cohort if s.recovery_hr_increase is not None]
        cadence_series = [s.avg_cadence for s in cohort if s.avg_cadence is not None]
        spread_series = [s.pace_spread for s in cohort if s.pace_spread is not None]

        prev_pace = _avg(pace_series)
        prev_hr = _avg(hr_series)
        prev_fade = _avg(fade_series)
        prev_recovery = _avg(rec_series)
        prev_cadence = _avg(cadence_series)
        prev_spread = _avg(spread_series)

        def _pace_metric() -> dict[str, Any]:
            if session.avg_hard_pace is None or prev_pace is None:
                return {
                    "key": "pace",
                    "icon": "⚡",
                    "label": "Pace",
                    "today": self._format_pace(session.avg_hard_pace),
                    "previous": self._format_pace(prev_pace),
                    "change": "No history yet",
                    "note": "Import more similar sessions",
                    "trend": pace_series,
                    "trend_dates": pace_dates,
                    "trend_hr": [s.avg_hr for s in pace_cohort],
                    "today_numeric": session.avg_hard_pace,
                    "lower_is_better": True,
                }
            delta = session.avg_hard_pace - prev_pace
            if abs(delta) <= 2:
                change = "Similar to usual"
                note = "Within your typical range"
            elif delta < 0:
                change = f"▲ {abs(round(delta))} sec/km faster"
                note = f"than your previous {len(cohort)} similar sessions"
            else:
                change = f"▼ {round(delta)} sec/km slower"
                note = f"than your previous {len(cohort)} similar sessions"
            return {
                "key": "pace",
                "icon": "⚡",
                "label": "Pace",
                "today": self._format_pace(session.avg_hard_pace),
                "previous": self._format_pace(prev_pace),
                "change": change,
                "note": note,
                "trend": pace_series,
                "trend_dates": pace_dates,
                "trend_hr": [s.avg_hr for s in pace_cohort],
                "today_numeric": session.avg_hard_pace,
                "lower_is_better": True,
            }

        def _efficiency_metric() -> dict[str, Any]:
            if session.avg_hr is None or prev_hr is None:
                return {
                    "key": "efficiency",
                    "icon": "❤️",
                    "label": "Efficiency",
                    "today": _fmt_float(session.avg_hr, " bpm"),
                    "previous": _fmt_float(prev_hr, " bpm"),
                    "change": "No history yet",
                    "note": "Import more similar sessions",
                    "trend": hr_series,
                    "today_numeric": session.avg_hr,
                    "lower_is_better": True,
                }
            delta = session.avg_hr - prev_hr
            if abs(delta) <= 2:
                change = "Typical for you"
                note = "Heart rate stayed in your normal range"
            elif delta < 0:
                change = f"▼ {abs(round(delta))} bpm"
                note = "at a similar or faster pace"
            else:
                change = f"▲ {round(delta)} bpm"
                note = "at a similar pace"
            return {
                "key": "efficiency",
                "icon": "❤️",
                "label": "Efficiency",
                "today": _fmt_float(session.avg_hr, " bpm"),
                "previous": _fmt_float(prev_hr, " bpm"),
                "change": change,
                "note": note,
                "trend": hr_series,
                "today_numeric": session.avg_hr,
                "lower_is_better": True,
            }

        def _execution_metric() -> dict[str, Any]:
            if session.fade_point is None or prev_fade is None:
                return {
                    "key": "execution",
                    "icon": "🎯",
                    "label": "Execution",
                    "today": _fade_text(session.fade_point),
                    "previous": _fade_text(prev_fade),
                    "change": "No fade baseline yet",
                    "note": "Waiting for more comparable sessions",
                    "trend": fade_series,
                    "today_numeric": float(session.fade_point) if session.fade_point is not None else None,
                    "lower_is_better": False,
                }
            delta = session.fade_point - prev_fade
            if abs(delta) <= 1:
                change = "Normal fade timing"
                note = "In line with your typical execution"
            elif delta > 0:
                change = f"+{round(delta)} reps later"
                note = "You held quality deeper into the workout"
            else:
                change = f"{abs(round(delta))} reps earlier"
                note = "Fatigue arrived earlier than normal"
            return {
                "key": "execution",
                "icon": "🎯",
                "label": "Execution",
                "today": _fade_text(float(session.fade_point)),
                "previous": _fade_text(prev_fade),
                "change": change,
                "note": note,
                "trend": fade_series,
                "today_numeric": float(session.fade_point),
                "lower_is_better": False,
            }

        def _consistency_metric() -> dict[str, Any]:
            if session.pace_spread is None or prev_spread is None:
                return {
                    "key": "consistency",
                    "icon": "🛡",
                    "label": "Consistency",
                    "today": "—",
                    "previous": "—",
                    "change": "No consistency baseline yet",
                    "note": "Waiting for more comparable sessions",
                    "trend": spread_series,
                    "today_numeric": session.pace_spread,
                    "lower_is_better": True,
                }
            delta = session.pace_spread - prev_spread
            if abs(delta) <= 2:
                change = "Similar consistency"
                note = "Pace variability matched your norm"
            elif delta < 0:
                change = "Better than usual"
                note = "Lower pace variability than your recent sessions"
            else:
                change = "Less consistent than usual"
                note = "Higher pace variability than your recent sessions"
            return {
                "key": "consistency",
                "icon": "🛡",
                "label": "Consistency",
                "today": f"{round(session.pace_spread)} sec/km spread",
                "previous": f"{round(prev_spread)} sec/km spread",
                "change": change,
                "note": note,
                "trend": spread_series,
                "today_numeric": session.pace_spread,
                "lower_is_better": True,
            }

        def _recovery_metric() -> dict[str, Any]:
            if session.recovery_hr_increase is None or prev_recovery is None:
                return {
                    "key": "recovery",
                    "icon": "🫁",
                    "label": "Recovery HR rise",
                    "today": _fmt_float(session.recovery_hr_increase, " bpm"),
                    "previous": _fmt_float(prev_recovery, " bpm"),
                    "change": "No recovery baseline yet",
                    "note": "Waiting for more comparable sessions",
                    "trend": rec_series,
                    "today_numeric": session.recovery_hr_increase,
                    "lower_is_better": True,
                }
            delta = session.recovery_hr_increase - prev_recovery
            if abs(delta) <= 3:
                change = "Typical for you"
                note = "Recovery behavior stayed normal"
            elif delta < 0:
                change = f"▼ {abs(round(delta))} bpm"
                note = "Recovery stress rose less than usual"
            else:
                change = f"▲ {round(delta)} bpm"
                note = "Recovery stress rose more than usual"
            return {
                "key": "recovery",
                "icon": "🫁",
                "label": "Recovery HR rise",
                "today": _fmt_float(session.recovery_hr_increase, " bpm"),
                "previous": _fmt_float(prev_recovery, " bpm"),
                "change": change,
                "note": note,
                "trend": rec_series,
                "today_numeric": session.recovery_hr_increase,
                "lower_is_better": True,
            }

        def _cadence_metric() -> dict[str, Any]:
            if session.avg_cadence is None or prev_cadence is None:
                return {
                    "key": "cadence",
                    "icon": "👣",
                    "label": "Cadence",
                    "today": _fmt_float(session.avg_cadence, " spm"),
                    "previous": _fmt_float(prev_cadence, " spm"),
                    "change": "No cadence baseline yet",
                    "note": "Waiting for more comparable sessions",
                    "trend": cadence_series,
                    "today_numeric": session.avg_cadence,
                    "lower_is_better": False,
                }
            delta = session.avg_cadence - prev_cadence
            if abs(delta) <= 1:
                change = "Stable"
                note = "Cadence stayed typical for you"
            elif delta > 0:
                change = f"▲ {round(delta)} spm"
                note = "Slightly higher turnover than usual"
            else:
                change = f"▼ {abs(round(delta))} spm"
                note = "Slightly lower turnover than usual"
            return {
                "key": "cadence",
                "icon": "👣",
                "label": "Cadence",
                "today": _fmt_float(session.avg_cadence, " spm"),
                "previous": _fmt_float(prev_cadence, " spm"),
                "change": change,
                "note": note,
                "trend": cadence_series,
                "today_numeric": session.avg_cadence,
                "lower_is_better": False,
            }

        metrics = [
            _pace_metric(),
            _efficiency_metric(),
            _execution_metric(),
            _consistency_metric(),
            _recovery_metric(),
            _cadence_metric(),
        ]

        badges: list[str] = []
        if cohort and session.avg_hard_pace is not None:
            cohort_paces = [s.avg_hard_pace for s in cohort if s.avg_hard_pace is not None]
            if cohort_paces and session.avg_hard_pace < min(cohort_paces):
                badges.append("🏆 Fastest similar session")
        if cohort and session.pace_spread is not None:
            cohort_spreads = [s.pace_spread for s in cohort if s.pace_spread is not None]
            if cohort_spreads and session.pace_spread < min(cohort_spreads):
                badges.append("⭐ Most consistent execution")
        if cohort and session.avg_hard_pace is not None:
            today_date = datetime.fromisoformat(session.date)
            recent = [s for s in cohort if (today_date - datetime.fromisoformat(s.date)).days <= 42 and s.avg_hard_pace is not None]
            if recent and session.avg_hard_pace < min(s.avg_hard_pace for s in recent):
                badges.append("🔥 Best pacing in six weeks")
        if cohort and session.avg_hr is not None and session.avg_hard_pace is not None:
            same_pace_band = [s for s in cohort if s.avg_hr is not None and s.avg_hard_pace is not None and abs(s.avg_hard_pace - session.avg_hard_pace) <= 5]
            if same_pace_band and session.avg_hr < min(s.avg_hr for s in same_pace_band):
                badges.append("❤️ Lowest HR at this pace")

        last_completed_days = None
        if cohort:
            try:
                today_date = datetime.fromisoformat(session.date)
                deltas = []
                for s in cohort:
                    try:
                        d = (today_date - datetime.fromisoformat(s.date)).days
                        if d >= 0:
                            deltas.append(d)
                    except Exception:
                        continue
                if deltas:
                    last_completed_days = min(deltas)
            except Exception:
                last_completed_days = None

        if not cohort:
            takeaway = "This workout is now part of your performance journal. Import more similar sessions to unlock progression tracking."
        elif session.avg_hard_pace is not None and prev_pace is not None and session.avg_hard_pace < prev_pace and session.avg_hr is not None and prev_hr is not None and session.avg_hr <= prev_hr + 1:
            takeaway = "You ran faster than your recent similar sessions without extra heart-rate cost."
        elif session.fade_point is not None and prev_fade is not None and session.fade_point > prev_fade:
            takeaway = f"You maintained quality for about {round(session.fade_point - prev_fade)} more reps before fading than usual."
        elif baselines is not None and session.execution_pattern == baselines.typical_execution_pattern:
            takeaway = "This session matched your normal pattern closely. Consistency is a useful progression signal."
        else:
            takeaway = "This result is now part of your progression history. Watch whether this trend repeats next time."

        return {
            "title": "How this compares to you",
            "subtitle": f"Compared with {_comparison_context()}",
            "compared_against": _comparison_context(),
            "last_completed_days_ago": last_completed_days,
            "previous_avg_pace": self._format_pace(prev_pace),
            "today_pace": self._format_pace(session.avg_hard_pace),
            "metrics": metrics,
            "badges": badges,
            "takeaway": takeaway,
        }

    def _serialize_evidence(self, e: Any) -> dict:
        return {
            "title": e.title,
            "category": e.category,
            "importance": round(e.importance, 3),
            "confidence": round(e.confidence, 3),
            "question": e.question,
            "observation": e.observation,
            "pattern": e.pattern,
            "evidence": e.evidence,
            "interpretation": e.interpretation,
            "why_this_matters": e.why_this_matters,
        }

    def _serialize_pattern(self, p: Any) -> dict:
        return {
            "title": p.title,
            "pattern_type": p.pattern_type,
            "metric": p.metric,
            "athlete_value": p.athlete_value,
            "baseline_value": p.baseline_value,
            "comparison_text": p.comparison_text,
            "workout_type": p.workout_type_context,
            "confidence": round(p.confidence, 2),
            "is_positive": p.is_positive,
        }

    def _planned_reps(self, activity: Any) -> int:
        for step in getattr(activity, "workout_steps", []):
            if isinstance(step, dict) and step.get("duration_type") == "repeat_until_steps_cmplt":
                target = step.get("target_value") or step.get("duration_value")
                if target is not None:
                    return int(target)
        return 0

    def _serialize_interval(self, interval: Any) -> dict[str, Any]:
        return {
            "id": interval.id,
            "rep_number": interval.rep_number,
            "type": interval.type,
            "start_time": interval.start_time.isoformat() if interval.start_time else None,
            "end_time": interval.end_time.isoformat() if interval.end_time else None,
            "duration": interval.duration,
            "distance": interval.distance,
            "avg_hr": interval.avg_hr,
            "max_hr": interval.max_hr,
            "avg_speed": interval.avg_speed,
            "max_speed": interval.max_speed,
            "avg_pace": interval.avg_pace,
            "avg_power": interval.avg_power,
            "max_power": interval.max_power,
            "avg_cadence": interval.avg_cadence,
            "elevation_gain": interval.elevation_gain,
            "start_sample_index": interval.start_sample_index,
            "end_sample_index": interval.end_sample_index,
            "classification": interval.classification,
        }

    def _generate_headline(
        self,
        session: Any,
        history_comparison: Optional[dict],
        pace_pattern: Any,
        fade_result: Any,
        workout_structure: Any,
    ) -> str:
        dist_m = getattr(workout_structure, "interval_distance_m", None)
        family = getattr(workout_structure, "workout_family", "") or ""
        if dist_m and dist_m > 0:
            session_type = f"{int(round(dist_m / 25) * 25)}m intervals" if dist_m < 1000 else f"{round(dist_m / 1000, 1)}km intervals"
        else:
            session_type = family.replace("_", " ")

        if history_comparison and history_comparison.get("metrics"):
            metrics = {m["key"]: m for m in history_comparison["metrics"]}
            pm = metrics.get("pace", {})
            hrm = metrics.get("efficiency", {})
            cm = metrics.get("consistency", {})

            today_p = pm.get("today_numeric")
            prev_p_series = [v for v in (pm.get("trend") or []) if v is not None]
            prev_p = sorted(prev_p_series)[len(prev_p_series) // 2] if prev_p_series else None

            today_hr = hrm.get("today_numeric") if hrm else None
            prev_hr_series = [v for v in (hrm.get("trend") or []) if v is not None] if hrm else []
            prev_hr = sorted(prev_hr_series)[len(prev_hr_series) // 2] if prev_hr_series else None

            today_spread = cm.get("today_numeric") if cm else None
            prev_spread_series = [v for v in (cm.get("trend") or []) if v is not None] if cm else []
            prev_spread = sorted(prev_spread_series)[len(prev_spread_series) // 2] if prev_spread_series else None

            if today_p is not None and prev_p is not None:
                pace_delta = today_p - prev_p       # negative = faster today
                hr_delta = (today_hr - prev_hr) if (today_hr and prev_hr) else None
                spread_delta = (today_spread - prev_spread) if (today_spread and prev_spread) else None

                faster = pace_delta <= -4
                slower = pace_delta >= 4
                hr_higher = hr_delta is not None and hr_delta >= 4
                hr_lower = hr_delta is not None and hr_delta <= -3
                less_consistent = spread_delta is not None and spread_delta >= 6
                more_consistent = spread_delta is not None and spread_delta <= -5

                if faster and not hr_higher and not less_consistent:
                    return "Faster at essentially the same cardiovascular cost"
                if faster and hr_higher and less_consistent:
                    return "Faster, but less controlled and at a higher cardiovascular cost"
                if faster and hr_higher:
                    return "Faster, but at a higher cardiovascular cost"
                if faster and less_consistent:
                    return "Faster, but less controlled than usual"
                if slower and hr_higher:
                    return "Slower and harder — check for accumulated fatigue"
                if slower and hr_lower:
                    return "Slower, but at a lower cardiovascular cost"
                if slower:
                    return f"Slower than your recent {session_type} baseline"
                # pace similar
                if hr_lower and not less_consistent:
                    return "Same pace at lower HR — a positive efficiency signal"
                if hr_higher:
                    return "Similar pace at a higher cardiovascular cost than usual"
                if more_consistent:
                    return "More consistent execution than usual"
                if less_consistent:
                    return "Similar pace, but less consistent execution than usual"
                if fade_result.classification == "sustained_fade":
                    return "Similar pace, but faded earlier than your usual pattern"
                return f"No meaningful change from your recent {session_type} baseline"

        # No comparison data — fall back to session-level patterns
        if fade_result.classification == "sustained_fade":
            fp = fade_result.fade_point
            return f"Pace faded from rep {fp}" if fp else "Pace faded in the second half"
        if fade_result.classification == "early_overpace":
            return "Started faster than sustainable pace"
        if pace_pattern.classification == "progressive":
            return "Pace improved progressively through the session"
        if pace_pattern.classification == "stable":
            return "Consistent execution throughout"
        if pace_pattern.classification == "strong_finish":
            return "Strong finish — best reps saved for the end"
        if fade_result.classification == "isolated_anomaly":
            return "Solid session with one unusual interval"
        return "Session complete"

    def _serialize_finding(self, finding: Any) -> str:
        title = getattr(finding, "title", None)
        description = getattr(finding, "description", None)
        if title and description:
            return f"{title}: {description}"
        return str(finding)

    def _build_summary(self, coach_analysis: Any) -> str:
        positives = coach_analysis.positives[:2]
        concerns = coach_analysis.concerns[:2]
        parts = []
        if positives:
            parts.append("; ".join(positives))
        if concerns:
            parts.append("; ".join(concerns))
        if not parts:
            return "Workout analysis completed."
        return " ".join(parts)

    def save_athlete_profile(self, profile_data: dict, athlete_id: str = "user-default") -> dict:
        """Save athlete profile (identity + physiology)."""
        repo = AthleteRepository()
        
        identity = AthleteIdentity(
            athlete_id=athlete_id,
            sex=profile_data.get("sex"),
            date_of_birth=datetime.fromisoformat(profile_data["date_of_birth"]) if profile_data.get("date_of_birth") else None,
            height_cm=profile_data.get("height_cm"),
            weight_kg=profile_data.get("weight_kg"),
            primary_sport=profile_data.get("primary_sport"),
            experience_level=profile_data.get("experience_level"),
            primary_goal=profile_data.get("primary_goal"),
            measured_max_hr=profile_data.get("measured_max_hr"),
            resting_hr=profile_data.get("resting_hr"),
            threshold_hr=profile_data.get("threshold_hr"),
            ftp=profile_data.get("ftp"),
            threshold_pace=profile_data.get("threshold_pace"),
            vo2_max=profile_data.get("vo2_max"),
            training_block=profile_data.get("training_block"),
            race_date=datetime.fromisoformat(profile_data["race_date"]) if profile_data.get("race_date") else None,
        )
        
        repo.save_athlete_identity(identity)
        return {"status": "Profile saved"}

    def get_athlete_profile(self, athlete_id: str = "user-default") -> dict:
        """Retrieve athlete profile."""
        repo = AthleteRepository()
        
        identity = repo.get_athlete_identity(athlete_id)
        if not identity:
            return {"status": "Profile not found"}
        
        return {
            "athlete_id": identity.athlete_id,
            "sex": identity.sex,
            "date_of_birth": identity.date_of_birth.isoformat() if identity.date_of_birth else None,
            "height_cm": identity.height_cm,
            "weight_kg": identity.weight_kg,
            "primary_sport": identity.primary_sport,
            "experience_level": identity.experience_level,
            "primary_goal": identity.primary_goal,
            "measured_max_hr": identity.measured_max_hr,
            "resting_hr": identity.resting_hr,
            "threshold_hr": identity.threshold_hr,
            "ftp": identity.ftp,
            "threshold_pace": identity.threshold_pace,
            "vo2_max": identity.vo2_max,
            "training_block": identity.training_block,
            "race_date": identity.race_date.isoformat() if identity.race_date else None,
        }

    def save_investigation(self, workout_id: str, investigation_data: dict, athlete_id: str = "user-default") -> dict:
        """Save post-workout investigation responses."""
        repo = AthleteRepository()
        
        investigation = WorkoutInvestigation(
            athlete_id=athlete_id,
            workout_id=workout_id,
            satisfaction_rating=investigation_data.get("satisfaction_rating"),
            leg_feel=investigation_data.get("leg_feel"),
            mental_focus=investigation_data.get("mental_focus"),
            intentional_pre_fuel=investigation_data.get("intentional_pre_fuel"),
            pre_fuel_carbs_g=investigation_data.get("pre_fuel_carbs_g"),
            pre_caffeine=investigation_data.get("pre_caffeine"),
            sleep_hours=investigation_data.get("sleep_hours"),
            resting_hr_morning=investigation_data.get("resting_hr_morning"),
            stress_level=investigation_data.get("stress_level"),
            during_fuel_carbs_g=investigation_data.get("during_fuel_carbs_g"),
            hydration=investigation_data.get("hydration"),
            electrolytes=investigation_data.get("electrolytes"),
            gi_discomfort=investigation_data.get("gi_discomfort"),
        )
        
        repo.save_investigation(investigation)
        return {"status": "Investigation saved"}

    def get_athlete_history(self, athlete_id: str = "user-default") -> dict:
        """Return stored workout history grouped by type."""
        repo = AthleteRepository()
        workouts = repo.get_workouts(athlete_id)

        by_type: dict = {}
        for w in workouts:
            key = f"{w.sport}_{w.workout_type}"
            if key not in by_type:
                by_type[key] = {"sport": w.sport, "workout_type": w.workout_type, "count": 0, "latest": None}
            by_type[key]["count"] += 1
            date_str = w.date.date().isoformat() if w.date else None
            if date_str and (by_type[key]["latest"] is None or date_str > by_type[key]["latest"]):
                by_type[key]["latest"] = date_str

        return {
            "total": len(workouts),
            "by_type": sorted(by_type.values(), key=lambda x: x["count"], reverse=True),
        }

    def delete_duplicate_history(self, athlete_id: str = "user-default") -> dict[str, Any]:
        """Delete duplicate workouts/sessions from import history."""
        history = HistoryEngine(athlete_id)
        repo = AthleteRepository()

        removed_sessions = history.delete_duplicate_sessions()
        removed_workouts = repo.delete_duplicate_workouts(athlete_id)

        refreshed = self.get_athlete_history(athlete_id=athlete_id)
        return {
            "status": "ok",
            "duplicates_removed": {
                "workout_sessions": removed_sessions,
                "legacy_workouts": removed_workouts,
            },
            "history": refreshed,
        }

    def get_performance_lab(self, athlete_id: str = "user-default") -> dict:
        """Get performance lab analysis and correlations."""
        lab = PerformanceLab(athlete_id)
        
        correlations = lab.analyze_performance_correlations()
        
        return {
            "correlations": [
                {
                    "metric": corr.metric,
                    "value": corr.value,
                    "correlation_type": corr.correlation_type,
                    "evidence_count": corr.evidence_count,
                    "comparable_workouts": corr.comparable_workouts,
                    "avg_satisfaction": round(corr.avg_satisfaction, 2),
                    "confidence": corr.confidence,
                }
                for corr in correlations
            ]
        }
