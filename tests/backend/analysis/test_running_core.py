"""Validation tests per the second-pass requirements document."""

import pytest
from backend.analysis.running_core import (
    RepMetrics,
    classify_pace_pattern,
    detect_fade_and_events,
    rank_similar_sessions,
    build_top_findings,
    WorkoutStructure,
    PacePatternResult,
    FadeResult,
)


def _rep(rep, pace):
    return RepMetrics(rep=rep, distance_m=400.0, duration_s=pace * 0.4,
                      pace_s_per_km=pace, hr_bpm=170.0, cadence_spm=88.0, elevation_gain_m=0)


# ── A/B/C: structural similarity ─────────────────────────────────────────────

def _session(distance_m, count, pace, date, family="medium_intervals"):
    from dataclasses import dataclass

    @dataclass
    class S:
        session_id: str
        workout_title: str
        sport: str
        workout_family: str
        interval_distance_m: float
        interval_duration_s: float
        recovery_duration_s: float
        interval_count: int
        total_hard_work_duration_s: float
        duration_s: float
        distance_m: float
        avg_hr: float
        avg_hard_pace: float
        elevation_gain_m: None
        pace_spread: None
        fade_point: None
        date: str

    return S(
        session_id=f"{date}-{count}",
        workout_title=f"{count}×{int(distance_m)}m",
        sport="run",
        workout_family=family,
        interval_distance_m=distance_m,
        interval_duration_s=91.0,
        recovery_duration_s=45.0,
        interval_count=count,
        total_hard_work_duration_s=91.0 * count,
        duration_s=4700.0,
        distance_m=distance_m * count,
        avg_hr=172.0,
        avg_hard_pace=pace,
        elevation_gain_m=None,
        pace_spread=None,
        fade_point=None,
        date=date,
    )


def _today(distance_m=400.0, count=16):
    return {
        "workout_family": "medium_intervals",
        "interval_distance_m": distance_m,
        "interval_duration_s": 91.0,
        "recovery_duration_s": 45.0,
        "repetitions": count,
        "total_hard_work_duration_s": 91.0 * count,
        "total_duration_s": 4700.0,
        "total_distance_m": distance_m * count,
        "avg_hr": 173.0,
        "avg_hard_pace": 229.0,
        "elevation_gain_m": None,
    }


def test_A_16x400_compares_to_15x400():
    sessions = [_session(400.0, 15, 231.0, "2026-07-15")]
    ranked = rank_similar_sessions(_today(400.0, 16), sessions, top_n=6)
    assert len(ranked) == 1
    assert ranked[0].similarity > 50


def test_B_16x400_compares_to_12x400():
    sessions = [_session(400.0, 12, 231.0, "2026-07-15")]
    ranked = rank_similar_sessions(_today(400.0, 16), sessions, top_n=6)
    assert len(ranked) == 1
    assert ranked[0].similarity > 30


def test_C_16x400_vs_16x800_has_much_lower_similarity():
    s400 = [_session(400.0, 16, 229.0, "2026-07-01")]
    s800 = [_session(800.0, 16, 229.0, "2026-06-01", family="long_intervals")]
    r400 = rank_similar_sessions(_today(400.0, 16), s400, top_n=6)
    r800 = rank_similar_sessions(_today(400.0, 16), s800, top_n=6)
    # 800m sessions should match far less than 400m sessions
    sim_400 = r400[0].similarity if r400 else 0
    sim_800 = r800[0].similarity if r800 else 0
    assert sim_400 > sim_800 + 15, f"400m sim={sim_400}, 800m sim={sim_800}"


# ── D/E: event detection uses correct rep numbers ────────────────────────────

def test_D_isolated_slow_rep_assigned_to_correct_rep():
    """Rep 7 slow + Rep 8 immediately rebounds → event rep = 7, not 8."""
    reps = [_rep(i, 230.0) for i in range(1, 17)]
    reps[6] = _rep(7, 280.0)   # rep 7 is slow (idx=6)
    reps[7] = _rep(8, 228.0)   # rep 8 rebounds (idx=7)
    _, events = detect_fade_and_events(reps)
    isolated = [e for e in events if e["type"] == "isolated_slow_rep"]
    assert len(isolated) >= 1
    assert isolated[0]["rep"] == 7, f"Expected rep 7, got {isolated[0]['rep']}"


def test_E_isolated_slow_rep_is_not_a_fade():
    """Rep 7 slow + Rep 8 rebound + rest normal → classification = isolated_anomaly, not sustained_fade."""
    reps = [_rep(i, 230.0) for i in range(1, 17)]
    reps[6] = _rep(7, 285.0)  # one slow rep
    reps[7] = _rep(8, 228.0)  # immediate rebound
    result, _ = detect_fade_and_events(reps)
    assert result.classification != "sustained_fade", "Isolated rebound should not be classified as fade"


