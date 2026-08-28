"""Deterministic running intelligence for workout understanding and comparison.

This module intentionally avoids ML and focuses on deterministic, inspectable
logic for: workout structure, pace patterning, fade/events, similarity ranking,
and top finding selection.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from statistics import median
from typing import Any, Optional


@dataclass
class RepMetrics:
    rep: int
    distance_m: Optional[float]
    duration_s: Optional[float]
    pace_s_per_km: Optional[float]
    hr_bpm: Optional[float]
    cadence_spm: Optional[float]
    elevation_gain_m: Optional[float]


@dataclass
class WorkoutStructure:
    sport: str
    workout_family: str
    warmup: dict[str, Optional[float]]
    work: dict[str, Optional[float]]
    recovery: dict[str, Optional[float]]
    cooldown: dict[str, Optional[float]]
    interval_distance_m: Optional[float]
    interval_duration_s: Optional[float]
    recovery_duration_s: Optional[float]
    repetitions: int
    total_hard_work_distance_m: Optional[float]
    total_hard_work_duration_s: Optional[float]
    reps: list[RepMetrics]


@dataclass
class PacePatternResult:
    classification: str
    details: str


@dataclass
class FadeResult:
    classification: str
    fade_point: Optional[int]
    details: str


@dataclass
class SimilarSession:
    session_id: str
    workout_title: str
    date: str
    workout_family: str
    similarity: float
    reasons: list[str]


def _safe_median(values: list[float | int | None]) -> Optional[float]:
    clean = [float(v) for v in values if v is not None]
    if not clean:
        return None
    return float(median(clean))


def _sum_or_none(values: list[float | int | None]) -> Optional[float]:
    clean = [float(v) for v in values if v is not None]
    if not clean:
        return None
    return float(sum(clean))


def classify_running_family(
    interval_distance_m: Optional[float],
    interval_duration_s: Optional[float],
    repetitions: int,
    total_distance_m: Optional[float],
    total_duration_s: Optional[float],
) -> str:
    """Classify running sessions into MVP families.

    Families:
    - short_intervals: 150-300m
    - medium_intervals: 300-600m
    - long_intervals: 700-1500m
    - sustained_intervals: 1500-4000m
    - long_run_lt1: continuous aerobic/longer duration
    """
    if interval_distance_m is not None and repetitions >= 3:
        d = interval_distance_m
        if 150 <= d <= 300:
            return "short_intervals"
        if 300 < d <= 600:
            return "medium_intervals"
        if 700 <= d <= 1500:
            return "long_intervals"
        if 1500 < d <= 4000:
            return "sustained_intervals"

    if interval_duration_s is not None and repetitions >= 3:
        t = interval_duration_s
        if 20 <= t <= 90:
            return "short_intervals"
        if 60 < t <= 180:
            return "medium_intervals"
        if 150 < t <= 420:
            return "long_intervals"
        if 360 < t <= 1500:
            return "sustained_intervals"

    # Default to long run/LT1 for continuous sessions.
    if (total_duration_s or 0) >= 3000 or (total_distance_m or 0) >= 12000:
        return "long_run_lt1"
    return "long_run_lt1"


def build_workout_structure(activity: Any, intervals: list[Any]) -> WorkoutStructure:
    sport = getattr(getattr(activity, "sport", None), "value", "run")

    hard = [i for i in intervals if str(getattr(i, "type", "")).lower() == "interval"]
    recovery = [i for i in intervals if str(getattr(i, "type", "")).lower() == "recovery"]
    warmup = [i for i in intervals if str(getattr(i, "type", "")).lower() == "warmup"]
    cooldown = [i for i in intervals if str(getattr(i, "type", "")).lower() == "cooldown"]

    reps = [
        RepMetrics(
            rep=int(getattr(i, "rep_number", 0) or 0),
            distance_m=getattr(i, "distance", None),
            duration_s=getattr(i, "duration", None),
            pace_s_per_km=getattr(i, "avg_pace", None),
            hr_bpm=getattr(i, "avg_hr", None),
            cadence_spm=getattr(i, "avg_cadence", None),
            elevation_gain_m=getattr(i, "elevation_gain", None),
        )
        for i in hard
    ]

    interval_distance = _safe_median([r.distance_m for r in reps])
    interval_duration = _safe_median([r.duration_s for r in reps])
    recovery_duration = _safe_median([getattr(i, "duration", None) for i in recovery])
    total_hard_distance = _sum_or_none([r.distance_m for r in reps])
    total_hard_duration = _sum_or_none([r.duration_s for r in reps])

    workout_family = classify_running_family(
        interval_distance_m=interval_distance,
        interval_duration_s=interval_duration,
        repetitions=len(reps),
        total_distance_m=getattr(activity, "distance", None),
        total_duration_s=getattr(activity, "duration", None),
    )

    def _section(items: list[Any]) -> dict[str, Optional[float]]:
        return {
            "count": float(len(items)) if items else 0.0,
            "duration_s": _sum_or_none([getattr(i, "duration", None) for i in items]),
            "distance_m": _sum_or_none([getattr(i, "distance", None) for i in items]),
            "avg_hr": _safe_median([getattr(i, "avg_hr", None) for i in items]),
            "avg_pace": _safe_median([getattr(i, "avg_pace", None) for i in items]),
        }

    return WorkoutStructure(
        sport=str(sport).lower(),
        workout_family=workout_family,
        warmup=_section(warmup),
        work=_section(hard),
        recovery=_section(recovery),
        cooldown=_section(cooldown),
        interval_distance_m=interval_distance,
        interval_duration_s=interval_duration,
        recovery_duration_s=recovery_duration,
        repetitions=len(reps),
        total_hard_work_distance_m=total_hard_distance,
        total_hard_work_duration_s=total_hard_duration,
        reps=reps,
    )


def classify_pace_pattern(paces: list[float]) -> PacePatternResult:
    if len(paces) < 4:
        return PacePatternResult("mixed", "Not enough repetitions for robust pattern detection.")

    spread = max(paces) - min(paces)
    n = len(paces)
    third = max(1, n // 3)
    first_avg = sum(paces[:third]) / third
    middle_avg = sum(paces[third : n - third]) / max(1, n - 2 * third)
    last_avg = sum(paces[n - third :]) / third

    # Pace is seconds/km, so lower is faster.
    if spread <= 6:
        return PacePatternResult("stable", "Reps were tightly grouped with very small pace spread.")

    if first_avg <= middle_avg - 8 and last_avg >= middle_avg + 6:
        return PacePatternResult("early_overpace", "Started unusually fast, then settled slower across the session.")

    if last_avg <= middle_avg - 5:
        return PacePatternResult("strong_finish", "Final block was meaningfully faster than the middle reps.")

    if last_avg >= middle_avg + 8 and middle_avg >= first_avg + 2:
        return PacePatternResult("late_fade", "Late-session pacing deterioration persisted across final reps.")

    # Linear slope for progressive/regressive detection.
    x_mean = (n - 1) / 2.0
    p_mean = sum(paces) / n
    cov = sum((i - x_mean) * (paces[i] - p_mean) for i in range(n))
    var = sum((i - x_mean) ** 2 for i in range(n))
    slope = cov / var if var > 0 else 0.0

    if slope <= -1.8:
        return PacePatternResult("progressive", "Pace improved progressively across the full rep sequence.")
    if slope >= 1.8:
        return PacePatternResult("regressive", "Pace regressed progressively across the full rep sequence.")

    # Oscillation signal: frequent direction changes with large swings.
    moves = [paces[i + 1] - paces[i] for i in range(n - 1)]
    sign_changes = 0
    for i in range(len(moves) - 1):
        if moves[i] == 0 or moves[i + 1] == 0:
            continue
        if (moves[i] > 0) != (moves[i + 1] > 0):
            sign_changes += 1
    if sign_changes >= max(3, (n - 1) // 3) and spread >= 10:
        return PacePatternResult("inconsistent_oscillating", "Execution oscillated repeatedly rather than trending cleanly.")

    return PacePatternResult("mixed", "Session showed mixed behavior without a single dominant pacing pattern.")


def detect_fade_and_events(reps: list[RepMetrics]) -> tuple[FadeResult, list[dict[str, Any]]]:
    # Preserve actual rep numbers — don't use idx+1 which breaks if any rep has no pace
    valid = [(r.rep, r.pace_s_per_km) for r in reps if r.pace_s_per_km is not None]
    events: list[dict[str, Any]] = []

    if len(valid) < 5:
        return FadeResult("no_clear_fade", None, "Insufficient rep count for sustained fade detection."), events

    rep_nums = [v[0] for v in valid]
    paces = [v[1] for v in valid]
    n = len(paces)
    baseline_end = max(2, n // 3)
    baseline = sum(paces[:baseline_end]) / baseline_end

    # Isolated slow rep: current is very slow AND next immediately rebounds
    for idx in range(1, n - 1):
        pace = paces[idx]
        next_pace = paces[idx + 1]
        if pace >= baseline + 12 and next_pace <= baseline + 5:
            events.append({
                "rep": rep_nums[idx],  # actual rep number from the interval engine
                "type": "isolated_slow_rep",
                "details": "Single slow rep followed by immediate rebound.",
                "exclude_from_fade": True,
            })

    # Additional anomaly checks (distance/elevation/cadence/HR).
    dist_med = _safe_median([r.distance_m for r in reps])
    elev_med = _safe_median([r.elevation_gain_m for r in reps])
    cad_med = _safe_median([r.cadence_spm for r in reps])
    hr_med = _safe_median([r.hr_bpm for r in reps])

    for r in reps:
        if r.rep <= 0:
            continue
        if dist_med is not None and r.distance_m is not None:
            if abs(r.distance_m - dist_med) > max(20.0, dist_med * 0.08):
                events.append(
                    {
                        "rep": r.rep,
                        "type": "unusual_lap_distance",
                        "details": "Lap distance deviated from typical repetition distance.",
                        "exclude_from_fade": True,
                    }
                )
        if elev_med is not None and r.elevation_gain_m is not None and r.elevation_gain_m > elev_med + 8:
            events.append(
                {
                    "rep": r.rep,
                    "type": "unusual_elevation",
                    "details": "Elevation gain was unusually high for this repetition.",
                    "exclude_from_fade": False,
                }
            )
        if cad_med is not None and r.cadence_spm is not None and abs(r.cadence_spm - cad_med) >= 7:
            events.append(
                {
                    "rep": r.rep,
                    "type": "unusual_cadence",
                    "details": "Cadence differed meaningfully from session norm.",
                    "exclude_from_fade": False,
                }
            )
        if hr_med is not None and r.hr_bpm is not None and abs(r.hr_bpm - hr_med) >= 10:
            events.append(
                {
                    "rep": r.rep,
                    "type": "unusual_hr_response",
                    "details": "Heart-rate response differed from session norm.",
                    "exclude_from_fade": False,
                }
            )

    # Early-overpace check.
    first_block = paces[:baseline_end]
    later_block = paces[baseline_end:]
    if first_block and later_block:
        if (sum(first_block) / len(first_block)) <= (sum(later_block) / len(later_block)) - 8:
            early_overpace = True
        else:
            early_overpace = False
    else:
        early_overpace = False

    anomaly_reps = {e["rep"] for e in events if e.get("exclude_from_fade")}
    fade_point: Optional[int] = None
    for idx in range(baseline_end, n - 2):
        actual_rep = rep_nums[idx]  # use actual rep number, not idx+1
        if actual_rep in anomaly_reps:
            continue
        window = paces[idx : min(n, idx + 4)]
        slower = [v for v in window if v >= baseline + 8]
        if len(slower) >= 3:
            rebound = idx + 1 < n and paces[idx + 1] <= baseline + 4
            if not rebound:
                fade_point = actual_rep
                break

    if fade_point is not None:
        return (
            FadeResult("sustained_fade", fade_point, "Performance deterioration persisted across subsequent reps."),
            events,
        )

    if any(e["type"] == "isolated_slow_rep" for e in events):
        return (
            FadeResult("isolated_anomaly", None, "Detected one-off pace disruptions without sustained deterioration."),
            events,
        )

    if early_overpace:
        return (
            FadeResult("early_overpace", None, "Session started aggressively and then normalized."),
            events,
        )

    return FadeResult("no_clear_fade", None, "No sustained fade pattern was detected."), events


def _normalize_diff(a: Optional[float], b: Optional[float], floor: float = 1.0) -> float:
    if a is None or b is None:
        return 1.0
    denom = max(abs(a), abs(b), floor)
    return min(1.0, abs(a - b) / denom)


def _weighted_similarity(weights: dict[str, float], diffs: dict[str, float], penalty: float = 0.0) -> float:
    total_weight = sum(weights.values())
    if total_weight <= 0:
        return 0.0
    weighted_diff = sum(weights[k] * diffs.get(k, 1.0) for k in weights)
    similarity = max(0.0, 1.0 - (weighted_diff / total_weight) - penalty)
    return round(similarity * 100.0, 1)


def similarity_weights(family: str, interval_distance_m: Optional[float]) -> dict[str, float]:
    if family == "short_intervals":
        return {
            "interval_distance": 3.0,
            "recovery_duration": 2.2,
            "interval_duration": 2.2,
            "total_hard_duration": 1.2,
            "repetitions": 1.0,
            "avg_hr": 0.4,
        }
    if family == "medium_intervals":
        return {
            "interval_distance": 3.0,
            "recovery_duration": 2.4,
            "interval_duration": 2.2,
            "total_hard_duration": 1.2,
            "repetitions": 1.2,
            "avg_hr": 0.8,
        }
    if family == "long_intervals":
        return {
            "interval_distance": 3.0,
            "interval_duration": 3.0,
            "total_hard_duration": 2.2,
            "recovery_duration": 2.0,
            "repetitions": 1.3,
            "avg_hr": 1.0,
        }
    if family == "sustained_intervals":
        return {
            "interval_duration": 3.0,
            "interval_distance": 2.6,
            "total_hard_duration": 2.2,
            "recovery_duration": 2.0,
            "repetitions": 1.0,
            "avg_hr": 1.0,
        }
    # long_run_lt1
    return {
        "total_duration": 3.0,
        "total_distance": 3.0,
        "avg_hr": 2.2,
        "avg_pace": 2.0,
        "elevation": 1.2,
    }


def is_structurally_comparable(family_a: str, family_b: str) -> bool:
    if family_a == family_b:
        return True
    sustained = {"long_intervals", "sustained_intervals"}
    if family_a in sustained and family_b in sustained:
        return True
    return False


def _canonical_family(raw_family: str, session: Any) -> str:
    family = (raw_family or "").strip().lower().replace("-", "_").replace(" ", "_")
    canonical = {
        "short_intervals",
        "medium_intervals",
        "long_intervals",
        "sustained_intervals",
        "long_run_lt1",
    }
    if family in canonical:
        return family

    interval_distance_m = getattr(session, "interval_distance_m", None)
    interval_duration_s = getattr(session, "interval_duration_s", None)
    interval_count = getattr(session, "interval_count", None)
    total_distance_m = getattr(session, "distance_m", None)
    total_duration_s = getattr(session, "duration_s", None)

    if any(token in family for token in {"vo2", "interval"}):
        if interval_distance_m is not None or interval_duration_s is not None:
            return classify_running_family(
                interval_distance_m=interval_distance_m,
                interval_duration_s=interval_duration_s,
                repetitions=interval_count,
                total_distance_m=total_distance_m,
                total_duration_s=total_duration_s,
            )
        if (interval_count or 0) >= 8:
            return "short_intervals"
        if (interval_count or 0) >= 4:
            return "medium_intervals"
        return "medium_intervals"

    if "threshold" in family:
        if interval_distance_m is not None or interval_duration_s is not None:
            return classify_running_family(
                interval_distance_m=interval_distance_m,
                interval_duration_s=interval_duration_s,
                repetitions=interval_count,
                total_distance_m=total_distance_m,
                total_duration_s=total_duration_s,
            )
        return "medium_intervals"

    if any(token in family for token in {"endurance", "easy", "long"}):
        return "long_run_lt1"

    if interval_distance_m is not None or interval_duration_s is not None:
        return classify_running_family(
            interval_distance_m=interval_distance_m,
            interval_duration_s=interval_duration_s,
            repetitions=interval_count,
            total_distance_m=total_distance_m,
            total_duration_s=total_duration_s,
        )

    return family


def rank_similar_sessions(today: dict[str, Any], historical_sessions: list[Any], top_n: int = 6) -> list[SimilarSession]:
    family = str(today.get("workout_family") or "")
    weights = similarity_weights(family, today.get("interval_distance_m"))

    # Hard-filter sessions where pace deviates > 45 sec/km from today — not a meaningful comparison
    today_pace = today.get("avg_hard_pace")

    ranked: list[SimilarSession] = []

    for s in historical_sessions:
        sport = str(getattr(s, "sport", "run") or "run").lower()
        if sport != "run":
            continue

        candidate_family = _canonical_family(str(getattr(s, "workout_family", "") or ""), s)
        if not is_structurally_comparable(family, candidate_family):
            continue

        # Skip sessions whose pace is too far from today — not a meaningful comparison
        s_pace = getattr(s, "avg_hard_pace", None)
        if today_pace is not None and s_pace is not None and abs(s_pace - today_pace) > 45:
            continue

        diffs = {
            "interval_distance": _normalize_diff(today.get("interval_distance_m"), getattr(s, "interval_distance_m", None), floor=100.0),
            "interval_duration": _normalize_diff(today.get("interval_duration_s"), getattr(s, "interval_duration_s", None), floor=30.0),
            "recovery_duration": _normalize_diff(today.get("recovery_duration_s"), getattr(s, "recovery_duration_s", None), floor=20.0),
            "total_hard_duration": _normalize_diff(today.get("total_hard_work_duration_s"), getattr(s, "total_hard_work_duration_s", None), floor=60.0),
            "repetitions": _normalize_diff(today.get("repetitions"), getattr(s, "interval_count", None), floor=1.0),
            "avg_hr": _normalize_diff(today.get("avg_hr"), getattr(s, "avg_hr", None), floor=10.0),
            "total_duration": _normalize_diff(today.get("total_duration_s"), getattr(s, "duration_s", None), floor=600.0),
            "total_distance": _normalize_diff(today.get("total_distance_m"), getattr(s, "distance_m", None), floor=1000.0),
            "avg_pace": _normalize_diff(today.get("avg_hard_pace"), getattr(s, "avg_hard_pace", None), floor=20.0),
            "elevation": _normalize_diff(today.get("elevation_gain_m"), getattr(s, "elevation_gain_m", None), floor=10.0),
        }

        cross_family_penalty = 0.0 if family == candidate_family else 0.08
        similarity = _weighted_similarity(weights, diffs, penalty=cross_family_penalty)

        reasons: list[str] = []
        if diffs["interval_distance"] <= 0.15:
            reasons.append("Similar repetition distance")
        if diffs["interval_duration"] <= 0.2:
            reasons.append("Similar repetition duration")
        if diffs["recovery_duration"] <= 0.25:
            reasons.append("Similar recovery profile")
        if diffs["total_hard_duration"] <= 0.25:
            reasons.append("Similar hard-work volume")
        if not reasons:
            reasons.append("Comparable workout family")

        ranked.append(
            SimilarSession(
                session_id=str(getattr(s, "session_id", "")),
                workout_title=str(getattr(s, "workout_title", "Unknown")),
                date=str(getattr(s, "date", "")),
                workout_family=candidate_family,
                similarity=similarity,
                reasons=reasons,
            )
        )

    ranked.sort(key=lambda x: x.similarity, reverse=True)

    # Deduplicate by date — keep one entry per calendar day (highest similarity)
    seen_dates: dict[str, SimilarSession] = {}
    for item in ranked:
        date_key = str(item.date)[:10]
        if date_key not in seen_dates or item.similarity > seen_dates[date_key].similarity:
            seen_dates[date_key] = item
    ranked = sorted(seen_dates.values(), key=lambda x: x.similarity, reverse=True)

    return ranked[:top_n]


def build_recent_training_context(reference_date: date, historical_sessions: list[Any]) -> dict[str, Any]:
    windows = {1: [], 3: [], 7: [], 14: []}
    for s in historical_sessions:
        # Skip sessions without meaningful distance — they inflate context windows
        if not (getattr(s, "distance_m", None) or 0) > 0:
            continue
        try:
            d = date.fromisoformat(str(getattr(s, "date", ""))[:10])
        except Exception:
            continue
        day_delta = (reference_date - d).days
        if day_delta <= 0:  # exclude today itself
            continue
        for w in windows:
            if day_delta <= w:
                windows[w].append(s)

    out: dict[str, Any] = {}
    for w, items in windows.items():
        # Deduplicate by date so one real day = one entry, not N imported duplicates
        seen: dict[str, Any] = {}
        for i in items:
            dk = str(getattr(i, "date", "") or "")[:10]
            # keep the session with the largest distance for that date (most complete record)
            if dk not in seen or (getattr(i, "distance_m", 0) or 0) > (getattr(seen[dk], "distance_m", 0) or 0):
                seen[dk] = i
        deduped = list(seen.values())

        run_distance_km = sum((getattr(i, "distance_m", 0.0) or 0.0) for i in deduped) / 1000.0
        hard_count = sum(1 for i in deduped if (getattr(i, "interval_count", 0) or 0) >= 4)
        rest_days = max(0, w - len(deduped))
        out[f"previous_{w}d"] = {
            "session_count": len(deduped),
            "run_distance_km": round(run_distance_km, 1),
            "hard_sessions": hard_count,
            "rest_days": rest_days,
            "long_runs": sum(1 for i in deduped if (getattr(i, "distance_m", 0.0) or 0.0) >= 18000),
            "interval_sessions": sum(1 for i in deduped if (getattr(i, "interval_count", 0) or 0) >= 3),
        }
    return out


def derive_interval_quality_labels(paces: list[float]) -> str:
    if len(paces) < 3:
        return "some variation"
    spread = max(paces) - min(paces)
    if spread <= 6:
        return "very consistent"
    if spread <= 12:
        return "mostly consistent"
    if spread <= 20:
        return "some variation"
    return "highly variable"


def build_top_findings(
    structure: WorkoutStructure,
    pace_pattern: PacePatternResult,
    fade_result: FadeResult,
    historical_avg: dict[str, Optional[float]],
    recent_context: dict[str, Any],
) -> list[dict[str, Any]]:
    reps = structure.reps
    paces = [r.pace_s_per_km for r in reps if r.pace_s_per_km is not None]
    hrs = [r.hr_bpm for r in reps if r.hr_bpm is not None]
    candidates: list[dict[str, Any]] = []

    hist_pace = historical_avg.get("avg_hard_pace")
    hist_hr = historical_avg.get("avg_hr")
    hist_fade = historical_avg.get("avg_fade_point")
    hist_spread = historical_avg.get("avg_pace_spread")
    has_history = hist_pace is not None

    today_pace = sum(paces) / len(paces) if paces else None
    today_hr = sum(hrs) / len(hrs) if hrs else None

    # ── 1. Pace-HR relationship (highest priority when history exists) ──────────
    if has_history and today_pace is not None:
        pace_delta = hist_pace - today_pace  # positive = faster today
        hr_delta = (today_hr - hist_hr) if (today_hr and hist_hr) else None

        if abs(pace_delta) >= 4:
            faster = pace_delta > 0
            if faster and hr_delta is not None and hr_delta <= 1:
                candidates.append({
                    "theme": "efficiency",
                    "importance": 0.97,
                    "text": f"You were {abs(round(pace_delta))} sec/km faster than your recent comparable sessions at essentially the same HR — a meaningful efficiency gain.",
                    "evidence": f"Pace: {_fmt_pace(today_pace)} vs baseline {_fmt_pace(hist_pace)} · HR: {round(today_hr) if today_hr else '—'} vs {round(hist_hr) if hist_hr else '—'} bpm",
                })
            elif faster and hr_delta is not None and hr_delta >= 5:
                candidates.append({
                    "theme": "efficiency",
                    "importance": 0.90,
                    "text": f"You were {abs(round(pace_delta))} sec/km faster, but HR was {round(hr_delta)} bpm higher than usual — faster, but at a higher cardiovascular cost.",
                    "evidence": f"Pace: {_fmt_pace(today_pace)} vs baseline {_fmt_pace(hist_pace)} · HR: {round(today_hr) if today_hr else '—'} vs {round(hist_hr) if hist_hr else '—'} bpm",
                })
            elif faster:
                candidates.append({
                    "theme": "performance",
                    "importance": 0.89,
                    "text": f"You were {abs(round(pace_delta))} sec/km faster than your recent comparable sessions.",
                    "evidence": f"Today: {_fmt_pace(today_pace)} · Baseline: {_fmt_pace(hist_pace)}",
                })
            else:
                candidates.append({
                    "theme": "performance",
                    "importance": 0.86,
                    "text": f"Today's pace was {abs(round(pace_delta))} sec/km slower than your recent comparable sessions.",
                    "evidence": f"Today: {_fmt_pace(today_pace)} · Baseline: {_fmt_pace(hist_pace)}",
                })
        elif hr_delta is not None and hr_delta <= -3 and today_pace is not None:
            # Same pace, lower HR = efficiency
            candidates.append({
                "theme": "efficiency",
                "importance": 0.93,
                "text": f"Same pace at {abs(round(hr_delta))} bpm lower HR — a positive cardiovascular efficiency signal.",
                "evidence": f"Pace: {_fmt_pace(today_pace)} · HR: {round(today_hr) if today_hr else '—'} vs {round(hist_hr) if hist_hr else '—'} bpm",
            })
        elif hr_delta is not None and hr_delta >= 5:
            candidates.append({
                "theme": "efficiency",
                "importance": 0.84,
                "text": f"Similar pace at {round(hr_delta)} bpm higher HR than usual — same output at a higher cardiovascular cost.",
                "evidence": f"Pace: {_fmt_pace(today_pace)} · HR: {round(today_hr) if today_hr else '—'} vs {round(hist_hr) if hist_hr else '—'} bpm",
            })
        # else: pace and HR both similar — not worth surfacing on its own

    # ── 2. Execution consistency vs history ──────────────────────────────────────
    if paces and hist_spread is not None:
        today_spread = max(paces) - min(paces) if len(paces) >= 2 else None
        if today_spread is not None:
            spread_delta = today_spread - hist_spread
            if spread_delta <= -6:
                candidates.append({
                    "theme": "execution",
                    "importance": 0.88,
                    "text": f"Pacing was more consistent than usual — {round(today_spread)} sec/km spread vs your typical {round(hist_spread)} sec/km.",
                    "evidence": "Pace consistency comparison",
                })
            elif spread_delta >= 8:
                candidates.append({
                    "theme": "execution",
                    "importance": 0.85,
                    "text": f"Less consistent execution than usual — {round(today_spread)} sec/km spread vs your typical {round(hist_spread)} sec/km.",
                    "evidence": "Pace consistency comparison",
                })
    elif paces and not has_history:
        # Without history, surface execution shape only if distinctive
        shape = pace_pattern.classification
        if shape in ("progressive", "early_overpace", "stable"):
            label = {"progressive": "progressively improving", "early_overpace": "started too fast then settled", "stable": "very consistent"}.get(shape, shape.replace("_", " "))
            candidates.append({
                "theme": "execution",
                "importance": 0.80,
                "text": f"Execution pattern was {label} — {derive_interval_quality_labels(paces)}.",
                "evidence": pace_pattern.details,
            })

    # ── 3. Fade vs history ───────────────────────────────────────────────────────
    if fade_result.classification == "sustained_fade" and fade_result.fade_point is not None:
        if hist_fade is not None:
            fp = fade_result.fade_point
            if fp > hist_fade + 1:
                candidates.append({
                    "theme": "durability",
                    "importance": 0.91,
                    "text": f"You sustained the quality deeper than usual — fade appeared at rep {fp}, compared to rep {round(hist_fade)} in your comparable sessions.",
                    "evidence": "Fade point comparison",
                })
            elif fp < hist_fade - 1:
                candidates.append({
                    "theme": "durability",
                    "importance": 0.89,
                    "text": f"Fade appeared earlier than usual at rep {fp}, compared to rep {round(hist_fade)} in your comparable sessions.",
                    "evidence": "Fade point comparison",
                })
            else:
                candidates.append({
                    "theme": "durability",
                    "importance": 0.82,
                    "text": f"Pace faded from rep {fp} — similar to your typical fade point around rep {round(hist_fade)}.",
                    "evidence": "Fade point comparison",
                })
        else:
            candidates.append({
                "theme": "durability",
                "importance": 0.83,
                "text": f"A sustained fade began around rep {fade_result.fade_point}.",
                "evidence": fade_result.details,
            })

    # ── 4. Isolated events (only if not already the main story) ─────────────────
    if fade_result.classification == "isolated_anomaly" and not any(f["theme"] == "events" for f in candidates):
        candidates.append({
            "theme": "events",
            "importance": 0.75,
            "text": "One interval was unusually slow but immediately rebounded — treated as an isolated event, not a fade.",
            "evidence": fade_result.details,
        })

    # ── 5. No meaningful change (only if no other strong findings) ───────────────
    if has_history and not candidates:
        candidates.append({
            "theme": "execution",
            "importance": 0.60,
            "text": "No meaningful change detected — today's performance was in line with your recent comparable sessions.",
            "evidence": "Historical comparison",
        })

    # Sort by importance, cap at 3, only include findings that clear a minimum bar
    candidates.sort(key=lambda x: x["importance"], reverse=True)
    # Only include findings with importance >= 0.75 unless we have nothing else
    meaningful = [f for f in candidates if f["importance"] >= 0.75]
    return (meaningful if meaningful else candidates)[:3]


def _fmt_pace(secs: Optional[float]) -> str:
    if secs is None:
        return "—"
    s = round(secs)
    return f"{s // 60}:{s % 60:02d}/km"


def recommendation_from_findings(findings: list[dict[str, Any]]) -> str:
    if not findings:
        return "No specific adjustment needed."

    joined = " ".join(f.get("text", "").lower() for f in findings)
    if "sustained fade" in joined or "fade appeared earlier" in joined:
        return "Watch whether the fade point continues to move later in your next comparable session."
    if "isolated" in joined or "unusual slow" in joined:
        return "If that anomalous rep was external (traffic, terrain, disruption), annotate it so future comparisons can exclude it."
    if "efficiency" in joined and "lower hr" in joined:
        return "See whether this pace-HR efficiency pattern repeats in your next similar workout."
    if "faster" in joined and "cost" in joined:
        return "See whether you can reproduce today's faster pace with HR closer to your usual range."
    if "no meaningful change" in joined:
        return "Today's session matched your baseline closely. Watch whether any trend emerges over the next few comparable sessions."
    return "Watch whether today's pattern repeats in your next comparable session."


def structure_to_dict(structure: WorkoutStructure) -> dict[str, Any]:
    return asdict(structure)
