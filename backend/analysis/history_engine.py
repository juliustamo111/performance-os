"""History engine: stores every session and computes personal baselines for comparison.

This is the athlete's memory. Every observation should eventually ask:
"Compared to this athlete's previous sessions, what is different today?"
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import List, Optional, Any

from backend.analysis.running_core import classify_running_family


DB_PATH = Path(__file__).parent.parent / "data" / "athlete.db"


@dataclass
class WorkoutSession:
    """Complete execution record for one analysed session."""
    session_id: str
    athlete_id: str
    date: str                               # ISO date string
    sport: str
    workout_family: Optional[str]
    workout_type: str
    workout_fingerprint: Optional[str]
    workout_title: str                      # "16×400m — VO₂ Max"
    duration_s: Optional[float]
    distance_m: Optional[float]
    interval_count: int
    interval_distance_m: Optional[float]   # median distance per hard interval
    interval_duration_s: Optional[float]   # median duration per hard interval
    recovery_duration_s: Optional[float]
    avg_hard_pace: Optional[float]
    avg_hr: Optional[float]
    avg_cadence: Optional[float]
    elevation_gain_m: Optional[float]
    total_hard_work_duration_s: Optional[float]
    total_hard_work_distance_m: Optional[float]
    pace_spread: Optional[float]           # max - min pace across hard intervals
    hr_drift: Optional[float]             # total HR drift across hard intervals
    recovery_hr_increase: Optional[float] # total recovery HR drift
    fade_point: Optional[int]             # rep number where sustained fade begins
    execution_pattern: Optional[str]      # negative_split|positive_split|consistent|faded|mixed
    fade_classification: Optional[str]
    leg_feel: Optional[str]
    satisfaction_rating: Optional[int]
    observations_json: Optional[str]
    structured_json: Optional[str]
    derived_json: Optional[str]
    context_json: Optional[str]
    athlete_input_json: Optional[str]
    similarity_debug_json: Optional[str]
    watch_for: Optional[str]
    verdict_title: Optional[str]
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())


@dataclass
class PersonalBaselines:
    """Aggregate metrics from similar past sessions for comparison."""
    session_count: int
    comparison_label: str                        # "your last 6 VO₂ sessions"
    typical_recovery_hr_increase: Optional[float]
    typical_pace_spread: Optional[float]
    typical_hr_drift: Optional[float]
    typical_fade_point: Optional[float]
    typical_avg_pace: Optional[float]
    typical_avg_hr: Optional[float]
    typical_execution_pattern: Optional[str]     # most common pattern


class HistoryEngine:
    """Stores sessions and computes personal baselines from history."""

    def __init__(self, athlete_id: str, db_path: Path = DB_PATH):
        self.athlete_id = athlete_id
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS workout_sessions (
                    session_id TEXT PRIMARY KEY,
                    athlete_id TEXT NOT NULL,
                    date TEXT NOT NULL,
                    sport TEXT NOT NULL,
                    workout_family TEXT,
                    workout_type TEXT NOT NULL,
                    workout_fingerprint TEXT,
                    workout_title TEXT,
                    duration_s REAL,
                    distance_m REAL,
                    interval_count INTEGER DEFAULT 0,
                    interval_distance_m REAL,
                    interval_duration_s REAL,
                    recovery_duration_s REAL,
                    avg_hard_pace REAL,
                    avg_hr REAL,
                    avg_cadence REAL,
                    elevation_gain_m REAL,
                    total_hard_work_duration_s REAL,
                    total_hard_work_distance_m REAL,
                    pace_spread REAL,
                    hr_drift REAL,
                    recovery_hr_increase REAL,
                    fade_point INTEGER,
                    execution_pattern TEXT,
                    fade_classification TEXT,
                    leg_feel TEXT,
                    satisfaction_rating INTEGER,
                    observations_json TEXT,
                    structured_json TEXT,
                    derived_json TEXT,
                    context_json TEXT,
                    athlete_input_json TEXT,
                    similarity_debug_json TEXT,
                    watch_for TEXT,
                    verdict_title TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            self._ensure_schema_columns(conn)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_hs_athlete_date ON workout_sessions(athlete_id, date)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_hs_type ON workout_sessions(athlete_id, sport, workout_type)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_hs_fingerprint ON workout_sessions(athlete_id, workout_fingerprint)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_hs_family ON workout_sessions(athlete_id, sport, workout_family)")
            conn.commit()
        self._backfill_from_legacy()
        self._backfill_fingerprints()

    def _ensure_schema_columns(self, conn: sqlite3.Connection) -> None:
        existing = {row[1] for row in conn.execute("PRAGMA table_info(workout_sessions)").fetchall()}
        if "workout_family" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN workout_family TEXT")
        if "workout_fingerprint" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN workout_fingerprint TEXT")
        if "interval_duration_s" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN interval_duration_s REAL")
        if "recovery_duration_s" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN recovery_duration_s REAL")
        if "elevation_gain_m" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN elevation_gain_m REAL")
        if "total_hard_work_duration_s" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN total_hard_work_duration_s REAL")
        if "total_hard_work_distance_m" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN total_hard_work_distance_m REAL")
        if "fade_classification" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN fade_classification TEXT")
        if "structured_json" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN structured_json TEXT")
        if "derived_json" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN derived_json TEXT")
        if "context_json" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN context_json TEXT")
        if "athlete_input_json" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN athlete_input_json TEXT")
        if "similarity_debug_json" not in existing:
            conn.execute("ALTER TABLE workout_sessions ADD COLUMN similarity_debug_json TEXT")

    def _backfill_fingerprints(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT session_id, sport, workout_type, workout_title, interval_count, interval_distance_m,
                      interval_duration_s, duration_s, recovery_hr_increase, workout_family, workout_fingerprint
                FROM workout_sessions
                WHERE athlete_id = ?
                  AND (workout_family IS NULL OR workout_fingerprint IS NULL)
                """,
                (self.athlete_id,),
            ).fetchall()

            for row in rows:
                workout_family = row["workout_family"] or classify_workout_family(row["workout_type"], row["workout_title"])
                fingerprint = row["workout_fingerprint"] or build_fingerprint_from_metrics(
                    sport=row["sport"],
                    workout_family=workout_family,
                    interval_count=row["interval_count"] or 0,
                    interval_distance_m=row["interval_distance_m"],
                    interval_duration_s=row["interval_duration_s"],
                    duration_s=row["duration_s"],
                    recovery_hr_increase=row["recovery_hr_increase"],
                )
                conn.execute(
                    "UPDATE workout_sessions SET workout_family = ?, workout_fingerprint = ? WHERE session_id = ?",
                    (workout_family, fingerprint, row["session_id"]),
                )
            conn.commit()

    def _backfill_from_legacy(self) -> None:
        """Copy historical data from the legacy workouts table into workout_sessions on first run."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            existing = conn.execute(
                "SELECT COUNT(*) FROM workout_sessions WHERE athlete_id = ?", (self.athlete_id,)
            ).fetchone()[0]

            # Check if legacy workouts table exists and has more data
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "workouts" not in tables:
                return
            legacy_count = conn.execute(
                "SELECT COUNT(*) FROM workouts WHERE athlete_id = ?", (self.athlete_id,)
            ).fetchone()[0]

            if existing >= legacy_count:
                return  # Already migrated or more data exists

            rows = conn.execute(
                "SELECT * FROM workouts WHERE athlete_id = ? ORDER BY date", (self.athlete_id,)
            ).fetchall()

            migrated = 0
            for row in rows:
                # Derive execution_pattern from pace_fade_total
                fade = row["pace_fade_total"]
                pattern = "faded" if (fade and fade > 5) else "mixed"

                conn.execute("""
                    INSERT OR IGNORE INTO workout_sessions (
                        session_id, athlete_id, date, sport, workout_type, workout_title,
                        duration_s, distance_m, interval_count,
                        avg_hard_pace, avg_hr, avg_cadence,
                        recovery_hr_increase, execution_pattern, created_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    row["workout_id"], row["athlete_id"], row["date"],
                    row["sport"], row["workout_type"],
                    f"{row['completed_intervals']}× {row['workout_type']}",
                    row["duration"], row["distance"],
                    row["completed_intervals"] or 0,
                    row["avg_hard_pace"], row["avg_hard_hr"], row["avg_cadence"],
                    row["recovery_hr_increase"],
                    pattern,
                    row["stored_at"] or row["date"],
                ))
                migrated += 1
            conn.commit()

    def session_exists_for_date(self, date_str: str, sport: str = "run") -> bool:
        """True if a structured session already exists for this athlete on the given date."""
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT 1 FROM workout_sessions
                WHERE athlete_id = ? AND date = ? AND sport = ? AND interval_count >= 3
                LIMIT 1
                """,
                (self.athlete_id, date_str, sport),
            ).fetchone()
        return row is not None

    def save_session(self, session: WorkoutSession) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO workout_sessions (
                    session_id, athlete_id, date, sport, workout_family, workout_type, workout_fingerprint, workout_title,
                    duration_s, distance_m, interval_count, interval_distance_m, interval_duration_s, recovery_duration_s,
                    avg_hard_pace, avg_hr, avg_cadence, elevation_gain_m, total_hard_work_duration_s, total_hard_work_distance_m, pace_spread, hr_drift,
                    recovery_hr_increase, fade_point, execution_pattern,
                    fade_classification, leg_feel, satisfaction_rating, observations_json, structured_json, derived_json, context_json,
                    athlete_input_json, similarity_debug_json, watch_for,
                    verdict_title, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                session.session_id, session.athlete_id, session.date,
                session.sport, session.workout_family, session.workout_type, session.workout_fingerprint, session.workout_title,
                session.duration_s, session.distance_m,
                session.interval_count, session.interval_distance_m, session.interval_duration_s, session.recovery_duration_s,
                session.avg_hard_pace, session.avg_hr, session.avg_cadence, session.elevation_gain_m,
                session.total_hard_work_duration_s, session.total_hard_work_distance_m,
                session.pace_spread, session.hr_drift, session.recovery_hr_increase,
                session.fade_point, session.execution_pattern,
                session.fade_classification, session.leg_feel, session.satisfaction_rating,
                session.observations_json, session.structured_json, session.derived_json, session.context_json,
                session.athlete_input_json, session.similarity_debug_json, session.watch_for, session.verdict_title,
                session.created_at,
            ))
            conn.commit()

    def delete_duplicate_sessions(self) -> int:
        """Delete duplicate session rows for this athlete, keeping earliest row per fingerprint."""
        with sqlite3.connect(self.db_path) as conn:
            before = conn.execute(
                "SELECT COUNT(*) FROM workout_sessions WHERE athlete_id = ?", (self.athlete_id,)
            ).fetchone()[0]

            conn.execute(
                """
                DELETE FROM workout_sessions
                WHERE athlete_id = ?
                  AND rowid NOT IN (
                    SELECT MIN(rowid)
                    FROM workout_sessions
                    WHERE athlete_id = ?
                    GROUP BY
                      athlete_id,
                      date,
                      sport,
                                            COALESCE(workout_fingerprint, ''),
                      workout_type,
                      COALESCE(interval_count, -1),
                      COALESCE(ROUND(duration_s, 1), -1),
                      COALESCE(ROUND(distance_m, 1), -1),
                      COALESCE(ROUND(interval_duration_s, 1), -1),
                      COALESCE(ROUND(avg_hard_pace, 1), -1),
                      COALESCE(ROUND(avg_hr, 1), -1),
                      COALESCE(ROUND(avg_cadence, 1), -1)
                  )
                """,
                (self.athlete_id, self.athlete_id),
            )

            after = conn.execute(
                "SELECT COUNT(*) FROM workout_sessions WHERE athlete_id = ?", (self.athlete_id,)
            ).fetchone()[0]
            conn.commit()

        return max(0, before - after)

    def find_similar(
        self,
        sport: str,
        workout_type: str,
        interval_count: int,
        interval_distance_m: Optional[float],
        interval_duration_s: Optional[float],
        limit: int = 10,
        workout_family: Optional[str] = None,
        workout_fingerprint: Optional[str] = None,
    ) -> List[WorkoutSession]:
        """Return similar past sessions using fingerprint-first tiered matching."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT * FROM workout_sessions
                WHERE athlete_id = ?
                ORDER BY date DESC
                LIMIT 100
            """, (self.athlete_id,)).fetchall()

        if not rows:
            return []

        fingerprint_matches = [r for r in rows if workout_fingerprint and r["workout_fingerprint"] == workout_fingerprint]
        if fingerprint_matches:
            return [self._row_to_session(r) for r in sorted(fingerprint_matches, key=lambda r: r["date"], reverse=True)[:limit]]

        shape_matches = [r for r in rows if self._matches_repetition_shape(r, interval_distance_m, interval_duration_s)]
        if shape_matches:
            scored = sorted(shape_matches, key=lambda r: (
                self._shape_match_score(r, interval_distance_m, interval_duration_s),
                r["date"],
            ), reverse=True)
            return [self._row_to_session(r) for r in scored[:limit]]

        family_matches = [r for r in rows if workout_family and r["workout_family"] == workout_family]
        if family_matches:
            scored = sorted(family_matches, key=lambda r: (
                self._family_match_score(r),
                r["date"],
            ), reverse=True)
            return [self._row_to_session(r) for r in scored[:limit]]

        legacy_matches = [r for r in rows if r["sport"] == sport and r["workout_type"] == workout_type]
        if legacy_matches:
            scored = sorted(legacy_matches, key=lambda r: (
                self._legacy_match_score(r, interval_count, interval_distance_m),
                r["date"],
            ), reverse=True)
            return [self._row_to_session(r) for r in scored[:limit]]

        return []

    @staticmethod
    def _matches_repetition_shape(row: sqlite3.Row, interval_distance_m: Optional[float], interval_duration_s: Optional[float]) -> bool:
        if interval_distance_m and row["interval_distance_m"]:
            pct_diff = abs(row["interval_distance_m"] - interval_distance_m) / interval_distance_m
            return pct_diff <= 0.15
        if interval_duration_s and row["interval_duration_s"]:
            pct_diff = abs(row["interval_duration_s"] - interval_duration_s) / interval_duration_s
            return pct_diff <= 0.15
        return False

    @staticmethod
    def _shape_match_score(row: sqlite3.Row, interval_distance_m: Optional[float], interval_duration_s: Optional[float]) -> float:
        score = 0.0
        if interval_distance_m and row["interval_distance_m"]:
            pct_diff = abs(row["interval_distance_m"] - interval_distance_m) / interval_distance_m
            score += max(0.0, 1.5 - pct_diff * 5)
        if interval_duration_s and row["interval_duration_s"]:
            pct_diff = abs(row["interval_duration_s"] - interval_duration_s) / interval_duration_s
            score += max(0.0, 1.5 - pct_diff * 5)
        return score

    @staticmethod
    def _family_match_score(row: sqlite3.Row) -> float:
        score = 0.0
        if row["sport"]:
            score += 0.5
        if row["workout_family"]:
            score += 1.0
        if row["interval_count"]:
            score += 0.25
        return score

    @staticmethod
    def _legacy_match_score(row: sqlite3.Row, interval_count: int, interval_distance_m: Optional[float]) -> float:
        score = 0.0
        if row["sport"]:
            score += 0.5
        if row["workout_type"]:
            score += 0.5
        if row["interval_count"] and interval_count:
            score += 0.5
        if interval_distance_m and row["interval_distance_m"]:
            pct_diff = abs(row["interval_distance_m"] - interval_distance_m) / interval_distance_m
            score += max(0.0, 0.5 - pct_diff)
        return score

    def compute_baselines(self, sessions: List[WorkoutSession], label: str) -> Optional[PersonalBaselines]:
        if len(sessions) < 3:
            return None

        def _median(vals: list) -> Optional[float]:
            clean = [v for v in vals if v is not None]
            return median(clean) if clean else None

        rec_hrs = [s.recovery_hr_increase for s in sessions]
        spreads = [s.pace_spread for s in sessions]
        drifts = [s.hr_drift for s in sessions]
        fades = [s.fade_point for s in sessions]
        paces = [s.avg_hard_pace for s in sessions]
        hrs = [s.avg_hr for s in sessions]

        # Most common execution pattern
        patterns = [s.execution_pattern for s in sessions if s.execution_pattern]
        typical_pattern = max(set(patterns), key=patterns.count) if patterns else None

        return PersonalBaselines(
            session_count=len(sessions),
            comparison_label=label,
            typical_recovery_hr_increase=_median(rec_hrs),
            typical_pace_spread=_median(spreads),
            typical_hr_drift=_median(drifts),
            typical_fade_point=_median(fades),
            typical_avg_pace=_median(paces),
            typical_avg_hr=_median(hrs),
            typical_execution_pattern=typical_pattern,
        )

    def get_sessions(self, limit: Optional[int] = None, sport: Optional[str] = None) -> List[WorkoutSession]:
        """Return stored sessions for this athlete."""
        query = "SELECT * FROM workout_sessions WHERE athlete_id = ?"
        params: list[Any] = [self.athlete_id]
        if sport:
            query += " AND sport = ?"
            params.append(sport)
        query += " ORDER BY date DESC"
        if limit:
            query += f" LIMIT {int(limit)}"

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, tuple(params)).fetchall()
        return [self._row_to_session(r) for r in rows]

    def baselines_by_workout_type(self, sport: Optional[str] = None) -> list[dict[str, Any]]:
        """Compute per-workout-type personal baselines from stored sessions."""
        sessions = self.get_sessions(sport=sport)
        by_type: dict[str, list[WorkoutSession]] = {}
        for s in sessions:
            key = f"{s.sport}:{s.workout_type}"
            by_type.setdefault(key, []).append(s)

        out: list[dict[str, Any]] = []
        for key, group in by_type.items():
            if len(group) < 3:
                continue
            sp, wt = key.split(":", 1)
            b = self.compute_baselines(group, f"your last {min(len(group), 10)} {wt} sessions")
            if not b:
                continue
            out.append({
                "sport": sp,
                "workout_type": wt,
                "session_count": b.session_count,
                "typical_cadence": round(median([g.avg_cadence for g in group if g.avg_cadence is not None]), 1)
                if any(g.avg_cadence is not None for g in group) else None,
                "typical_recovery_hr_increase": round(b.typical_recovery_hr_increase, 1) if b.typical_recovery_hr_increase is not None else None,
                "typical_pace_variability": round(b.typical_pace_spread, 1) if b.typical_pace_spread is not None else None,
                "typical_fade_point": round(b.typical_fade_point, 1) if b.typical_fade_point is not None else None,
                "typical_execution_pattern": b.typical_execution_pattern,
                "typical_interval_hr": round(b.typical_avg_hr, 1) if b.typical_avg_hr is not None else None,
                "typical_interval_pace": round(b.typical_avg_pace, 1) if b.typical_avg_pace is not None else None,
            })
        out.sort(key=lambda x: x["session_count"], reverse=True)
        return out

    def athlete_overview(self, sport: str = "run") -> dict[str, Any]:
        """Compute first-import style summary metrics from stored sessions."""
        sessions = self.get_sessions(sport=sport)
        if not sessions:
            return {
                "imported_runs": 0,
                "workout_types": {},
                "average_weekly_mileage_km": 0.0,
                "average_cadence": None,
                "longest_run_km": 0.0,
                "most_common_workout": None,
                "typical_recovery_hr": None,
                "typical_fade_point": None,
                "most_consistent_session_type": None,
                "fastest_interval_session": None,
            }

        # Counts by workout type
        workout_types: dict[str, int] = {}
        for s in sessions:
            workout_types[s.workout_type] = workout_types.get(s.workout_type, 0) + 1

        # Weekly mileage from available run distance data
        weekly_km: dict[tuple[int, int], float] = {}
        for s in sessions:
            if s.distance_m is None:
                continue
            d = datetime.fromisoformat(s.date)
            year, week, _ = d.isocalendar()
            weekly_km[(year, week)] = weekly_km.get((year, week), 0.0) + (s.distance_m / 1000.0)
        avg_weekly = round(sum(weekly_km.values()) / len(weekly_km), 1) if weekly_km else 0.0

        cad_vals = [s.avg_cadence for s in sessions if s.avg_cadence is not None]
        rec_vals = [s.recovery_hr_increase for s in sessions if s.recovery_hr_increase is not None]
        fade_vals = [s.fade_point for s in sessions if s.fade_point is not None]

        # Most consistent type = lowest median pace spread
        spread_by_type: dict[str, list[float]] = {}
        for s in sessions:
            if s.pace_spread is None:
                continue
            spread_by_type.setdefault(s.workout_type, []).append(s.pace_spread)
        consistent_type = None
        if spread_by_type:
            med_spreads = {k: median(v) for k, v in spread_by_type.items() if v}
            if med_spreads:
                consistent_type = min(med_spreads.items(), key=lambda kv: kv[1])[0]

        # Fastest interval session by avg hard pace (lower = faster)
        interval_sessions = [s for s in sessions if s.avg_hard_pace is not None and s.interval_count >= 3]
        fastest = None
        if interval_sessions:
            best = min(interval_sessions, key=lambda s: s.avg_hard_pace)
            fastest = {
                "date": best.date,
                "workout_title": best.workout_title,
                "avg_hard_pace": round(best.avg_hard_pace, 1) if best.avg_hard_pace is not None else None,
            }

        most_common = max(workout_types.items(), key=lambda kv: kv[1])[0] if workout_types else None
        longest_km = max((s.distance_m or 0) for s in sessions) / 1000.0

        return {
            "imported_runs": len(sessions),
            "workout_types": workout_types,
            "average_weekly_mileage_km": avg_weekly,
            "average_cadence": round(sum(cad_vals) / len(cad_vals), 1) if cad_vals else None,
            "longest_run_km": round(longest_km, 2),
            "most_common_workout": most_common,
            "typical_recovery_hr": round(median(rec_vals), 1) if rec_vals else None,
            "typical_fade_point": round(median(fade_vals), 1) if fade_vals else None,
            "most_consistent_session_type": consistent_type,
            "fastest_interval_session": fastest,
        }

    @staticmethod
    def _row_to_session(row: sqlite3.Row) -> WorkoutSession:
        return WorkoutSession(
            session_id=row["session_id"],
            athlete_id=row["athlete_id"],
            date=row["date"],
            sport=row["sport"],
            workout_family=row["workout_family"],
            workout_type=row["workout_type"],
            workout_fingerprint=row["workout_fingerprint"],
            workout_title=row["workout_title"] or "",
            duration_s=row["duration_s"],
            distance_m=row["distance_m"],
            interval_count=row["interval_count"] or 0,
            interval_distance_m=row["interval_distance_m"],
            interval_duration_s=row["interval_duration_s"],
            recovery_duration_s=row["recovery_duration_s"],
            avg_hard_pace=row["avg_hard_pace"],
            avg_hr=row["avg_hr"],
            avg_cadence=row["avg_cadence"],
            elevation_gain_m=row["elevation_gain_m"],
            total_hard_work_duration_s=row["total_hard_work_duration_s"],
            total_hard_work_distance_m=row["total_hard_work_distance_m"],
            pace_spread=row["pace_spread"],
            hr_drift=row["hr_drift"],
            recovery_hr_increase=row["recovery_hr_increase"],
            fade_point=row["fade_point"],
            execution_pattern=row["execution_pattern"],
            fade_classification=row["fade_classification"],
            leg_feel=row["leg_feel"],
            satisfaction_rating=row["satisfaction_rating"],
            observations_json=row["observations_json"],
            structured_json=row["structured_json"],
            derived_json=row["derived_json"],
            context_json=row["context_json"],
            athlete_input_json=row["athlete_input_json"],
            similarity_debug_json=row["similarity_debug_json"],
            watch_for=row["watch_for"],
            verdict_title=row["verdict_title"],
            created_at=row["created_at"],
        )


# ── Session builder helpers ────────────────────────────────────────────────

def classify_workout_family(
    workout_type: str,
    workout_title: Optional[str] = None,
    interval_distance_m: Optional[float] = None,
    interval_duration_s: Optional[float] = None,
    interval_count: int = 0,
    total_distance_m: Optional[float] = None,
    total_duration_s: Optional[float] = None,
) -> str:
    family = classify_running_family(
        interval_distance_m=interval_distance_m,
        interval_duration_s=interval_duration_s,
        repetitions=interval_count,
        total_distance_m=total_distance_m,
        total_duration_s=total_duration_s,
    )
    if family:
        return family

    text = f"{workout_type} {workout_title or ''}".lower()
    if any(token in text for token in ["vo2", "vo2_max", "interval", "hill", "speed"]):
        return "long_intervals"
    if any(token in text for token in ["threshold", "tempo", "steady", "progression"]):
        return "sustained_intervals"
    return "long_run_lt1"


def _format_rep_value(value: Optional[float], duration_seconds: Optional[float]) -> str:
    if value is not None and value > 0:
        if value >= 1000:
            km = round(value / 1000.0, 1)
            return f"{int(km) if km.is_integer() else km}km"
        meters = int(round(value / 25.0) * 25)
        return f"{meters}m"
    if duration_seconds is not None and duration_seconds > 0:
        seconds = int(round(duration_seconds / 5.0) * 5)
        if seconds % 60 == 0:
            minutes = seconds // 60
            return f"{minutes}min"
        return f"{seconds}s"
    return "unknown"


def _format_seconds(seconds: Optional[float]) -> str:
    if seconds is None or seconds <= 0:
        return "unknown"
    rounded = int(round(seconds / 5.0) * 5)
    if rounded % 60 == 0:
        return f"{rounded // 60}min"
    return f"{rounded}s"


def build_fingerprint_from_metrics(
    sport: str,
    workout_family: str,
    interval_count: int,
    interval_distance_m: Optional[float],
    interval_duration_s: Optional[float],
    duration_s: Optional[float],
    recovery_hr_increase: Optional[float] = None,
) -> str:
    rep_value = _format_rep_value(interval_distance_m, interval_duration_s)
    if rep_value == "unknown":
        rep_value = _format_rep_value(None, duration_s)
    parts = [sport.lower(), workout_family.lower(), f"{interval_count}x{rep_value}"]
    if recovery_hr_increase is not None:
        recovery = int(round(recovery_hr_increase / 5.0) * 5)
        parts.append(f"r{recovery}s")
    return "|".join(parts)

def build_session(
    activity: Any,
    hard_intervals: List[Any],
    recovery_intervals: List[Any],
    workout_title: str,
    workout_type: str,
    ranked_observations: list,
    watch_for: str,
    verdict_title: str,
    athlete_id: str = "user-default",
    leg_feel: Optional[str] = None,
    satisfaction_rating: Optional[int] = None,
    workout_family: Optional[str] = None,
    workout_fingerprint: Optional[str] = None,
    recovery_duration_s: Optional[float] = None,
    elevation_gain_m: Optional[float] = None,
    total_hard_work_duration_s: Optional[float] = None,
    total_hard_work_distance_m: Optional[float] = None,
    fade_classification: Optional[str] = None,
    structured: Optional[dict[str, Any]] = None,
    derived: Optional[dict[str, Any]] = None,
    context: Optional[dict[str, Any]] = None,
    athlete_input: Optional[dict[str, Any]] = None,
    similarity_debug: Optional[dict[str, Any]] = None,
) -> WorkoutSession:
    """Build a WorkoutSession from the analysis outputs."""
    paces = [i.avg_pace for i in hard_intervals if i.avg_pace is not None]
    hrs = [i.avg_hr for i in hard_intervals if i.avg_hr is not None]
    rec_hrs = [i.avg_hr for i in recovery_intervals if i.avg_hr is not None]
    cadences = [i.avg_cadence for i in hard_intervals if i.avg_cadence is not None]
    distances = [i.distance for i in hard_intervals if i.distance is not None and i.distance > 0]
    durations = [i.duration for i in hard_intervals if i.duration is not None and i.duration > 0]

    total_hard_distance = sum(distances) if distances else 0.0
    total_hard_duration = sum(durations) if durations else 0.0
    if total_hard_distance > 0 and total_hard_duration > 0:
        avg_pace = total_hard_duration / (total_hard_distance / 1000.0)
    else:
        avg_pace = sum(paces) / len(paces) if paces else None
    avg_hr = sum(hrs) / len(hrs) if hrs else None
    avg_cad = sum(cadences) / len(cadences) if cadences else None
    pace_spread = (max(paces) - min(paces)) if len(paces) >= 2 else None
    interval_dist = sorted(distances)[len(distances) // 2] if distances else None
    interval_duration = sorted(durations)[len(durations) // 2] if durations else None

    # HR drift: linear slope × (n-1)
    hr_drift = None
    if len(hrs) >= 3:
        n = len(hrs)
        avg_h = sum(hrs) / n
        x_mean = (n - 1) / 2
        sn = sum((i - x_mean) * (hrs[i] - avg_h) for i in range(n))
        sd = sum((i - x_mean) ** 2 for i in range(n))
        hr_drift = round((sn / sd) * (n - 1), 1) if sd > 0 else None

    # Recovery HR increase: same method
    rec_hr_increase = None
    if len(rec_hrs) >= 3:
        n = len(rec_hrs)
        avg_r = sum(rec_hrs) / n
        x_mean = (n - 1) / 2
        sn = sum((i - x_mean) * (rec_hrs[i] - avg_r) for i in range(n))
        sd = sum((i - x_mean) ** 2 for i in range(n))
        rec_hr_increase = round((sn / sd) * (n - 1), 1) if sd > 0 else None

    fade_point = _compute_fade_point(paces) if len(paces) >= 4 else None
    execution_pattern = _classify_execution(paces) if len(paces) >= 3 else None

    sport = getattr(getattr(activity, "sport", None), "value", str(getattr(activity, "sport", "run"))).lower()
    date_str = activity.start_time.date().isoformat() if activity.start_time else datetime.utcnow().date().isoformat()
    workout_family = workout_family or classify_workout_family(
        workout_type,
        workout_title,
        interval_distance_m=interval_dist,
        interval_duration_s=interval_duration,
        interval_count=len(hard_intervals),
        total_distance_m=getattr(activity, "distance", None),
        total_duration_s=getattr(activity, "duration", None),
    )
    workout_fingerprint = workout_fingerprint or build_fingerprint_from_metrics(
        sport=sport,
        workout_family=workout_family,
        interval_count=len(hard_intervals),
        interval_distance_m=interval_dist,
        interval_duration_s=interval_duration,
        duration_s=getattr(activity, "duration", None),
        recovery_hr_increase=rec_hr_increase,
    )

    obs_list = [{"rank": o.rank, "title": o.title, "text": o.text} for o in ranked_observations]

    return WorkoutSession(
        session_id=str(uuid.uuid4()),
        athlete_id=athlete_id,
        date=date_str,
        sport=sport,
        workout_family=workout_family,
        workout_type=workout_type,
        workout_fingerprint=workout_fingerprint,
        workout_title=workout_title,
        duration_s=getattr(activity, "duration", None),
        distance_m=getattr(activity, "distance", None),
        interval_count=len(hard_intervals),
        interval_distance_m=interval_dist,
        interval_duration_s=interval_duration,
        recovery_duration_s=recovery_duration_s,
        avg_hard_pace=avg_pace,
        avg_hr=avg_hr,
        avg_cadence=avg_cad,
        elevation_gain_m=elevation_gain_m,
        total_hard_work_duration_s=total_hard_work_duration_s,
        total_hard_work_distance_m=total_hard_work_distance_m,
        pace_spread=pace_spread,
        hr_drift=hr_drift,
        recovery_hr_increase=rec_hr_increase,
        fade_point=fade_point,
        execution_pattern=execution_pattern,
        fade_classification=fade_classification,
        leg_feel=leg_feel,
        satisfaction_rating=satisfaction_rating,
        observations_json=json.dumps(obs_list),
        structured_json=json.dumps(structured) if structured is not None else None,
        derived_json=json.dumps(derived) if derived is not None else None,
        context_json=json.dumps(context) if context is not None else None,
        athlete_input_json=json.dumps(athlete_input) if athlete_input is not None else None,
        similarity_debug_json=json.dumps(similarity_debug) if similarity_debug is not None else None,
        watch_for=watch_for,
        verdict_title=verdict_title,
    )


def _compute_fade_point(paces: List[float]) -> Optional[int]:
    """Return the index (1-based rep number) where a sustained fade begins, or None."""
    if len(paces) < 4:
        return None
    avg = sum(paces) / len(paces)
    # Find first rep after which paces are consistently slower than avg + 5 sec/km
    for i in range(1, len(paces) - 2):
        remaining = paces[i:]
        if len(remaining) >= 2 and sum(remaining) / len(remaining) > avg + 5:
            return i + 1  # 1-based
    return None


def _classify_execution(paces: List[float]) -> str:
    if not paces or len(paces) < 3:
        return "unknown"
    n = len(paces)
    spread = max(paces) - min(paces)
    third = max(1, n // 3)
    first_avg = sum(paces[:third]) / third
    last_avg = sum(paces[n - third:]) / third

    if spread <= 6:
        return "consistent"
    if last_avg < first_avg - 5:
        return "negative_split"
    if last_avg > first_avg + 8:
        return "positive_split"

    # Check for gradual fade
    x_mean = (n - 1) / 2
    avg = sum(paces) / n
    sn = sum((i - x_mean) * (paces[i] - avg) for i in range(n))
    sd = sum((i - x_mean) ** 2 for i in range(n))
    slope = sn / sd if sd > 0 else 0
    if slope > 2.5:
        return "faded"
    return "mixed"
