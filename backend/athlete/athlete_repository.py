"""Persist athlete profiles and workout history."""
from __future__ import annotations
import json
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import List, Optional
from backend.athlete.athlete_models import (
    AthleteBaseline, AthleterTrend, AthleteTendency,
    WorkoutEvidence, WorkoutMetadata, AthleteProfile,
    AthleteIdentity, WorkoutInvestigation, PerformanceCorrelation,
)


class AthleteRepository:
    """Persistent storage for athlete data."""

    def __init__(self, db_path: str = "backend/data/athlete.db"):
        self.db_path = db_path
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        """Create database schema if it doesn't exist."""
        with sqlite3.connect(self.db_path) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS athletes (
                    athlete_id TEXT PRIMARY KEY,
                    workout_count INTEGER DEFAULT 0,
                    last_workout_date TEXT,
                    created_at TEXT,
                    updated_at TEXT
                );

                CREATE TABLE IF NOT EXISTS workouts (
                    workout_id TEXT PRIMARY KEY,
                    athlete_id TEXT NOT NULL,
                    date TEXT NOT NULL,
                    sport TEXT NOT NULL,
                    workout_type TEXT NOT NULL,
                    objective TEXT,
                    workout_name TEXT,
                    duration REAL,
                    distance REAL,
                    elevation_gain REAL,
                    completed_intervals INTEGER,
                    planned_intervals INTEGER,
                    completion_rate REAL,
                    avg_hard_pace REAL,
                    avg_hard_hr REAL,
                    avg_cadence REAL,
                    recovery_hr_increase REAL,
                    pace_fade_total REAL,
                    stored_at TEXT,
                    FOREIGN KEY (athlete_id) REFERENCES athletes(athlete_id)
                );

                CREATE TABLE IF NOT EXISTS baselines (
                    id INTEGER PRIMARY KEY,
                    athlete_id TEXT NOT NULL,
                    workout_type TEXT NOT NULL,
                    sport TEXT NOT NULL,
                    avg_interval_pace REAL,
                    pace_consistency_cv REAL,
                    pace_fade_total REAL,
                    avg_interval_hr REAL,
                    recovery_hr_increase REAL,
                    hr_stability_std REAL,
                    avg_cadence REAL,
                    cadence_stability_std REAL,
                    execution_consistency REAL,
                    completion_rate REAL,
                    recovery_pace_avg REAL,
                    recovery_duration_avg REAL,
                    sample_count INTEGER,
                    last_updated TEXT,
                    FOREIGN KEY (athlete_id) REFERENCES athletes(athlete_id),
                    UNIQUE(athlete_id, workout_type, sport)
                );

                CREATE TABLE IF NOT EXISTS trends (
                    id INTEGER PRIMARY KEY,
                    athlete_id TEXT NOT NULL,
                    workout_type TEXT NOT NULL,
                    sport TEXT NOT NULL,
                    metric TEXT NOT NULL,
                    direction TEXT,
                    magnitude REAL,
                    confidence REAL,
                    sample_count INTEGER,
                    time_period_days INTEGER,
                    last_updated TEXT,
                    FOREIGN KEY (athlete_id) REFERENCES athletes(athlete_id),
                    UNIQUE(athlete_id, workout_type, sport, metric)
                );

                CREATE TABLE IF NOT EXISTS tendencies (
                    id INTEGER PRIMARY KEY,
                    athlete_id TEXT NOT NULL,
                    workout_type TEXT NOT NULL,
                    sport TEXT NOT NULL,
                    tendency TEXT NOT NULL,
                    confidence REAL,
                    evidence_count INTEGER,
                    last_updated TEXT,
                    FOREIGN KEY (athlete_id) REFERENCES athletes(athlete_id)
                );

                CREATE TABLE IF NOT EXISTS evidence_history (
                    id INTEGER PRIMARY KEY,
                    athlete_id TEXT NOT NULL,
                    workout_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    category TEXT,
                    question TEXT,
                    observation TEXT,
                    pattern TEXT,
                    evidence TEXT,  -- JSON
                    interpretation TEXT,
                    why_this_matters TEXT,
                    importance REAL,
                    confidence REAL,
                    novelty REAL,
                    actionability REAL,
                    athlete_relevance REAL,
                    overall_priority REAL,
                    created_at TEXT,
                    FOREIGN KEY (athlete_id) REFERENCES athletes(athlete_id),
                    FOREIGN KEY (workout_id) REFERENCES workouts(workout_id)
                );

                CREATE INDEX IF NOT EXISTS idx_athlete_workouts ON workouts(athlete_id);
                CREATE INDEX IF NOT EXISTS idx_workout_date ON workouts(date);
                CREATE INDEX IF NOT EXISTS idx_evidence_athlete ON evidence_history(athlete_id);
                
                CREATE TABLE IF NOT EXISTS athlete_identities (
                    athlete_id TEXT PRIMARY KEY,
                    sex TEXT,
                    date_of_birth TEXT,
                    height_cm REAL,
                    weight_kg REAL,
                    primary_sport TEXT,
                    experience_level TEXT,
                    primary_goal TEXT,
                    measured_max_hr REAL,
                    resting_hr REAL,
                    threshold_hr REAL,
                    ftp REAL,
                    threshold_pace REAL,
                    vo2_max REAL,
                    training_block TEXT,
                    race_date TEXT,
                    created_at TEXT,
                    updated_at TEXT,
                    FOREIGN KEY (athlete_id) REFERENCES athletes(athlete_id)
                );

                CREATE TABLE IF NOT EXISTS workout_investigations (
                    id INTEGER PRIMARY KEY,
                    athlete_id TEXT NOT NULL,
                    workout_id TEXT NOT NULL,
                    satisfaction_rating INTEGER,
                    leg_feel TEXT,
                    mental_focus TEXT,
                    intentional_pre_fuel INTEGER,
                    pre_fuel_carbs_g INTEGER,
                    pre_caffeine TEXT,
                    sleep_hours REAL,
                    resting_hr_morning INTEGER,
                    stress_level TEXT,
                    during_fuel_carbs_g INTEGER,
                    hydration TEXT,
                    electrolytes TEXT,
                    gi_discomfort TEXT,
                    created_at TEXT,
                    FOREIGN KEY (athlete_id) REFERENCES athletes(athlete_id),
                    FOREIGN KEY (workout_id) REFERENCES workouts(workout_id),
                    UNIQUE(athlete_id, workout_id)
                );

                CREATE TABLE IF NOT EXISTS performance_correlations (
                    id INTEGER PRIMARY KEY,
                    athlete_id TEXT NOT NULL,
                    metric TEXT NOT NULL,
                    value TEXT NOT NULL,
                    correlation_type TEXT,
                    evidence_count INTEGER,
                    comparable_workouts INTEGER,
                    avg_satisfaction REAL,
                    confidence TEXT,
                    created_at TEXT,
                    updated_at TEXT,
                    FOREIGN KEY (athlete_id) REFERENCES athletes(athlete_id),
                    UNIQUE(athlete_id, metric, value)
                );

                CREATE INDEX IF NOT EXISTS idx_investigation_athlete ON workout_investigations(athlete_id);
                CREATE INDEX IF NOT EXISTS idx_correlation_athlete ON performance_correlations(athlete_id);
            """)


    def save_workout(self, athlete_id: str, workout: WorkoutMetadata):
        """Save workout metadata."""
        with sqlite3.connect(self.db_path) as conn:
            # Ensure athlete exists
            conn.execute("INSERT OR IGNORE INTO athletes (athlete_id, created_at) VALUES (?, ?)",
                        (athlete_id, datetime.now().isoformat()))
            
            # Insert workout
            conn.execute("""
                INSERT OR REPLACE INTO workouts (
                    workout_id, athlete_id, date, sport, workout_type,
                    objective, workout_name, duration, distance, elevation_gain,
                    completed_intervals, planned_intervals, completion_rate,
                    avg_hard_pace, avg_hard_hr, avg_cadence,
                    recovery_hr_increase, pace_fade_total, stored_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                workout.workout_id, athlete_id, workout.date.isoformat(), workout.sport,
                workout.workout_type, workout.objective, workout.workout_name,
                workout.duration, workout.distance, workout.elevation_gain,
                workout.completed_intervals, workout.planned_intervals, workout.completion_rate,
                workout.avg_hard_pace, workout.avg_hard_hr, workout.avg_cadence,
                workout.recovery_hr_increase, workout.pace_fade_total,
                datetime.now().isoformat()
            ))

            # Update athlete metadata
            conn.execute("""
                UPDATE athletes
                SET workout_count = (SELECT COUNT(*) FROM workouts WHERE athlete_id = ?),
                    last_workout_date = ?,
                    updated_at = ?
                WHERE athlete_id = ?
            """, (athlete_id, workout.date.isoformat(), datetime.now().isoformat(), athlete_id))

            conn.commit()

    def get_workouts(self, athlete_id: str, limit: Optional[int] = None) -> List[WorkoutMetadata]:
        """Retrieve athlete's workouts."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            query = "SELECT * FROM workouts WHERE athlete_id = ? ORDER BY date DESC"
            if limit:
                query += f" LIMIT {limit}"
            
            rows = conn.execute(query, (athlete_id,)).fetchall()
            
            workouts = []
            for row in rows:
                w = WorkoutMetadata(
                    athlete_id=row["athlete_id"],
                    workout_id=row["workout_id"],
                    date=datetime.fromisoformat(row["date"]),
                    sport=row["sport"],
                    workout_type=row["workout_type"],
                    objective=row["objective"],
                    workout_name=row["workout_name"],
                    duration=row["duration"],
                    distance=row["distance"],
                    elevation_gain=row["elevation_gain"],
                    completed_intervals=row["completed_intervals"],
                    planned_intervals=row["planned_intervals"],
                    completion_rate=row["completion_rate"],
                    avg_hard_pace=row["avg_hard_pace"],
                    avg_hard_hr=row["avg_hard_hr"],
                    avg_cadence=row["avg_cadence"],
                    recovery_hr_increase=row["recovery_hr_increase"],
                    pace_fade_total=row["pace_fade_total"],
                    stored_at=datetime.fromisoformat(row["stored_at"]) if row["stored_at"] else None,
                )
                workouts.append(w)
            
            return workouts

    def delete_duplicate_workouts(self, athlete_id: str) -> int:
        """Delete duplicate workout rows for an athlete, keeping earliest row per fingerprint."""
        with sqlite3.connect(self.db_path) as conn:
            before = conn.execute(
                "SELECT COUNT(*) FROM workouts WHERE athlete_id = ?", (athlete_id,)
            ).fetchone()[0]

            conn.execute(
                """
                DELETE FROM workouts
                WHERE athlete_id = ?
                  AND rowid NOT IN (
                    SELECT MIN(rowid)
                    FROM workouts
                    WHERE athlete_id = ?
                    GROUP BY
                      athlete_id,
                      date,
                      sport,
                      workout_type,
                      COALESCE(completed_intervals, -1),
                      COALESCE(ROUND(duration, 1), -1),
                      COALESCE(ROUND(distance, 1), -1),
                      COALESCE(ROUND(avg_hard_pace, 1), -1),
                      COALESCE(ROUND(avg_hard_hr, 1), -1),
                      COALESCE(ROUND(avg_cadence, 1), -1)
                  )
                """,
                (athlete_id, athlete_id),
            )

            after = conn.execute(
                "SELECT COUNT(*) FROM workouts WHERE athlete_id = ?", (athlete_id,)
            ).fetchone()[0]
            conn.commit()

        return max(0, before - after)

    def save_baseline(self, baseline: AthleteBaseline):
        """Save or update a baseline."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO baselines (
                    athlete_id, workout_type, sport,
                    avg_interval_pace, pace_consistency_cv, pace_fade_total,
                    avg_interval_hr, recovery_hr_increase, hr_stability_std,
                    avg_cadence, cadence_stability_std, execution_consistency,
                    completion_rate, recovery_pace_avg, recovery_duration_avg,
                    sample_count, last_updated
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                baseline.athlete_id, baseline.workout_type, baseline.sport,
                baseline.avg_interval_pace, baseline.pace_consistency_cv, baseline.pace_fade_total,
                baseline.avg_interval_hr, baseline.recovery_hr_increase, baseline.hr_stability_std,
                baseline.avg_cadence, baseline.cadence_stability_std, baseline.execution_consistency,
                baseline.completion_rate, baseline.recovery_pace_avg, baseline.recovery_duration_avg,
                baseline.sample_count, baseline.last_updated.isoformat() if baseline.last_updated else None
            ))
            conn.commit()

    def get_baseline(self, athlete_id: str, sport: str, workout_type: str) -> Optional[AthleteBaseline]:
        """Retrieve a baseline."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("""
                SELECT * FROM baselines
                WHERE athlete_id = ? AND sport = ? AND workout_type = ?
            """, (athlete_id, sport, workout_type)).fetchone()
            
            if not row:
                return None
            
            return AthleteBaseline(
                athlete_id=row["athlete_id"],
                workout_type=row["workout_type"],
                sport=row["sport"],
                avg_interval_pace=row["avg_interval_pace"],
                pace_consistency_cv=row["pace_consistency_cv"],
                pace_fade_total=row["pace_fade_total"],
                avg_interval_hr=row["avg_interval_hr"],
                recovery_hr_increase=row["recovery_hr_increase"],
                hr_stability_std=row["hr_stability_std"],
                avg_cadence=row["avg_cadence"],
                cadence_stability_std=row["cadence_stability_std"],
                execution_consistency=row["execution_consistency"],
                completion_rate=row["completion_rate"],
                recovery_pace_avg=row["recovery_pace_avg"],
                recovery_duration_avg=row["recovery_duration_avg"],
                sample_count=row["sample_count"],
                last_updated=datetime.fromisoformat(row["last_updated"]) if row["last_updated"] else None,
            )

    def save_evidence(self, evidence: WorkoutEvidence):
        """Save evidence from a workout."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO evidence_history (
                    athlete_id, workout_id, title, category, question,
                    observation, pattern, evidence, interpretation, why_this_matters,
                    importance, confidence, novelty, actionability, athlete_relevance,
                    overall_priority, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                evidence.athlete_id, evidence.workout_id, evidence.title, evidence.category,
                evidence.question, evidence.observation, evidence.pattern,
                json.dumps(evidence.evidence), evidence.interpretation, evidence.why_this_matters,
                evidence.importance, evidence.confidence, evidence.novelty,
                evidence.actionability, evidence.athlete_relevance, evidence.overall_priority,
                evidence.created_at.isoformat() if evidence.created_at else None
            ))
            conn.commit()

    def save_athlete_identity(self, identity: AthleteIdentity):
        """Save athlete profile (identity and physiology)."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO athlete_identities (
                    athlete_id, sex, date_of_birth, height_cm, weight_kg, primary_sport,
                    experience_level, primary_goal, measured_max_hr, resting_hr, threshold_hr,
                    ftp, threshold_pace, vo2_max, training_block, race_date, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                identity.athlete_id,
                identity.sex,
                identity.date_of_birth.isoformat() if identity.date_of_birth else None,
                identity.height_cm,
                identity.weight_kg,
                identity.primary_sport,
                identity.experience_level,
                identity.primary_goal,
                identity.measured_max_hr,
                identity.resting_hr,
                identity.threshold_hr,
                identity.ftp,
                identity.threshold_pace,
                identity.vo2_max,
                identity.training_block,
                identity.race_date.isoformat() if identity.race_date else None,
                identity.created_at.isoformat() if identity.created_at else datetime.now().isoformat(),
                datetime.now().isoformat()
            ))
            conn.commit()

    def get_athlete_identity(self, athlete_id: str) -> Optional[AthleteIdentity]:
        """Retrieve athlete profile."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM athlete_identities WHERE athlete_id = ?", (athlete_id,)).fetchone()
            
            if not row:
                return None
            
            return AthleteIdentity(
                athlete_id=row["athlete_id"],
                sex=row["sex"],
                date_of_birth=datetime.fromisoformat(row["date_of_birth"]) if row["date_of_birth"] else None,
                height_cm=row["height_cm"],
                weight_kg=row["weight_kg"],
                primary_sport=row["primary_sport"],
                experience_level=row["experience_level"],
                primary_goal=row["primary_goal"],
                measured_max_hr=row["measured_max_hr"],
                resting_hr=row["resting_hr"],
                threshold_hr=row["threshold_hr"],
                ftp=row["ftp"],
                threshold_pace=row["threshold_pace"],
                vo2_max=row["vo2_max"],
                training_block=row["training_block"],
                race_date=datetime.fromisoformat(row["race_date"]) if row["race_date"] else None,
                created_at=datetime.fromisoformat(row["created_at"]) if row["created_at"] else None,
                updated_at=datetime.fromisoformat(row["updated_at"]) if row["updated_at"] else None,
            )

    def save_investigation(self, investigation: WorkoutInvestigation):
        """Save post-workout investigation responses."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO workout_investigations (
                    athlete_id, workout_id, satisfaction_rating, leg_feel, mental_focus,
                    intentional_pre_fuel, pre_fuel_carbs_g, pre_caffeine, sleep_hours,
                    resting_hr_morning, stress_level, during_fuel_carbs_g, hydration,
                    electrolytes, gi_discomfort, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                investigation.athlete_id, investigation.workout_id,
                investigation.satisfaction_rating, investigation.leg_feel, investigation.mental_focus,
                investigation.intentional_pre_fuel, investigation.pre_fuel_carbs_g,
                investigation.pre_caffeine, investigation.sleep_hours, investigation.resting_hr_morning,
                investigation.stress_level, investigation.during_fuel_carbs_g, investigation.hydration,
                investigation.electrolytes, investigation.gi_discomfort,
                investigation.created_at.isoformat() if investigation.created_at else datetime.now().isoformat()
            ))
            conn.commit()

    def get_investigation(self, athlete_id: str, workout_id: str) -> Optional[WorkoutInvestigation]:
        """Retrieve investigation for a specific workout."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM workout_investigations WHERE athlete_id = ? AND workout_id = ?",
                (athlete_id, workout_id)
            ).fetchone()
            
            if not row:
                return None
            
            return WorkoutInvestigation(
                athlete_id=row["athlete_id"],
                workout_id=row["workout_id"],
                satisfaction_rating=row["satisfaction_rating"],
                leg_feel=row["leg_feel"],
                mental_focus=row["mental_focus"],
                intentional_pre_fuel=bool(row["intentional_pre_fuel"]) if row["intentional_pre_fuel"] is not None else None,
                pre_fuel_carbs_g=row["pre_fuel_carbs_g"],
                pre_caffeine=row["pre_caffeine"],
                sleep_hours=row["sleep_hours"],
                resting_hr_morning=row["resting_hr_morning"],
                stress_level=row["stress_level"],
                during_fuel_carbs_g=row["during_fuel_carbs_g"],
                hydration=row["hydration"],
                electrolytes=row["electrolytes"],
                gi_discomfort=row["gi_discomfort"],
                created_at=datetime.fromisoformat(row["created_at"]) if row["created_at"] else None,
            )

    def get_investigations_by_athlete(self, athlete_id: str) -> List[WorkoutInvestigation]:
        """Retrieve all investigations for an athlete."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM workout_investigations WHERE athlete_id = ? ORDER BY created_at DESC",
                (athlete_id,)
            ).fetchall()
            
            investigations = []
            for row in rows:
                investigations.append(WorkoutInvestigation(
                    athlete_id=row["athlete_id"],
                    workout_id=row["workout_id"],
                    satisfaction_rating=row["satisfaction_rating"],
                    leg_feel=row["leg_feel"],
                    mental_focus=row["mental_focus"],
                    intentional_pre_fuel=bool(row["intentional_pre_fuel"]) if row["intentional_pre_fuel"] is not None else None,
                    pre_fuel_carbs_g=row["pre_fuel_carbs_g"],
                    pre_caffeine=row["pre_caffeine"],
                    sleep_hours=row["sleep_hours"],
                    resting_hr_morning=row["resting_hr_morning"],
                    stress_level=row["stress_level"],
                    during_fuel_carbs_g=row["during_fuel_carbs_g"],
                    hydration=row["hydration"],
                    electrolytes=row["electrolytes"],
                    gi_discomfort=row["gi_discomfort"],
                    created_at=datetime.fromisoformat(row["created_at"]) if row["created_at"] else None,
                ))
            
            return investigations

    def save_correlations(self, correlations: List[PerformanceCorrelation]):
        """Save discovered performance correlations."""
        with sqlite3.connect(self.db_path) as conn:
            for corr in correlations:
                conn.execute("""
                    INSERT OR REPLACE INTO performance_correlations (
                        athlete_id, metric, value, correlation_type, evidence_count,
                        comparable_workouts, avg_satisfaction, confidence, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    corr.athlete_id, corr.metric, corr.value, corr.correlation_type,
                    corr.evidence_count, corr.comparable_workouts, corr.avg_satisfaction,
                    corr.confidence,
                    corr.created_at.isoformat() if corr.created_at else datetime.now().isoformat(),
                    datetime.now().isoformat()
                ))
            conn.commit()

    def get_correlations_by_athlete(self, athlete_id: str) -> List[PerformanceCorrelation]:
        """Retrieve performance correlations for an athlete."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM performance_correlations WHERE athlete_id = ? ORDER BY confidence DESC, evidence_count DESC",
                (athlete_id,)
            ).fetchall()
            
            correlations = []
            for row in rows:
                correlations.append(PerformanceCorrelation(
                    athlete_id=row["athlete_id"],
                    metric=row["metric"],
                    value=row["value"],
                    correlation_type=row["correlation_type"],
                    evidence_count=row["evidence_count"],
                    comparable_workouts=row["comparable_workouts"],
                    avg_satisfaction=row["avg_satisfaction"],
                    confidence=row["confidence"],
                    created_at=datetime.fromisoformat(row["created_at"]) if row["created_at"] else None,
                    updated_at=datetime.fromisoformat(row["updated_at"]) if row["updated_at"] else None,
                ))
            
            return correlations