# ── F: sustained fade detection ──────────────────────────────────────────────

def test_F_progressive_slowdown_detects_fade():
    """Reps 10–13 progressively slower → sustained fade around rep 10."""
    reps = [_rep(i, 230.0) for i in range(1, 17)]
    for i, pace in enumerate([240, 245, 249, 253], start=9):
        reps[i] = _rep(i + 1, pace)
    result, _ = detect_fade_and_events(reps)
    assert result.classification == "sustained_fade"
    assert result.fade_point is not None
    assert 9 <= result.fade_point <= 12


# ── G/H/I: interpretation matrix ─────────────────────────────────────────────

def _hist_avg(pace, hr, spread=None, fade=None):
    return {
        "avg_hard_pace": pace,
        "avg_hr": hr,
        "avg_pace_spread": spread,
        "avg_fade_point": fade,
    }


def _structure(paces, hrs):
    reps = [_rep(i + 1, p) for i, p in enumerate(paces)]
    for i, h in enumerate(hrs):
        reps[i].hr_bpm = h
    return WorkoutStructure(
        sport="run", workout_family="medium_intervals",
        warmup={}, work={}, recovery={}, cooldown={},
        interval_distance_m=400.0, interval_duration_s=91.0,
        recovery_duration_s=45.0, repetitions=len(reps),
        total_hard_work_distance_m=400.0 * len(reps),
        total_hard_work_duration_s=91.0 * len(reps),
        reps=reps,
    )


def test_G_faster_higher_hr_not_automatically_improvement():
    """Faster pace + higher HR → should not produce 'improvement' language, should note cost."""
    paces = [225.0] * 10  # today: 3:45
    hrs = [176.0] * 10    # today: 176 bpm
    structure = _structure(paces, hrs)
    findings = build_top_findings(
        structure=structure,
        pace_pattern=PacePatternResult("stable", ""),
        fade_result=FadeResult("no_clear_fade", None, ""),
        historical_avg=_hist_avg(pace=231.0, hr=170.0),  # baseline: 3:51, 170bpm
        recent_context={},
    )
    texts = " ".join(f["text"].lower() for f in findings)
    assert "cost" in texts or "cardiovascular" in texts, f"Expected cost language, got: {texts}"
    assert "improvement" not in texts


def test_H_same_pace_lower_hr_is_efficiency_signal():
    """Same pace, lower HR → positive efficiency signal."""
    paces = [231.0] * 10
    hrs = [167.0] * 10  # lower than baseline 170
    structure = _structure(paces, hrs)
    findings = build_top_findings(
        structure=structure,
        pace_pattern=PacePatternResult("stable", ""),
        fade_result=FadeResult("no_clear_fade", None, ""),
        historical_avg=_hist_avg(pace=231.0, hr=170.0),
        recent_context={},
    )
    texts = " ".join(f["text"].lower() for f in findings)
    assert "efficiency" in texts or "lower hr" in texts, f"Expected efficiency signal, got: {texts}"


def test_I_same_pace_same_hr_no_meaningful_change():
    """Same pace and same HR → no meaningful change."""
    paces = [231.0] * 10
    hrs = [170.0] * 10
    structure = _structure(paces, hrs)
    findings = build_top_findings(
        structure=structure,
        pace_pattern=PacePatternResult("stable", ""),
        fade_result=FadeResult("no_clear_fade", None, ""),
        historical_avg=_hist_avg(pace=231.0, hr=170.0),
        recent_context={},
    )
    texts = " ".join(f["text"].lower() for f in findings)
    assert "no meaningful change" in texts or "in line" in texts, f"Expected no-change language, got: {texts}"


# ── J: sparse history ─────────────────────────────────────────────────────────

def test_J_one_comparable_session_no_strong_baseline():
    """Only 1 historical comparable → similar_sessions list of 1 → comparison still runs but conservative."""
    sessions = [_session(400.0, 16, 231.0, "2026-07-01")]
    ranked = rank_similar_sessions(_today(400.0, 16), sessions, top_n=6)
    # Should return the one session, not crash or return empty
    assert len(ranked) == 1


# ── K: no meaningful finding ─────────────────────────────────────────────────

def test_K_no_history_no_findings_produces_safe_fallback():
    """No history, no events, stable execution → at most one generic finding, no crash."""
    paces = [230.0] * 10
    hrs = [170.0] * 10
    structure = _structure(paces, hrs)
    findings = build_top_findings(
        structure=structure,
        pace_pattern=PacePatternResult("stable", ""),
        fade_result=FadeResult("no_clear_fade", None, ""),
        historical_avg={},  # no history
        recent_context={},
    )
    # Must return a list (possibly empty or one generic finding), must not crash
    assert isinstance(findings, list)
